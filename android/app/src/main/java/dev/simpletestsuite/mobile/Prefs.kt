package dev.simpletestsuite.mobile

import android.content.Context

/** Small persisted settings: server address and the last chosen session. */
class Prefs(context: Context) {
    private val store = context.getSharedPreferences("scanner", Context.MODE_PRIVATE)

    var serverUrl: String
        get() = store.getString("server_url", ApiClient.DEFAULT_BASE_URL) ?: ApiClient.DEFAULT_BASE_URL
        set(value) {
            store.edit().putString("server_url", value).apply()
        }

    var lastSessionId: Int
        get() = store.getInt("session_id", 0)
        set(value) {
            store.edit().putInt("session_id", value).apply()
        }
}
