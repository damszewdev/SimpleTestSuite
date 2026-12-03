package dev.simpletestsuite.mobile

import android.content.Context
import java.io.File

/** Imported keys live as one JSON file per key id. */
class KeyStore(private val directory: File) {
    constructor(context: Context) : this(File(context.filesDir, "keys"))

    fun list(): List<MobileKey> {
        val files = directory.listFiles { file -> file.isFile && file.name.endsWith(".json") }
            ?: return emptyList()
        return files.mapNotNull { file ->
            runCatching { KeyParser.parse(file.readText()) }.getOrNull()
        }.sortedBy { it.examTitle.ifBlank { it.sessionName }.lowercase() }
    }

    fun load(id: String): MobileKey? {
        val file = fileFor(id)
        if (!file.exists()) return null
        return KeyParser.parse(file.readText())
    }

    fun save(raw: String): MobileKey {
        val key = KeyParser.parse(raw)
        directory.mkdirs()
        fileFor(key.id).writeText(raw)
        return key
    }

    fun delete(id: String) {
        fileFor(id).delete()
    }

    fun importedAt(id: String): Long {
        val file = fileFor(id)
        return if (file.exists()) file.lastModified() else 0L
    }

    /** Move the pre-0.9 single key and its results into the per-key layout. */
    fun migrateLegacy(keyFile: File, resultsFile: File) {
        if (list().isNotEmpty() || !keyFile.exists()) return
        val key = runCatching { save(keyFile.readText()) }.getOrNull() ?: return
        if (resultsFile.exists()) {
            val target = File(File(resultsFile.parentFile, "results"), "${key.id}.json")
            target.parentFile?.mkdirs()
            if (!target.exists()) resultsFile.renameTo(target)
        }
        keyFile.delete()
    }

    private fun fileFor(id: String): File = File(directory, "$id.json")
}
