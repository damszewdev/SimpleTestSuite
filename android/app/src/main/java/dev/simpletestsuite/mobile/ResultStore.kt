package dev.simpletestsuite.mobile

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class ScanResult(
    val code: String,
    val student: String,
    val group: String,
    val externalId: String,
    val score: Double,
    val maxScore: Double,
    val answers: Map<Int, List<Int>>,
    val grades: List<QuestionGrade>,
    val ambiguous: Int,
    val scannedAt: String
) {
    val percent: Double
        get() = if (maxScore > 0.0) score / maxScore * 100.0 else 0.0

    val correct: Int get() = grades.count { it.status == "correct" }
    val wrong: Int get() = grades.count { it.status == "wrong" }
    val blank: Int get() = grades.count { it.status == "blank" }
    val invalid: Int get() = grades.count { it.status == "invalid" }
}

/** Tiny JSON store: one file, one result per copy code, atomic replace. */
class ResultStore(private val file: File) {
    constructor(context: Context) : this(File(context.filesDir, "results.json"))

    fun load(): List<ScanResult> {
        if (!file.exists()) return emptyList()
        return runCatching { decode(file.readText()) }.getOrDefault(emptyList())
    }

    fun save(results: List<ScanResult>) {
        file.parentFile?.mkdirs()
        val temporary = File(file.parentFile, "${file.name}.tmp")
        temporary.writeText(encode(results))
        if (!temporary.renameTo(file)) {
            file.writeText(temporary.readText())
            temporary.delete()
        }
    }

    fun upsert(result: ScanResult): List<ScanResult> {
        val next = load().filterNot { it.code == result.code } + result
        save(next)
        return next
    }

    fun clear() {
        file.delete()
    }

    fun encode(results: List<ScanResult>): String =
        JSONArray(results.map(::toJson)).toString()

    fun decode(raw: String): List<ScanResult> = parse(raw)

    private fun toJson(result: ScanResult): JSONObject = JSONObject().apply {
        put("code", result.code)
        put("student", result.student)
        put("group", result.group)
        put("external_id", result.externalId)
        put("score", result.score)
        put("max_score", result.maxScore)
        put("ambiguous", result.ambiguous)
        put("scanned_at", result.scannedAt)
        put(
            "answers",
            JSONObject().apply {
                result.answers.forEach { (question, options) ->
                    put(question.toString(), JSONArray(options))
                }
            }
        )
        put(
            "grades",
            JSONArray().apply {
                result.grades.forEach { grade ->
                    put(
                        JSONObject().apply {
                            put("number", grade.number)
                            put("selected", JSONArray(grade.selected))
                            put("expected", JSONArray(grade.expected))
                            put("points", grade.points)
                            put("max_points", grade.maxPoints)
                            put("status", grade.status)
                        }
                    )
                }
            }
        )
    }

    private fun parse(raw: String): List<ScanResult> {
        val array = JSONArray(raw)
        return buildList {
            for (index in 0 until array.length()) {
                val item = array.getJSONObject(index)
                add(
                    ScanResult(
                        code = item.optString("code"),
                        student = item.optString("student"),
                        group = item.optString("group"),
                        externalId = item.optString("external_id"),
                        score = item.optDouble("score", 0.0),
                        maxScore = item.optDouble("max_score", 0.0),
                        answers = parseAnswers(item.optJSONObject("answers")),
                        grades = parseGrades(item.optJSONArray("grades")),
                        ambiguous = item.optInt("ambiguous", 0),
                        scannedAt = item.optString("scanned_at")
                    )
                )
            }
        }
    }

    private fun parseAnswers(json: JSONObject?): Map<Int, List<Int>> {
        if (json == null) return emptyMap()
        val result = linkedMapOf<Int, List<Int>>()
        val keys = json.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            val array = json.optJSONArray(key) ?: continue
            result[key.toIntOrNull() ?: continue] = buildList {
                for (index in 0 until array.length()) add(array.optInt(index))
            }
        }
        return result
    }

    private fun parseGrades(array: JSONArray?): List<QuestionGrade> {
        if (array == null) return emptyList()
        return buildList {
            for (index in 0 until array.length()) {
                val item = array.optJSONObject(index) ?: continue
                add(
                    QuestionGrade(
                        number = item.optInt("number"),
                        selected = intList(item.optJSONArray("selected")),
                        expected = intList(item.optJSONArray("expected")),
                        points = item.optDouble("points", 0.0),
                        maxPoints = item.optDouble("max_points", 0.0),
                        status = item.optString("status")
                    )
                )
            }
        }
    }

    private fun intList(array: JSONArray?): List<Int> {
        if (array == null) return emptyList()
        return buildList {
            for (index in 0 until array.length()) add(array.optInt(index))
        }
    }
}
