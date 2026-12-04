package dev.simpletestsuite.mobile

import org.json.JSONArray
import org.json.JSONObject

data class SyncReport(
    val keysImported: Int,
    val resultsUploaded: Int,
    val vaultCreated: Boolean
)

/** Pulls answer keys and pushes scan results through the encrypted vault. */
class SyncManager(
    private val keyStore: KeyStore,
    private val resultStoreFor: (MobileKey) -> ResultStore
) {
    fun sync(token: String, passphrase: String): SyncReport =
        sync(DriveClient(token), passphrase)

    fun sync(drive: DriveApi, passphrase: String): SyncReport {
        if (passphrase.isBlank()) throw SyncCryptoException("Podaj hasło synchronizacji.")
        val files = drive.files().associateBy { it.name }
        val vaultFile = files[VAULT_NAME]
        val created = vaultFile == null
        val key = if (vaultFile != null) {
            SyncCrypto.vaultKey(passphrase, JSONObject(String(drive.download(vaultFile.id), Charsets.UTF_8)))
        } else {
            val vault = SyncCrypto.createVault(passphrase)
            drive.upload(VAULT_NAME, vault.toString().toByteArray(Charsets.UTF_8))
            SyncCrypto.vaultKey(passphrase, vault)
        }

        var imported = 0
        for (file in files.values) {
            if (!file.name.startsWith(KEY_PREFIX) || !file.name.endsWith(".sts")) continue
            val payload = SyncCrypto.openJson(key, drive.download(file.id))
            if (payload.optString("format") != KeyParser.FORMAT) {
                throw SyncCryptoException("Plik ${file.name} nie jest kluczem testu.")
            }
            keyStore.save(payload.toString())
            imported += 1
        }

        var uploaded = 0
        for (mobileKey in keyStore.list()) {
            val store = resultStoreFor(mobileKey)
            val local = store.load()
            val name = "$RESULTS_PREFIX${mobileKey.id}.sts"
            val existing = files[name]
            val remote = if (existing == null) {
                emptyList()
            } else {
                val envelope = JSONObject(String(drive.download(existing.id), Charsets.UTF_8))
                val payload = SyncCrypto.openJson(key, envelope.toString().toByteArray(Charsets.UTF_8))
                if (payload.optString("format") != RESULTS_FORMAT) {
                    throw SyncCryptoException("Plik $name nie jest plikiem wyników.")
                }
                val array = payload.optJSONArray("results") ?: JSONArray()
                store.decode(array.toString())
            }
            val merged = LinkedHashMap<String, ScanResult>()
            for (result in remote) merged[result.code] = result
            for (result in local) {
                val current = merged[result.code]
                if (current == null || result.scannedAt >= current.scannedAt) {
                    merged[result.code] = result
                }
            }
            if (merged.isEmpty()) continue
            val payload = JSONObject()
                .put("format", RESULTS_FORMAT)
                .put("version", 1)
                .put("key_id", mobileKey.id)
                .put("results", JSONArray(store.encode(merged.values.toList())))
            drive.upload(name, SyncCrypto.sealJson(key, payload), existing?.id)
            uploaded += 1
        }
        return SyncReport(imported, uploaded, created)
    }

    companion object {
        const val VAULT_NAME = "sts-vault.json"
        const val KEY_PREFIX = "sts-key-"
        const val RESULTS_PREFIX = "sts-results-"
        const val RESULTS_FORMAT = "simpletestsuite.mobile-results"
    }
}
