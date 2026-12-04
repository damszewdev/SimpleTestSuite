package dev.simpletestsuite.mobile

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

class SyncManagerTest {
    private class FakeDrive : DriveApi {
        val data = linkedMapOf<String, ByteArray>()
        val ids = linkedMapOf<String, String>()

        override fun files(): List<DriveFile> =
            data.keys.map { DriveFile(ids.getValue(it), it, "") }

        override fun download(fileId: String): ByteArray =
            data.getValue(ids.entries.first { it.value == fileId }.key)

        override fun upload(name: String, data: ByteArray, existingId: String?): DriveFile {
            if (existingId == null) ids[name] = "id-${ids.size + 1}"
            this.data[name] = data
            return DriveFile(ids.getValue(name), name, "")
        }
    }

    @Test
    fun pullsKeysAndUploadsMergedResults() {
        val dir = Files.createTempDirectory("sts-sync").toFile()
        val keyStore = KeyStore(File(dir, "keys"))
        val keyRaw = javaClass.classLoader!!.getResourceAsStream("demo-key.json")!!
            .use { it.readBytes() }
        val mobileKey = KeyStore(File(dir, "keys")).save(String(keyRaw, Charsets.UTF_8))
        val resultStore = ResultStore(File(dir, "results/${mobileKey.id}.json"))
        resultStore.save(
            listOf(
                ScanResult(
                    code = "DEMO-F0001",
                    student = "Anna Kowalska",
                    group = "1A",
                    externalId = "S001",
                    score = 2.0,
                    maxScore = 2.0,
                    answers = mapOf(1 to listOf(0)),
                    grades = emptyList(),
                    ambiguous = 0,
                    scannedAt = "2026-12-04T10:00:00Z"
                )
            )
        )

        val passphrase = "wspólne hasło"
        val vault = SyncCrypto.createVault(passphrase)
        val cryptoKey = SyncCrypto.vaultKey(passphrase, vault)
        val drive = FakeDrive()
        drive.upload(SyncManager.VAULT_NAME, vault.toString().toByteArray())
        drive.upload(
            "sts-key-${mobileKey.id}.sts",
            SyncCrypto.sealJson(cryptoKey, JSONObject(String(keyRaw, Charsets.UTF_8)))
        )

        val report = SyncManager(keyStore) { resultStore }.sync(drive, passphrase)

        assertEquals(1, report.keysImported)
        assertEquals(1, report.resultsUploaded)
        assertEquals(false, report.vaultCreated)
        val remote = drive.data.getValue("sts-results-${mobileKey.id}.sts")
        val payload = SyncCrypto.openJson(cryptoKey, remote)
        assertEquals(SyncManager.RESULTS_FORMAT, payload.getString("format"))
        assertTrue(payload.getJSONArray("results").length() == 1)
        assertEquals(
            "DEMO-F0001",
            payload.getJSONArray("results").getJSONObject(0).getString("code")
        )
    }
}
