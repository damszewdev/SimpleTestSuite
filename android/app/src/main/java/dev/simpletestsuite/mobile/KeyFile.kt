package dev.simpletestsuite.mobile

import org.json.JSONArray
import org.json.JSONObject

class KeyFormatException(message: String) : Exception(message)

data class MarkerSpec(val id: Int, val xMm: Double, val yMm: Double)

data class BubbleSpec(
    val question: Int,
    val option: Int,
    val xMm: Double,
    val yMm: Double,
    val radiusMm: Double
)

data class DigitBubble(
    val position: Int,
    val digit: Int,
    val xMm: Double,
    val yMm: Double,
    val radiusMm: Double
)

data class IdentityField(
    val label: String,
    val digits: Int,
    val bubbles: List<DigitBubble>
)

data class SheetGeometry(
    val pageWidthMm: Double,
    val pageHeightMm: Double,
    val markers: List<MarkerSpec>,
    val bubbles: List<BubbleSpec>,
    val questionCount: Int,
    val identity: Map<String, IdentityField> = emptyMap()
)

data class KeyStudent(
    val externalId: String,
    val name: String,
    val group: String
)

data class GradeBand(
    val minPercent: Double,
    val maxPercent: Double,
    val grade: String
)

fun defaultGradeScale(): List<GradeBand> = listOf(
    GradeBand(0.0, 50.0, "2"),
    GradeBand(50.0, 60.0, "3"),
    GradeBand(60.0, 70.0, "3.5"),
    GradeBand(70.0, 80.0, "4"),
    GradeBand(80.0, 90.0, "4.5"),
    GradeBand(90.0, 100.0, "5")
)

data class QuestionKey(
    val number: Int,
    val points: Double,
    val correct: List<Int>,
    val optionCount: Int
)

data class CopyKey(
    val code: String,
    val student: String,
    val group: String,
    val externalId: String,
    val variant: Int,
    val questions: List<QuestionKey>,
    val maxScore: Double
)

data class MobileKey(
    val id: String,
    val examTitle: String,
    val sessionName: String,
    val sessionDate: String,
    val group: String,
    val negativePoints: Double,
    val geometry: SheetGeometry,
    val copies: List<CopyKey>,
    val students: List<KeyStudent> = emptyList(),
    val passThreshold: Double = 50.0,
    val gradeScale: List<GradeBand> = defaultGradeScale()
) {
    fun copy(code: String): CopyKey? = copies.firstOrNull { it.code == code }

    val maxScore: Double
        get() = copies.maxOfOrNull { it.maxScore } ?: 0.0

    fun isPassed(percent: Double): Boolean = percent >= passThreshold

    fun gradeFor(percent: Double): String {
        val bands = gradeScale.ifEmpty { defaultGradeScale() }
        for ((index, band) in bands.withIndex()) {
            if ((percent >= band.minPercent && percent < band.maxPercent) ||
                (index == bands.lastIndex && percent >= band.minPercent)
            ) {
                return band.grade
            }
        }
        return ""
    }
}

/** Parser for the JSON exported by the desktop app ("Klucz do telefonu"). */
object KeyParser {
    const val FORMAT = "simpletestsuite.mobile-key"

    fun parse(raw: String): MobileKey {
        val root = try {
            JSONObject(raw)
        } catch (_: Exception) {
            throw KeyFormatException("Plik nie jest poprawnym JSON-em.")
        }
        if (text(root, "format") != FORMAT) {
            throw KeyFormatException("To nie jest klucz testu SimpleTestSuite.")
        }
        if (root.optInt("version", 0) != 1) {
            throw KeyFormatException("Nieobsługiwana wersja klucza.")
        }

        val exam = root.optJSONObject("exam") ?: JSONObject()
        val session = root.optJSONObject("session") ?: JSONObject()
        val geometry = parseGeometry(
            root.optJSONObject("geometry")
                ?: throw KeyFormatException("Klucz nie zawiera geometrii arkusza.")
        )
        val copiesJson = root.optJSONArray("copies")
            ?: throw KeyFormatException("Klucz nie zawiera listy arkuszy.")
        val copies = buildList {
            for (index in 0 until copiesJson.length()) {
                add(parseCopy(copiesJson.getJSONObject(index)))
            }
        }
        if (copies.isEmpty()) {
            throw KeyFormatException("Klucz nie zawiera żadnego arkusza.")
        }
        val studentsJson = root.optJSONArray("students") ?: JSONArray()
        val students = buildList {
            for (index in 0 until studentsJson.length()) {
                val item = studentsJson.getJSONObject(index)
                add(
                    KeyStudent(
                        externalId = text(item, "external_id"),
                        name = text(item, "name"),
                        group = text(item, "group")
                    )
                )
            }
        }
        val declaredId = text(root, "id")
        val keyId = if (declaredId.matches(Regex("[A-Za-z0-9._-]{1,64}"))) {
            declaredId
        } else {
            fallbackId(session)
        }
        return MobileKey(
            id = keyId,
            examTitle = text(exam, "title"),
            sessionName = text(session, "name"),
            sessionDate = text(session, "date"),
            group = text(session, "group"),
            negativePoints = exam.optDouble("negative_points", 0.0),
            geometry = geometry,
            copies = copies,
            students = students,
            passThreshold = exam.optDouble("pass_threshold", 50.0).let {
                if (it.isFinite()) it.coerceIn(0.0, 100.0) else 50.0
            },
            gradeScale = parseGradeScale(exam.optJSONArray("grade_scale"))
        )
    }

    private fun parseGradeScale(json: JSONArray?): List<GradeBand> {
        if (json == null) return defaultGradeScale()
        val bands = buildList {
            for (index in 0 until json.length()) {
                val item = json.optJSONObject(index) ?: continue
                val grade = text(item, "grade")
                if (grade.isEmpty()) continue
                val minimum = item.optDouble("min", Double.NaN)
                val maximum = item.optDouble("max", Double.NaN)
                if (!minimum.isFinite() || !maximum.isFinite()) continue
                add(GradeBand(minimum, maximum, grade))
            }
        }
        return bands.ifEmpty { defaultGradeScale() }
    }

    private fun fallbackId(session: JSONObject): String {
        val raw = "${session.optInt("id")}|${text(session, "name")}|${text(session, "date")}"
        val digest = java.security.MessageDigest.getInstance("SHA-1")
            .digest(raw.toByteArray())
        return "sts-" + digest.joinToString("") { "%02x".format(it) }.take(12)
    }

    private fun parseGeometry(json: JSONObject): SheetGeometry {
        val page = json.optJSONObject("page_mm")
            ?: throw KeyFormatException("Brak rozmiaru strony w kluczu.")
        val width = page.optDouble("width", 0.0)
        val height = page.optDouble("height", 0.0)
        if (width <= 0.0 || height <= 0.0) {
            throw KeyFormatException("Niepoprawny rozmiar strony w kluczu.")
        }

        val markersJson = json.optJSONArray("markers")
            ?: throw KeyFormatException("Brak znaczników arkusza.")
        val markers = buildList {
            for (index in 0 until markersJson.length()) {
                val item = markersJson.getJSONObject(index)
                add(
                    MarkerSpec(
                        id = item.optInt("id"),
                        xMm = item.optDouble("x_mm"),
                        yMm = item.optDouble("y_mm")
                    )
                )
            }
        }
        if (markers.size < 4) {
            throw KeyFormatException("Klucz musi mieć cztery znaczniki narożne.")
        }

        val bubblesJson = json.optJSONArray("bubbles")
            ?: throw KeyFormatException("Brak pól odpowiedzi w kluczu.")
        val bubbles = buildList {
            for (index in 0 until bubblesJson.length()) {
                val item = bubblesJson.getJSONObject(index)
                add(
                    BubbleSpec(
                        question = item.optInt("question"),
                        option = item.optInt("option"),
                        xMm = item.optDouble("x_mm"),
                        yMm = item.optDouble("y_mm"),
                        radiusMm = item.optDouble("radius_mm", 2.0)
                    )
                )
            }
        }
        if (bubbles.isEmpty()) {
            throw KeyFormatException("Klucz nie zawiera pól odpowiedzi.")
        }

        val labels = json.optJSONArray("labels")?.length() ?: 0
        if (labels < 1) {
            throw KeyFormatException("Klucz nie zawiera numerów pytań.")
        }
        return SheetGeometry(
            pageWidthMm = width,
            pageHeightMm = height,
            markers = markers,
            bubbles = bubbles,
            questionCount = labels,
            identity = parseIdentity(json.optJSONObject("identity"))
        )
    }

    private fun parseIdentity(json: JSONObject?): Map<String, IdentityField> {
        if (json == null) return emptyMap()
        val fields = mutableMapOf<String, IdentityField>()
        for (name in listOf("student_id", "group")) {
            val field = json.optJSONObject(name) ?: continue
            val bubblesJson = field.optJSONArray("bubbles") ?: JSONArray()
            val bubbles = buildList {
                for (index in 0 until bubblesJson.length()) {
                    val item = bubblesJson.getJSONObject(index)
                    add(
                        DigitBubble(
                            position = item.optInt("position"),
                            digit = item.optInt("digit"),
                            xMm = item.optDouble("x_mm"),
                            yMm = item.optDouble("y_mm"),
                            radiusMm = item.optDouble("radius_mm", 1.2)
                        )
                    )
                }
            }
            fields[name] = IdentityField(
                label = text(field, "label"),
                digits = field.optInt("digits", 0),
                bubbles = bubbles
            )
        }
        return fields
    }

    private fun parseCopy(json: JSONObject): CopyKey {
        val code = text(json, "code")
        if (code.isEmpty()) throw KeyFormatException("Arkusz bez kodu.")
        val key = json.optJSONObject("key")
            ?: throw KeyFormatException("Arkusz $code nie ma klucza odpowiedzi.")
        val questionsJson = key.optJSONArray("questions")
            ?: throw KeyFormatException("Arkusz $code nie ma pytań.")
        val questions = buildList {
            for (index in 0 until questionsJson.length()) {
                val item = questionsJson.getJSONObject(index)
                val correctJson = item.optJSONArray("correct") ?: JSONArray()
                val correct = buildList {
                    for (option in 0 until correctJson.length()) {
                        add(correctJson.optInt(option))
                    }
                }
                val declaredOptions = item.optInt("option_count", 0)
                add(
                    QuestionKey(
                        number = item.optInt("number", index + 1),
                        points = item.optDouble("points", 0.0),
                        correct = correct,
                        optionCount = if (declaredOptions > 0) {
                            declaredOptions
                        } else {
                            (correct.maxOrNull() ?: 0) + 1
                        }
                    )
                )
            }
        }
        if (questions.isEmpty()) {
            throw KeyFormatException("Arkusz $code nie ma pytań.")
        }
        val maxScore = key.optDouble("max_score", questions.sumOf { it.points })
        return CopyKey(
            code = code,
            student = text(json, "student"),
            group = text(json, "group"),
            externalId = text(json, "external_id"),
            variant = json.optInt("variant", 0),
            questions = questions,
            maxScore = maxScore
        )
    }

    private fun text(obj: JSONObject, name: String): String =
        if (obj.isNull(name)) "" else obj.optString(name).trim()
}
