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

data class SheetGeometry(
    val pageWidthMm: Double,
    val pageHeightMm: Double,
    val markers: List<MarkerSpec>,
    val bubbles: List<BubbleSpec>,
    val questionCount: Int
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
    val examTitle: String,
    val sessionName: String,
    val sessionDate: String,
    val group: String,
    val negativePoints: Double,
    val geometry: SheetGeometry,
    val copies: List<CopyKey>
) {
    fun copy(code: String): CopyKey? = copies.firstOrNull { it.code == code }

    val maxScore: Double
        get() = copies.maxOfOrNull { it.maxScore } ?: 0.0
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
        return MobileKey(
            examTitle = text(exam, "title"),
            sessionName = text(session, "name"),
            sessionDate = text(session, "date"),
            group = text(session, "group"),
            negativePoints = exam.optDouble("negative_points", 0.0),
            geometry = geometry,
            copies = copies
        )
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
            questionCount = labels
        )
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
