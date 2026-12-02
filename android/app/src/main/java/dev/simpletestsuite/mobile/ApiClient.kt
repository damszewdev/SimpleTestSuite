package dev.simpletestsuite.mobile

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.DataOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

data class HealthResponse(
    val status: String,
    val version: String
)

data class ScanResponse(
    val copyCode: String,
    val answers: Map<String, List<Int>>,
    val status: String
)

object ApiClient {
    const val DEFAULT_BASE_URL = "http://10.0.2.2:8765"

    suspend fun health(baseUrl: String): HealthResponse = withContext(Dispatchers.IO) {
        val connection = (URL("${baseUrl.trimEnd('/')}/api/health").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 10_000
            readTimeout = 10_000
        }
        try {
            val body = readResponse(connection)
            val json = JSONObject(body)
            HealthResponse(
                status = json.optString("status"),
                version = json.optString("version")
            )
        } finally {
            connection.disconnect()
        }
    }

    suspend fun scan(
        baseUrl: String,
        sessionId: String,
        fileName: String,
        contentType: String,
        fileBytes: ByteArray
    ): ScanResponse = withContext(Dispatchers.IO) {
        val boundary = "----SimpleTestSuite${UUID.randomUUID()}"
        val connection = (URL("${baseUrl.trimEnd('/')}/api/sessions/$sessionId/scan").openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 10_000
            readTimeout = 30_000
            doOutput = true
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
        }
        try {
            DataOutputStream(connection.outputStream).use { out ->
                out.writeBytes("--$boundary\r\n")
                out.writeBytes("Content-Disposition: form-data; name=\"file\"; filename=\"$fileName\"\r\n")
                out.writeBytes("Content-Type: $contentType\r\n\r\n")
                out.write(fileBytes)
                out.writeBytes("\r\n--$boundary--\r\n")
                out.flush()
            }
            val body = readResponse(connection)
            val json = JSONObject(body)
            ScanResponse(
                copyCode = json.optString("copy_code"),
                answers = parseAnswers(json.optJSONObject("answers")),
                status = json.optString("status")
            )
        } finally {
            connection.disconnect()
        }
    }

    private fun readResponse(connection: HttpURLConnection): String {
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
        if (code !in 200..299) {
            throw IllegalStateException("HTTP $code: $body")
        }
        return body
    }

    private fun parseAnswers(answers: JSONObject?): Map<String, List<Int>> {
        if (answers == null) return emptyMap()
        val result = linkedMapOf<String, List<Int>>()
        val keys = answers.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            val arr = answers.optJSONArray(key) ?: continue
            val values = mutableListOf<Int>()
            for (i in 0 until arr.length()) {
                values.add(arr.optInt(i))
            }
            result[key] = values
        }
        return result
    }
}
