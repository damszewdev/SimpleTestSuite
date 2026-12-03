package dev.simpletestsuite.mobile

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.json.JSONObject
import java.io.File

class KeyStoreTest {
    @get:Rule
    val temporary = TemporaryFolder()

    private val raw = javaClass.getResource("/demo-key.json")!!.readText()

    @Test
    fun savesListsAndDeletesKeys() {
        val store = KeyStore(temporary.newFolder("keys"))
        val saved = store.save(raw)
        assertNotNull(saved.id)
        assertEquals(1, store.list().size)
        assertEquals(saved.id, store.list().first().id)
        assertEquals(saved.sessionName, store.load(saved.id)?.sessionName)

        store.delete(saved.id)
        assertEquals(0, store.list().size)
        assertNull(store.load(saved.id))
    }

    @Test
    fun keepsSeveralKeysSeparately() {
        val first = JSONObject(raw).put("id", "key-a").put("format", "simpletestsuite.mobile-key")
        first.getJSONObject("session").put("name", "Pierwszy")
        val second = JSONObject(raw).put("id", "key-b").put("format", "simpletestsuite.mobile-key")
        second.getJSONObject("session").put("name", "Drugi")
        val store = KeyStore(temporary.newFolder("many"))

        store.save(first.toString())
        store.save(second.toString())

        assertEquals(2, store.list().size)
        assertEquals("Pierwszy", store.load("key-a")?.sessionName)
        assertEquals("Drugi", store.load("key-b")?.sessionName)
    }

    @Test
    fun migratesTheSingleKeyLayout() {
        val root = temporary.newFolder("legacy")
        val keyFile = File(root, "mobile-key.json").apply { writeText(raw) }
        val resultsFile = File(root, "results.json").apply { writeText("[]") }
        val store = KeyStore(File(root, "keys"))

        store.migrateLegacy(keyFile, resultsFile)

        assertEquals(1, store.list().size)
        assertEquals(false, keyFile.exists())
        assertEquals(true, File(File(root, "results"), "${store.list().first().id}.json").exists())
    }
}
