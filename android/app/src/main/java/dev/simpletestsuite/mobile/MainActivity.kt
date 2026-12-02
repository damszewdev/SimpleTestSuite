package dev.simpletestsuite.mobile

import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import dev.simpletestsuite.mobile.ui.theme.SimpleTestSuiteTheme
import kotlinx.coroutines.launch

private enum class Screen { HOME, SCAN, RESULT }

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            SimpleTestSuiteTheme {
                SimpleTestSuiteApp()
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SimpleTestSuiteApp() {
    var screen by remember { mutableStateOf(Screen.HOME) }
    var serverUrl by remember { mutableStateOf(ApiClient.DEFAULT_BASE_URL) }
    var sessionId by remember { mutableStateOf("default") }
    var scanResult by remember { mutableStateOf<ScanResponse?>(null) }

    val title = when (screen) {
        Screen.HOME -> "SimpleTestSuite"
        Screen.SCAN -> "Scan"
        Screen.RESULT -> "Result"
    }

    Scaffold(
        topBar = { TopAppBar(title = { Text(title) }) }
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .padding(16.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            when (screen) {
                Screen.HOME -> HomeScreen(
                    serverUrl = serverUrl,
                    onServerUrlChange = { serverUrl = it },
                    onScan = { screen = Screen.SCAN }
                )

                Screen.SCAN -> ScanScreen(
                    serverUrl = serverUrl,
                    sessionId = sessionId,
                    onSessionIdChange = { sessionId = it },
                    onBack = { screen = Screen.HOME },
                    onResult = { result ->
                        scanResult = result
                        screen = Screen.RESULT
                    }
                )

                Screen.RESULT -> ResultScreen(
                    result = scanResult,
                    onBack = { screen = Screen.SCAN },
                    onHome = { screen = Screen.HOME }
                )
            }
        }
    }
}

@Composable
private fun HomeScreen(
    serverUrl: String,
    onServerUrlChange: (String) -> Unit,
    onScan: () -> Unit
) {
    val scope = rememberCoroutineScope()
    var healthStatus by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(false) }

    Text(
        text = "Connect to the SimpleTestSuite server and verify it is reachable.",
        style = MaterialTheme.typography.bodyMedium
    )

    OutlinedTextField(
        value = serverUrl,
        onValueChange = onServerUrlChange,
        label = { Text("Server URL") },
        singleLine = true,
        modifier = Modifier.fillMaxWidth()
    )

    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button(
            onClick = {
                loading = true
                healthStatus = null
                scope.launch {
                    healthStatus = try {
                        val health = ApiClient.health(serverUrl)
                        "Status: ${health.status}, version: ${health.version}"
                    } catch (e: Exception) {
                        "Health check failed: ${e.message ?: "unknown error"}"
                    } finally {
                        loading = false
                    }
                }
            },
            enabled = !loading
        ) {
            Text(if (loading) "Checking..." else "Check health")
        }

        OutlinedButton(onClick = onScan) {
            Text("Scan")
        }
    }

    healthStatus?.let { status ->
        Card(modifier = Modifier.fillMaxWidth()) {
            Text(
                text = status,
                modifier = Modifier.padding(16.dp),
                style = MaterialTheme.typography.bodyMedium
            )
        }
    }
}

@Composable
private fun ScanScreen(
    serverUrl: String,
    sessionId: String,
    onSessionIdChange: (String) -> Unit,
    onBack: () -> Unit,
    onResult: (ScanResponse) -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var selectedUri by remember { mutableStateOf<Uri?>(null) }
    var selectedName by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(false) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        selectedUri = uri
        selectedName = uri?.let { queryDisplayName(context, it) }
        if (uri != null) {
            status = "Selected: ${selectedName ?: uri.toString()}"
        }
    }

    Text(
        text = "Pick a scanned image and upload it to the server.",
        style = MaterialTheme.typography.bodyMedium
    )

    OutlinedTextField(
        value = sessionId,
        onValueChange = onSessionIdChange,
        label = { Text("Session ID") },
        singleLine = true,
        modifier = Modifier.fillMaxWidth()
    )

    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(onClick = onBack, enabled = !loading) {
            Text("Back")
        }
        Button(onClick = { picker.launch("image/*") }, enabled = !loading) {
            Text("Pick image")
        }
    }

    Button(
        onClick = {
            val uri = selectedUri
            if (uri == null) {
                status = "Pick an image first."
                return@Button
            }
            loading = true
            status = "Uploading..."
            scope.launch {
                try {
                    val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
                        ?: throw IllegalStateException("Unable to read selected file")
                    val name = selectedName ?: "scan.jpg"
                    val type = context.contentResolver.getType(uri) ?: "image/jpeg"
                    val result = ApiClient.scan(serverUrl, sessionId, name, type, bytes)
                    onResult(result)
                } catch (e: Exception) {
                    status = "Upload failed: ${e.message ?: "unknown error"}"
                } finally {
                    loading = false
                }
            }
        },
        enabled = !loading,
        modifier = Modifier.fillMaxWidth()
    ) {
        Text(if (loading) "Uploading..." else "Upload scan")
    }

    status?.let {
        Card(modifier = Modifier.fillMaxWidth()) {
            Text(
                text = it,
                modifier = Modifier.padding(16.dp),
                style = MaterialTheme.typography.bodyMedium
            )
        }
    }
}

@Composable
private fun ResultScreen(
    result: ScanResponse?,
    onBack: () -> Unit,
    onHome: () -> Unit
) {
    if (result == null) {
        Text("No scan result available.")
        OutlinedButton(onClick = onHome) { Text("Home") }
        return
    }

    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Status", style = MaterialTheme.typography.labelLarge)
            Text(result.status, style = MaterialTheme.typography.bodyLarge)
        }
    }

    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Copy code", style = MaterialTheme.typography.labelLarge)
            Text(result.copyCode.ifBlank { "(empty)" }, style = MaterialTheme.typography.bodyLarge)
        }
    }

    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Answers", style = MaterialTheme.typography.labelLarge)
            if (result.answers.isEmpty()) {
                Text("(none)", style = MaterialTheme.typography.bodyMedium)
            } else {
                result.answers.forEach { (question, values) ->
                    Text("$question: ${values.joinToString(", ")}", style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
    }

    Spacer(modifier = Modifier.height(4.dp))

    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(onClick = onBack) { Text("Scan another") }
        Button(onClick = onHome) { Text("Home") }
    }
}

private fun queryDisplayName(context: android.content.Context, uri: Uri): String? {
    val cursor = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
        ?: return null
    cursor.use {
        val index = it.getColumnIndex(OpenableColumns.DISPLAY_NAME)
        if (index >= 0 && it.moveToFirst()) {
            return it.getString(index)
        }
    }
    return null
}
