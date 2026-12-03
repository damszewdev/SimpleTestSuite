package dev.simpletestsuite.mobile

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.BeforeClass
import org.junit.Test
import org.opencv.core.Mat
import org.opencv.imgcodecs.Imgcodecs
import java.io.File

class OmrReaderTest {
    companion object {
        @BeforeClass
        @JvmStatic
        fun loadOpenCv() {
            nu.pattern.OpenCV.loadLocally()
        }
    }

    @Test
    fun readsTheDemoAnswerSheet() {
        val key = KeyParser.parse(
            javaClass.getResource("/demo-key.json")!!.readText()
        )
        val sheet = File(javaClass.getResource("/demo-sheet.png")!!.toURI())
        val image: Mat = Imgcodecs.imread(sheet.absolutePath, Imgcodecs.IMREAD_COLOR)
        try {
            assertFalse(image.empty())
            val page = OmrReader.readPage(image, key.geometry)
            assertEquals("ok", page.status)
            assertEquals("DEMO-F0001", page.copyCode)

            val copy = key.copy("DEMO-F0001")!!
            val report = Grader.grade(copy, page.answers, key.negativePoints)
            assertEquals(copy.maxScore, report.score, 0.001)
            assertEquals(copy.questions.size, report.correct)
        } finally {
            image.release()
        }
    }
}
