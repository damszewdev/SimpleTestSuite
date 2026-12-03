package dev.simpletestsuite.mobile

import android.content.Context
import android.content.res.Configuration

/** Manual light/dark preference; defaults to the system setting. */
class ThemePrefs(private val context: Context) {
    private val store = context.getSharedPreferences("theme", Context.MODE_PRIVATE)

    var dark: Boolean
        get() {
            val mode = context.resources.configuration.uiMode and
                Configuration.UI_MODE_NIGHT_MASK
            return store.getBoolean("dark", mode == Configuration.UI_MODE_NIGHT_YES)
        }
        set(value) {
            store.edit().putBoolean("dark", value).apply()
        }
}
