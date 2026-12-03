package dev.simpletestsuite.mobile

/** Pure address handling, kept free of Android types so it is unit-testable. */
object ServerAddress {
    fun normalize(raw: String): String {
        var value = raw.trim().trimEnd('/')
        if (value.endsWith("/mobile")) value = value.removeSuffix("/mobile").trimEnd('/')
        if (value.isEmpty()) return value
        if (!value.startsWith("http://") && !value.startsWith("https://")) {
            value = "http://$value"
        }
        return value
    }
}
