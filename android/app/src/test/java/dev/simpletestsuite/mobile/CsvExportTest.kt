package dev.simpletestsuite.mobile

import org.junit.Assert.assertTrue
import org.junit.Test

class CsvExportTest {
    @Test
    fun writesHeaderRowsAndEscapesNames() {
        val result = ScanResult(
            code = "K-1",
            student = "Kowalska, Anna",
            group = "1A",
            externalId = "12",
            score = 4.0,
            maxScore = 5.0,
            answers = mapOf(1 to listOf(0), 2 to listOf(1, 2)),
            grades = listOf(
                QuestionGrade(1, listOf(0), listOf(0), 2.0, 2.0, "correct"),
                QuestionGrade(2, listOf(1), listOf(1, 2), 0.0, 3.0, "wrong")
            ),
            ambiguous = 0,
            scannedAt = "2026-12-03T14:00:00Z"
        )
        val csv = CsvExport.build(listOf(result))
        assertTrue(csv.startsWith("\uFEFFcode,student,group"))
        assertTrue(csv.contains("\"Kowalska, Anna\""))
        assertTrue(csv.contains("K-1"))
        assertTrue(csv.contains("1:A|2:B,C"))
        assertTrue(csv.contains(",80,"))
    }
}
