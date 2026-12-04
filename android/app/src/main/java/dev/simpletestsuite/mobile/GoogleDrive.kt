package dev.simpletestsuite.mobile

import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.security.SecureRandom

class DriveException(message: String) : Exception(message)

data class DriveFile(val id: String, val name: String, val modifiedTime: String)

interface DriveApi {
    fun files(): List<DriveFile>
    fun download(fileId: String): ByteArray
    fun upload(name: String, data: ByteArray, existingId: String? = null): DriveFile
}

/** The Drive REST subset used by the encrypted sync, inside appDataFolder. */
class DriveClient(private val accessToken: String) : DriveApi {
    override fun files(): List<DriveFile> {
        val result = mutableListOf<DriveFile>()
        var pageToken: String? = null
        do {
            val params = buildString {
                append("spaces=appDataFolder")
                append("&fields=").append(URLEncoder.encode("nextPageToken,files(id,name,modifiedTime)", "UTF-8"))
                append("&pageSize=1000&q=").append(URLEncoder.encode("trashed=false", "UTF-8"))
                pageToken?.let { append("&pageToken=").append(URLEncoder.encode(it, "UTF-8")) }
            }
            val body = JSONObject(String(call("GET", "https://www.googleapis.com/drive/v3/files?$params"), Charsets.UTF_8))
            val items = body.optJSONArray("files") ?: return result
            for (index in 0 until items.length()) {
                val item = items.getJSONObject(index)
                result.add(
                    DriveFile(
                        id = item.getString("id"),
                        name = item.optString("name"),
                        modifiedTime = item.optString("modifiedTime")
                    )
                )
            }
            pageToken = body.optString("nextPageToken").ifBlank { null }
        } while (pageToken != null)
        return result
    }

    override fun download(fileId: String): ByteArray =
        call("GET", "https://www.googleapis.com/drive/v3/files/$fileId?alt=media")

    override fun upload(name: String, data: ByteArray, existingId: String?): DriveFile {
        if (existingId != null) {
            call(
                "PATCH",
                "https://www.googleapis.com/upload/drive/v3/files/$existingId?uploadType=media",
                data,
                "application/octet-stream"
            )
            return DriveFile(existingId, name, "")
        }
        val boundary = "sts-" + ByteArray(16).also(SecureRandom()::nextBytes)
            .joinToString("") { "%02x".format(it) }
        val metadata = JSONObject()
            .put("name", name)
            .put("parents", org.json.JSONArray().put("appDataFolder"))
            .toString()
            .toByteArray(Charsets.UTF_8)
        val out = ByteArrayOutputStream()
        out.write("--$boundary\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".toByteArray())
        out.write(metadata)
        out.write("\r\n--$boundary\r\nContent-Type: application/octet-stream\r\n\r\n".toByteArray())
        out.write(data)
        out.write("\r\n--$boundary--\r\n".toByteArray())
        val body = JSONObject(
            String(
                call(
                    "POST",
                    "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,name",
                    out.toByteArray(),
                    "multipart/related; boundary=$boundary"
                ),
                Charsets.UTF_8
            )
        )
        return DriveFile(body.getString("id"), body.optString("name", name), "")
    }

    private fun call(
        method: String,
        url: String,
        body: ByteArray? = null,
        contentType: String? = null
    ): ByteArray {
        val connection = URL(url).openConnection() as HttpURLConnection
        return try {
            connection.requestMethod = method
            connection.connectTimeout = 30_000
            connection.readTimeout = 60_000
            connection.setRequestProperty("Authorization", "Bearer $accessToken")
            contentType?.let { connection.setRequestProperty("Content-Type", it) }
            if (body != null) {
                connection.doOutput = true
                connection.setFixedLengthStreamingMode(body.size)
                connection.outputStream.use { it.write(body) }
            }
            val code = connection.responseCode
            if (code !in 200..299) {
                val message = connection.errorStream?.bufferedReader()?.use { it.readText() }
                    ?: connection.responseMessage
                throw DriveException("Google Drive: ${driveMessage(message)}")
            }
            connection.inputStream.use { it.readBytes() }
        } catch (exception: DriveException) {
            throw exception
        } catch (exception: Exception) {
            throw DriveException("Nie można połączyć się z Google Drive: ${exception.message}")
        } finally {
            connection.disconnect()
        }
    }

    private fun driveMessage(raw: String): String {
        val fallback = raw.take(300)
        return runCatching {
            JSONObject(raw).optJSONObject("error")?.optString("message").orEmpty()
        }.getOrDefault(fallback).ifBlank { fallback }
    }
}
