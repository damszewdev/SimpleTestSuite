package dev.simpletestsuite.mobile

import android.content.Context
import java.io.File

/** The imported key is a normal file in the app's private storage. */
class KeyStore(private val file: File) {
    constructor(context: Context) : this(File(context.filesDir, "mobile-key.json"))

    fun load(): MobileKey? {
        if (!file.exists()) return null
        return KeyParser.parse(file.readText())
    }

    fun save(raw: String): MobileKey {
        val key = KeyParser.parse(raw)
        file.parentFile?.mkdirs()
        file.writeText(raw)
        return key
    }

    fun clear() {
        file.delete()
    }

    val importedAt: Long
        get() = if (file.exists()) file.lastModified() else 0L
}
