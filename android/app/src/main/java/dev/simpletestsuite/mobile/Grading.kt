package dev.simpletestsuite.mobile

import kotlin.math.max

data class QuestionGrade(
    val number: Int,
    val selected: List<Int>,
    val expected: List<Int>,
    val points: Double,
    val maxPoints: Double,
    val status: String
)

data class GradeReport(
    val score: Double,
    val maxScore: Double,
    val questions: List<QuestionGrade>
) {
    val correct: Int get() = questions.count { it.status == "correct" }
    val wrong: Int get() = questions.count { it.status == "wrong" }
    val blank: Int get() = questions.count { it.status == "blank" }
    val invalid: Int get() = questions.count { it.status == "invalid" }
}

/** The same rules as the desktop `services/grading.py`. */
object Grader {
    fun grade(
        key: CopyKey,
        answers: Map<Int, List<Int>>,
        negativePoints: Double = 0.0
    ): GradeReport {
        val maxScore = if (key.questions.isNotEmpty()) {
            key.questions.sumOf { it.points }
        } else {
            key.maxScore
        }
        var score = 0.0
        val grades = key.questions.sortedBy { it.number }.map { question ->
            val selected = answers[question.number].orEmpty().distinct().sorted()
            val expected = question.correct.distinct().sorted()
            val status: String
            val earned: Double
            when {
                selected.isEmpty() -> {
                    status = "blank"
                    earned = 0.0
                }
                selected.any { it < 0 || it >= question.optionCount } -> {
                    status = "invalid"
                    earned = 0.0
                }
                selected.toSet() == expected.toSet() -> {
                    status = "correct"
                    earned = question.points
                }
                else -> {
                    status = "wrong"
                    earned = -negativePoints
                }
            }
            score += earned
            QuestionGrade(
                number = question.number,
                selected = selected,
                expected = expected,
                points = earned,
                maxPoints = question.points,
                status = status
            )
        }
        return GradeReport(score = max(0.0, score), maxScore = maxScore, questions = grades)
    }
}
