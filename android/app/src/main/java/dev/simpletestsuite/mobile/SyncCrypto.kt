package dev.simpletestsuite.mobile

import org.json.JSONObject
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

class SyncCryptoException(message: String) : Exception(message)

/** AES-256-GCM envelopes shared with the desktop (services/sync_crypto.py). */
object SyncCrypto {
    const val FORMAT = "simpletestsuite.sync"
    const val VAULT_FORMAT = "simpletestsuite.sync-vault"
    const val VERSION = 1
    const val ITERATIONS = 210_000
    private const val SALT_BYTES = 16
    private const val NONCE_BYTES = 12
    private val AAD = "simpletestsuite.sync:v1".toByteArray(Charsets.UTF_8)
    private val CHECK = "simpletestsuite-sync-check".toByteArray(Charsets.UTF_8)
    private val random = SecureRandom()

    fun createVault(passphrase: String): JSONObject {
        val salt = ByteArray(SALT_BYTES).also(random::nextBytes)
        val key = deriveKey(passphrase, salt, ITERATIONS)
        return JSONObject()
            .put("format", VAULT_FORMAT)
            .put("version", VERSION)
            .put(
                "kdf",
                JSONObject()
                    .put("algorithm", "PBKDF2-HMAC-SHA256")
                    .put("salt", encode(salt))
                    .put("iterations", ITERATIONS)
            )
            .put("check", encrypt(key, CHECK))
    }

    fun vaultKey(passphrase: String, vault: JSONObject): ByteArray {
        if (vault.optString("format") != VAULT_FORMAT) {
            throw SyncCryptoException("To nie jest sejf synchronizacji SimpleTestSuite.")
        }
        if (vault.optInt("version", 0) != VERSION) {
            throw SyncCryptoException("Nieobsługiwana wersja sejfu synchronizacji.")
        }
        val kdf = vault.optJSONObject("kdf")
            ?: throw SyncCryptoException("Sejf nie zawiera ustawień KDF.")
        if (kdf.optString("algorithm") != "PBKDF2-HMAC-SHA256") {
            throw SyncCryptoException("Nieobsługiwany KDF sejfu.")
        }
        val salt = decode(kdf.optString("salt"), "salt")
        if (salt.size != SALT_BYTES) throw SyncCryptoException("Niepoprawna sól sejfu.")
        val iterations = kdf.optInt("iterations", 0)
        val key = deriveKey(passphrase, salt, iterations)
        val valid = try {
            decrypt(key, vault.getJSONObject("check")).contentEquals(CHECK)
        } catch (_: Exception) {
            false
        }
        if (!valid) throw SyncCryptoException("Niepoprawne hasło synchronizacji.")
        return key
    }

    fun deriveKey(passphrase: String, salt: ByteArray, iterations: Int): ByteArray {
        if (passphrase.isEmpty()) throw SyncCryptoException("Hasło synchronizacji jest puste.")
        if (iterations < 100_000) throw SyncCryptoException("Zbyt mało iteracji KDF.")
        val spec = PBEKeySpec(passphrase.toCharArray(), salt, iterations, 256)
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
            .generateSecret(spec)
            .encoded
    }

    fun encrypt(key: ByteArray, plaintext: ByteArray): JSONObject {
        val nonce = ByteArray(NONCE_BYTES).also(random::nextBytes)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(
            Cipher.ENCRYPT_MODE,
            SecretKeySpec(key, "AES"),
            GCMParameterSpec(128, nonce)
        )
        cipher.updateAAD(AAD)
        return JSONObject()
            .put("format", FORMAT)
            .put("version", VERSION)
            .put("cipher", "AES-256-GCM")
            .put("nonce", encode(nonce))
            .put("data", encode(cipher.doFinal(plaintext)))
    }

    fun decrypt(key: ByteArray, envelope: JSONObject): ByteArray {
        if (envelope.optString("format") != FORMAT) {
            throw SyncCryptoException("To nie jest zaszyfrowany plik synchronizacji.")
        }
        if (envelope.optInt("version", 0) != VERSION) {
            throw SyncCryptoException("Nieobsługiwana wersja pliku synchronizacji.")
        }
        if (envelope.optString("cipher") != "AES-256-GCM") {
            throw SyncCryptoException("Nieobsługiwany szyfr.")
        }
        val nonce = decode(envelope.optString("nonce"), "nonce")
        if (nonce.size != NONCE_BYTES) throw SyncCryptoException("Niepoprawny nonce.")
        val data = decode(envelope.optString("data"), "data")
        return try {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(
                Cipher.DECRYPT_MODE,
                SecretKeySpec(key, "AES"),
                GCMParameterSpec(128, nonce)
            )
            cipher.updateAAD(AAD)
            cipher.doFinal(data)
        } catch (exception: Exception) {
            throw SyncCryptoException("Nie można odszyfrować pliku.")
        }
    }

    fun sealJson(key: ByteArray, payload: JSONObject): ByteArray =
        encrypt(key, payload.toString().toByteArray(Charsets.UTF_8)).toString().toByteArray(Charsets.UTF_8)

    fun openJson(key: ByteArray, raw: ByteArray): JSONObject {
        val envelope = runCatching { JSONObject(String(raw, Charsets.UTF_8)) }
            .getOrElse { throw SyncCryptoException("Plik synchronizacji nie jest JSON-em.") }
        return runCatching { JSONObject(String(decrypt(key, envelope), Charsets.UTF_8)) }
            .getOrElse { throw SyncCryptoException("Plik synchronizacji nie jest JSON-em.") }
    }

    private fun encode(value: ByteArray): String = Base64.getEncoder().encodeToString(value)

    private fun decode(value: String, name: String): ByteArray {
        if (value.isBlank()) throw SyncCryptoException("Brak pola $name.")
        return runCatching { Base64.getDecoder().decode(value) }
            .getOrElse { throw SyncCryptoException("Niepoprawne pole $name.") }
    }
}
