package dev.simpletestsuite.mobile

import org.junit.Assert.assertEquals
import org.junit.Test

class GradingTest {
    private val key = CopyKey(
        code = "T-1",
        student = "Test",
        group = "1A",
        externalId = "7",
        variant = 0,
        questions = listOf(
            QuestionKey(1, 2.0, listOf(0), 4),
            QuestionKey(2, 3.0, listOf(1, 2), 4),
            QuestionKey(3, 1.0, listOf(3), 4)
        ),
        maxScore = 6.0
    )

    @Test
    fun fullScoreForExactAnswers() {
        val report = Grader.grade(key, mapOf(1 to listOf(0), 2 to listOf(1, 2), 3 to listOf(3)))
        assertEquals(6.0, report.score, 0.001)
        assertEquals(3, report.correct)
    }

    @Test
    fun wrongBlankAndPartialAreCounted() {
        val report = Grader.grade(
            key,
            mapOf(1 to listOf(1), 2 to listOf(1), 3 to emptyList()),
            negativePoints = 0.25
        )
        assertEquals(0.0, report.score, 0.001)
        assertEquals(2, report.wrong)
        assertEquals(1, report.blank)
    }

    @Test
    fun negativePointsClampAtZero() {
        val report = Grader.grade(
            key,
            mapOf(1 to listOf(1), 2 to listOf(0), 3 to listOf(0)),
            negativePoints = 2.0
        )
        assertEquals(0.0, report.score, 0.001)
        assertEquals(3, report.wrong)
    }

    @Test
    fun outOfRangeOptionIsInvalid() {
        val report = Grader.grade(key, mapOf(1 to listOf(9)))
        assertEquals("invalid", report.questions.first().status)
    }
}
