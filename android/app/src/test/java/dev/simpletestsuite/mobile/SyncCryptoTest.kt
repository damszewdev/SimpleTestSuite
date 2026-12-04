package dev.simpletestsuite.mobile

import org.json.JSONObject
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Test

class SyncCryptoTest {
    @Test
    fun vaultAndEnvelopeRoundTrip() {
        val vault = SyncCrypto.createVault("bardzo tajne hasło")
        val key = SyncCrypto.vaultKey("bardzo tajne hasło", vault)
        assertEquals(32, key.size)
        val payload = JSONObject()
            .put("format", "simpletestsuite.mobile-results")
            .put("results", 1)
        val raw = SyncCrypto.sealJson(key, payload)
        assertFalse(String(raw).contains("mobile-results"))
        assertEquals(payload.toString(), SyncCrypto.openJson(key, raw).toString())
    }

    @Test
    fun wrongPassphraseIsRejected() {
        val vault = SyncCrypto.createVault("dobre hasło")
        assertThrows(SyncCryptoException::class.java) {
            SyncCrypto.vaultKey("złe hasło", vault)
        }
    }

    @Test
    fun decryptsTheDesktopFixture() {
        val raw = javaClass.classLoader!!.getResourceAsStream("sync-envelope.json")!!
            .use { it.readBytes() }
        val fixture = JSONObject(String(raw, Charsets.UTF_8))
        val vault = fixture.getJSONObject("vault")
        val envelope = fixture.getJSONObject("envelope")
        val key = SyncCrypto.vaultKey(fixture.getString("passphrase"), vault)
        val payload = JSONObject(String(SyncCrypto.decrypt(key, envelope), Charsets.UTF_8))
        assertEquals("simpletestsuite.mobile-results", payload.getString("format"))
        assertArrayEquals(
            intArrayOf(1, 2),
            payload.getJSONArray("answers").let { array ->
                IntArray(array.length()) { index -> array.getInt(index) }
            }
        )
    }
}
