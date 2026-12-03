package dev.simpletestsuite.mobile

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertThrows
import org.junit.Test

class KeyParserTest {
    private val raw = javaClass.getResource("/demo-key.json")!!.readText()

    @Test
    fun parsesTheDesktopExport() {
        val key = KeyParser.parse(raw)
        org.junit.Assert.assertFalse(key.id.isBlank())
        assertEquals(4, key.copies.size)
        assertEquals(20, key.geometry.questionCount)
        assertEquals(4, key.geometry.markers.size)
        assertEquals(80, key.geometry.bubbles.size)
        assertNotNull(key.copy("DEMO-F0001"))
        assertEquals("Anna Kowalska", key.copy("DEMO-F0001")!!.student)
        assertEquals(31.5, key.maxScore, 0.001)
    }

    @Test
    fun rejectsForeignJson() {
        assertThrows(KeyFormatException::class.java) {
            KeyParser.parse("""{"format":"something-else","version":1}""")
        }
    }

    @Test
    fun rejectsMissingGeometry() {
        assertThrows(KeyFormatException::class.java) {
            KeyParser.parse(
                """{"format":"simpletestsuite.mobile-key","version":1,"copies":[]}"""
            )
        }
    }
}
