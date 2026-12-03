package dev.simpletestsuite.mobile

import java.util.Locale

/** Results CSV shared by the Android exporter and the JVM tests. */
object CsvExport {
    fun build(results: List<ScanResult>): String {
        val builder = StringBuilder()
        builder.append('\uFEFF')
        builder.append(
            "code,student,group,external_id,score,max_score,percent," +
                "correct,wrong,blank,invalid,ambiguous,scanned_at,answers\r\n"
        )
        for (result in results.sortedWith(compareBy({ it.student.ifBlank { it.code } }, { it.code }))) {
            val row = listOf(
                result.code,
                result.student,
                result.group,
                result.externalId,
                formatNumber(result.score),
                formatNumber(result.maxScore),
                formatNumber(result.percent),
                result.correct.toString(),
                result.wrong.toString(),
                result.blank.toString(),
                result.invalid.toString(),
                result.ambiguous.toString(),
                result.scannedAt,
                answersText(result.answers)
            )
            builder.append(row.joinToString(",") { escape(it) }).append("\r\n")
        }
        return builder.toString()
    }

    private fun answersText(answers: Map<Int, List<Int>>): String =
        answers.toSortedMap().entries.joinToString("|") { (question, options) ->
            "$question:" + options.joinToString(",") { optionLetter(it) }
        }

    private fun optionLetter(index: Int): String =
        if (index in 0..25) ('A' + index).toString() else (index + 1).toString()

    private fun formatNumber(value: Double): String =
        String.format(Locale.US, "%.2f", value).trimEnd('0').trimEnd('.')

    private fun escape(value: String): String {
        val needsQuotes = value.any { it == ',' || it == '"' || it == '\n' || it == '\r' }
        return if (needsQuotes) "\"" + value.replace("\"", "\"\"") + "\"" else value
    }
}
