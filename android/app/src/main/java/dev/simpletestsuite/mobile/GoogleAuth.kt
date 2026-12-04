package dev.simpletestsuite.mobile

import android.app.Activity
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.IntentSenderRequest
import com.google.android.gms.auth.api.identity.AuthorizationRequest
import com.google.android.gms.auth.api.identity.Identity
import com.google.android.gms.common.api.Scope

/** Requests the Drive app-data scope with the modern Play services API. */
object GoogleAuth {
    const val DRIVE_APPDATA = "https://www.googleapis.com/auth/drive.appdata"

    fun authorize(
        activity: Activity,
        launcher: ActivityResultLauncher<IntentSenderRequest>,
        onResult: (token: String?, error: String?) -> Unit
    ) {
        val request = AuthorizationRequest.builder()
            .setRequestedScopes(listOf(Scope(DRIVE_APPDATA)))
            .build()
        Identity.getAuthorizationClient(activity)
            .authorize(request)
            .addOnSuccessListener { result ->
                val pending = result.pendingIntent
                if (result.hasResolution() && pending != null) {
                    launcher.launch(
                        IntentSenderRequest.Builder(pending.intentSender).build()
                    )
                } else {
                    val token = result.accessToken
                    if (token.isNullOrBlank()) {
                        onResult(null, "Google nie zwrócił tokenu dostępu.")
                    } else {
                        onResult(token, null)
                    }
                }
            }
            .addOnFailureListener { error ->
                onResult(null, error.message ?: "Autoryzacja Google nie powiodła się.")
            }
    }
}
