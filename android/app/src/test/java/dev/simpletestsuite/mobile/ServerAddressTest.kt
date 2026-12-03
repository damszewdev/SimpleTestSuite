package dev.simpletestsuite.mobile

import org.junit.Assert.assertEquals
import org.junit.Test

class ServerAddressTest {
    @Test
    fun addsSchemeAndTrimsSlash() {
        assertEquals("http://192.168.1.5:8766", ServerAddress.normalize("192.168.1.5:8766/"))
    }

    @Test
    fun stripsTheBrowserPathFromAPairingUrl() {
        assertEquals(
            "http://192.168.1.5:8766",
            ServerAddress.normalize("http://192.168.1.5:8766/mobile")
        )
    }

    @Test
    fun keepsHttpsAndPlainHosts() {
        assertEquals("https://tests.example.org", ServerAddress.normalize("https://tests.example.org/"))
        assertEquals("http://10.0.2.2:8766", ServerAddress.normalize("http://10.0.2.2:8766"))
    }

    @Test
    fun emptyStaysEmpty() {
        assertEquals("", ServerAddress.normalize("   "))
    }
}
