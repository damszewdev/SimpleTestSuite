package dev.simpletestsuite.mobile

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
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
    fun parsesGradingPolicyAndDefaults() {
        val defaultKey = KeyParser.parse(raw)
        assertEquals(50.0, defaultKey.passThreshold, 0.001)
        assertEquals("3", defaultKey.gradeFor(50.0))
        assertEquals("2", defaultKey.gradeFor(49.9))
        assertEquals("5", defaultKey.gradeFor(95.0))
        assertTrue(defaultKey.isPassed(50.0))
        assertFalse(defaultKey.isPassed(49.9))

        val custom = JSONObject(raw)
        custom.put(
            "exam",
            JSONObject()
                .put("title", "Custom")
                .put("negative_points", 0.0)
                .put("pass_threshold", 70.0)
                .put(
                    "grade_scale",
                    JSONArray()
                        .put(JSONObject().put("min", 0).put("max", 70).put("grade", "ndst"))
                        .put(JSONObject().put("min", 70).put("max", 100).put("grade", "OK"))
                )
        )
        val parsed = KeyParser.parse(custom.toString())
        assertEquals(70.0, parsed.passThreshold, 0.001)
        assertEquals("ndst", parsed.gradeFor(69.0))
        assertEquals("OK", parsed.gradeFor(70.0))
        assertFalse(parsed.isPassed(69.0))
        assertTrue(parsed.isPassed(70.0))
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
