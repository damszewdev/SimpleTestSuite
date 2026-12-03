package dev.simpletestsuite.mobile

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import dev.simpletestsuite.mobile.ui.theme.SimpleTestSuiteTheme
import kotlinx.coroutines.launch
import java.io.File

private sealed interface Screen {
    data object Home : Screen
    data class Scan(val session: SessionSummary) : Screen
    data class Result(val session: SessionSummary, val response: ScanResponse) : Screen
}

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
    val context = LocalContext.current
    val prefs = remember { Prefs(context) }
    val scope = rememberCoroutineScope()

    var serverUrl by remember { mutableStateOf(prefs.serverUrl) }
    var sessions by remember { mutableStateOf<List<SessionSummary>>(emptyList()) }
    var screen by remember { mutableStateOf<Screen>(Screen.Home) }
    var loadingSessions by remember { mutableStateOf(false) }
    var uploading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var connectedVersion by remember { mutableStateOf<String?>(null) }

    fun loadSessions(baseUrl: String, quiet: Boolean = false) {
        if (!quiet) loadingSessions = true
        scope.launch {
            try {
                val normalized = ApiClient.normalizeBaseUrl(baseUrl)
                val health = ApiClient.health(normalized)
                val list = ApiClient.sessions(normalized)
                serverUrl = normalized
                prefs.serverUrl = normalized
                connectedVersion = health.version
                sessions = list
                val current = (screen as? Screen.Scan)?.session
                    ?: (screen as? Screen.Result)?.session
                if (current != null) {
                    list.firstOrNull { it.id == current.id }?.let { fresh ->
                        screen = when (val active = screen) {
                            is Screen.Scan -> Screen.Scan(fresh)
                            is Screen.Result -> Screen.Result(fresh, active.response)
                            else -> screen
                        }
                    }
                }
            } catch (exception: Exception) {
                if (!quiet) {
                    error = "Nie udało się połączyć: ${exception.message ?: "nieznany błąd"}"
                    connectedVersion = null
                }
            } finally {
                loadingSessions = false
            }
        }
    }

    LaunchedEffect(Unit) {
        if (serverUrl.isNotBlank()) loadSessions(serverUrl)
    }

    fun upload(session: SessionSummary, file: File) {
        uploading = true
        scope.launch {
            try {
                val response = ApiClient.scan(
                    serverUrl,
                    session.id,
                    file.name,
                    "image/jpeg",
                    file.readBytes()
                )
                if (response.status == "ok") {
                    screen = Screen.Result(session, response)
                    loadSessions(serverUrl, quiet = true)
                } else {
                    error = response.message ?: "Nie udało się odczytać arkusza. Spróbuj jeszcze raz."
                }
            } catch (exception: Exception) {
                error = "Błąd wysyłania: ${exception.message ?: "nieznany błąd"}"
            } finally {
                uploading = false
                file.delete()
            }
        }
    }

    val title = when (val current = screen) {
        is Screen.Home -> "SimpleTestSuite Skaner"
        is Screen.Scan -> current.session.name
        is Screen.Result -> "Wynik skanu"
    }

    BackHandler(enabled = screen !is Screen.Home) {
        screen = Screen.Home
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(title) },
                navigationIcon = {
                    if (screen !is Screen.Home) {
                        TextButton(onClick = { screen = Screen.Home }) { Text("Wróć") }
                    }
                }
            )
        }
    ) { innerPadding ->
        Box(modifier = Modifier.fillMaxSize().padding(innerPadding)) {
            when (val current = screen) {
                is Screen.Home -> HomeScreen(
                    serverUrl = serverUrl,
                    onServerUrlChange = { serverUrl = it },
                    sessions = sessions.filter { it.copies > 0 },
                    loading = loadingSessions,
                    version = connectedVersion,
                    onConnect = { loadSessions(serverUrl) },
                    onRefresh = { loadSessions(serverUrl) },
                    onOpen = { session ->
                        prefs.lastSessionId = session.id
                        screen = Screen.Scan(session)
                    }
                )

                is Screen.Scan -> CameraScanner(
                    uploading = uploading,
                    onPhoto = { file -> upload(current.session, file) },
                    onError = { error = it }
                )

                is Screen.Result -> ResultScreen(
                    session = current.session,
                    response = current.response,
                    onNext = { screen = Screen.Scan(current.session) },
                    onHome = { screen = Screen.Home }
                )
            }
        }
    }

    error?.let { message ->
        AlertDialog(
            onDismissRequest = { error = null },
            title = { Text("Nie udało się") },
            text = { Text(message) },
            confirmButton = {
                TextButton(onClick = { error = null }) { Text("OK") }
            }
        )
    }
}

@Composable
private fun HomeScreen(
    serverUrl: String,
    onServerUrlChange: (String) -> Unit,
    sessions: List<SessionSummary>,
    loading: Boolean,
    version: String?,
    onConnect: () -> Unit,
    onRefresh: () -> Unit,
    onOpen: (SessionSummary) -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Text(
            text = "Skanuj arkusze telefonem",
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            text = "Wybierz sprawdzian, zrób zdjęcie arkusza, a program odczyta kod QR, znaczniki i odpowiedzi.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )

        Card(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Text("Serwer", style = MaterialTheme.typography.titleMedium)
                OutlinedTextField(
                    value = serverUrl,
                    onValueChange = onServerUrlChange,
                    label = { Text("Adres serwera") },
                    placeholder = { Text("http://192.168.1.10:8766") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                Text(
                    text = "Adres znajdziesz na komputerze: Ustawienia → Skanowanie telefonem. Telefon musi być w tej samej sieci Wi-Fi.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = onConnect, enabled = !loading) {
                        Text(if (loading) "Łączę…" else "Połącz")
                    }
                    OutlinedButton(onClick = onRefresh, enabled = !loading) {
                        Text("Odśwież")
                    }
                }
                if (version != null) {
                    Text(
                        text = "Połączono · wersja $version",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "Sprawdziany",
                style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.weight(1f)
            )
            if (loading) CircularProgressIndicator(modifier = Modifier.size(22.dp))
        }

        if (sessions.isEmpty() && !loading) {
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Brak sprawdzianów", fontWeight = FontWeight.SemiBold)
                    Text(
                        "Zbuduj PDF sprawdzianu w aplikacji na komputerze, a potem odśwież tę listę.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        }

        sessions.forEach { session ->
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onOpen(session) }
            ) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Text(session.name, style = MaterialTheme.typography.titleMedium)
                    Text(
                        listOfNotNull(session.exam, session.date, session.group)
                            .joinToString(" · "),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    HorizontalDivider(modifier = Modifier.padding(vertical = 6.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                        Text("Arkusze: ${session.copies}", style = MaterialTheme.typography.bodySmall)
                        Text("Zeskanowane: ${session.scanned}", style = MaterialTheme.typography.bodySmall)
                        Text("Oceny: ${session.graded}", style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(12.dp))
    }
}

@Composable
private fun ResultScreen(
    session: SessionSummary,
    response: ScanResponse,
    onNext: () -> Unit,
    onHome: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Text(
            text = if (response.status == "ok") "Arkusz odczytany" else "Nie udało się odczytać",
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            text = session.name,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )

        if (response.message != null) {
            Card(modifier = Modifier.fillMaxWidth()) {
                Text(
                    response.message,
                    modifier = Modifier.padding(16.dp),
                    color = MaterialTheme.colorScheme.error
                )
            }
        }

        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            CountTile("Strony", response.summary.pages, Modifier.weight(1f))
            CountTile("Dopasowane", response.summary.matched, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            CountTile("Ręczne", response.summary.manual, Modifier.weight(1f))
            CountTile("Nieznane", response.summary.unknown, Modifier.weight(1f))
            CountTile("Błędy", response.summary.errors, Modifier.weight(1f))
        }

        if (response.pages.isNotEmpty()) {
            Text("Strony", style = MaterialTheme.typography.titleMedium)
            response.pages.forEach { page ->
                Card(modifier = Modifier.fillMaxWidth()) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(2.dp)
                    ) {
                        Text(
                            "Strona ${page.page} · ${statusLabel(page.status)}",
                            fontWeight = FontWeight.SemiBold
                        )
                        if (page.student != null) {
                            Text(page.student, style = MaterialTheme.typography.bodyMedium)
                        }
                        if (page.score != null) {
                            Text(
                                "Wynik: ${formatScore(page.score)} / ${formatScore(page.maxScore)}",
                                style = MaterialTheme.typography.bodySmall
                            )
                        }
                        if (page.copyCode != null) {
                            Text("Kod: ${page.copyCode}", style = MaterialTheme.typography.bodySmall)
                        }
                        if (page.message != null) {
                            Text(
                                page.message,
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }
            }
        }

        Button(onClick = onNext, modifier = Modifier.fillMaxWidth()) {
            Text("Skanuj następny arkusz")
        }
        OutlinedButton(onClick = onHome, modifier = Modifier.fillMaxWidth()) {
            Text("Lista sprawdzianów")
        }
    }
}

@Composable
private fun CountTile(label: String, value: Int, modifier: Modifier = Modifier) {
    Card(modifier = modifier) {
        Column(modifier = Modifier.padding(12.dp)) {
            Text(value.toString(), style = MaterialTheme.typography.headlineSmall)
            Text(
                label,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

private fun formatScore(value: Double?): String {
    if (value == null) return "?"
    return if (value % 1.0 == 0.0) {
        value.toInt().toString()
    } else {
        String.format(java.util.Locale.US, "%.2f", value).trimEnd('0').trimEnd('.')
    }
}

private fun statusLabel(value: String): String = when (value) {
    "ok" -> "dopasowana"
    "manual" -> "ręczne odpowiedzi"
    "unknown" -> "nieznany arkusz"
    "error" -> "błąd"
    else -> value
}
