package dev.simpletestsuite.mobile

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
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

data class SessionSummary(
    val id: Int,
    val name: String,
    val exam: String?,
    val date: String,
    val group: String?,
    val status: String,
    val copies: Int,
    val scanned: Int,
    val graded: Int
)

data class ScanSummary(
    val pages: Int,
    val matched: Int,
    val manual: Int,
    val unknown: Int,
    val errors: Int
)

data class ScanPage(
    val page: Int,
    val status: String,
    val copyCode: String?,
    val message: String?,
    val student: String?,
    val score: Double?,
    val maxScore: Double?
)

data class ScanResponse(
    val status: String,
    val copyCode: String?,
    val summary: ScanSummary,
    val pages: List<ScanPage>,
    val message: String?
)

class ApiException(message: String) : Exception(message)

object ApiClient {
    const val DEFAULT_BASE_URL = "http://10.0.2.2:8766"

    fun normalizeBaseUrl(raw: String): String = ServerAddress.normalize(raw)

    suspend fun health(baseUrl: String): HealthResponse = withContext(Dispatchers.IO) {
        val json = request(normalizeBaseUrl(baseUrl) + "/api/health", "GET")
        HealthResponse(
            status = json.optString("status"),
            version = json.optString("version")
        )
    }

    suspend fun sessions(baseUrl: String): List<SessionSummary> = withContext(Dispatchers.IO) {
        val json = request(normalizeBaseUrl(baseUrl) + "/api/sessions", "GET")
        val array = json.optJSONArray("sessions") ?: JSONArray()
        buildList {
            for (index in 0 until array.length()) {
                add(parseSession(array.getJSONObject(index)))
            }
        }
    }

    suspend fun scan(
        baseUrl: String,
        sessionId: Int,
        fileName: String,
        contentType: String,
        fileBytes: ByteArray
    ): ScanResponse = withContext(Dispatchers.IO) {
        val boundary = "----SimpleTestSuite${UUID.randomUUID()}"
        val connection = open(
            normalizeBaseUrl(baseUrl) + "/api/sessions/$sessionId/scan",
            "POST"
        ).apply {
            readTimeout = 90_000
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
            val body = readBody(connection)
            val json = JSONObject(body)
            val summaryJson = json.optJSONObject("summary") ?: JSONObject()
            ScanResponse(
                status = json.optString("status", "error"),
                copyCode = json.optString("copy_code").ifBlank { null },
                summary = ScanSummary(
                    pages = summaryJson.optInt("pages"),
                    matched = summaryJson.optInt("matched"),
                    manual = summaryJson.optInt("manual"),
                    unknown = summaryJson.optInt("unknown"),
                    errors = summaryJson.optInt("errors")
                ),
                pages = parsePages(json.optJSONArray("pages")),
                message = json.optString("message").ifBlank { null }
            )
        } finally {
            connection.disconnect()
        }
    }

    private fun request(url: String, method: String): JSONObject {
        val connection = open(url, method)
        try {
            return JSONObject(readBody(connection))
        } finally {
            connection.disconnect()
        }
    }

    private fun open(url: String, method: String): HttpURLConnection =
        (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 15_000
            readTimeout = 30_000
            setRequestProperty("Accept", "application/json")
        }

    private fun readBody(connection: HttpURLConnection): String {
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.bufferedReader()?.use(BufferedReader::readText).orEmpty()
        if (code !in 200..299) {
            throw ApiException(errorMessage(body, code))
        }
        return body
    }

    private fun errorMessage(body: String, code: Int): String {
        if (body.isBlank()) return "Serwer odpowiedział HTTP $code"
        return try {
            val json = JSONObject(body)
            json.optString("message").ifBlank {
                json.optString("detail").ifBlank { "Serwer odpowiedział HTTP $code" }
            }
        } catch (_: Exception) {
            "Serwer odpowiedział HTTP $code"
        }
    }

    private fun parseSession(json: JSONObject): SessionSummary = SessionSummary(
        id = json.optInt("id"),
        name = json.optString("name"),
        exam = if (json.isNull("exam")) null else json.optString("exam"),
        date = json.optString("date"),
        group = if (json.isNull("group")) null else json.optString("group"),
        status = json.optString("status"),
        copies = json.optInt("copies"),
        scanned = json.optInt("scanned"),
        graded = json.optInt("graded")
    )

    private fun parsePages(array: JSONArray?): List<ScanPage> {
        if (array == null) return emptyList()
        return buildList {
            for (index in 0 until array.length()) {
                val page = array.optJSONObject(index) ?: continue
                add(
                    ScanPage(
                        page = page.optInt("page", index + 1),
                        status = page.optString("status", "unknown"),
                        copyCode = page.optString("copy_code").ifBlank { null },
                        message = page.optString("message").ifBlank { null },
                        student = page.optString("student").ifBlank { null },
                        score = if (page.isNull("score")) null else page.optDouble("score"),
                        maxScore = if (page.isNull("max_score")) null else page.optDouble("max_score")
                    )
                )
            }
        }
    }
}
