package dev.simpletestsuite.mobile

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import com.google.android.gms.auth.api.identity.Identity
import dev.simpletestsuite.mobile.ui.theme.FailRed
import dev.simpletestsuite.mobile.ui.theme.PassGreen
import dev.simpletestsuite.mobile.ui.theme.SimpleTestSuiteTheme
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.time.Instant
import java.util.Date
import java.util.Locale

private sealed interface Screen {
    data object Home : Screen
    data object Scanner : Screen
    data class Result(val result: ScanResult, val replaced: Boolean) : Screen
    data object Results : Screen
    data class Detail(val result: ScanResult) : Screen
    data object Sync : Screen
}

private tailrec fun Context.findActivity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val context = LocalContext.current
            val prefs = remember { ThemePrefs(context) }
            var dark by remember { mutableStateOf(prefs.dark) }
            SimpleTestSuiteTheme(darkTheme = dark, dynamicColor = false) {
                ScannerRoot(
                    darkMode = dark,
                    onToggleTheme = {
                        dark = !dark
                        prefs.dark = dark
                    }
                )
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ScannerRoot(darkMode: Boolean, onToggleTheme: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val keyStore = remember { KeyStore(context) }
    val passphraseStore = remember { PassphraseStore(context) }
    val snackbar = remember { SnackbarHostState() }

    var keys by remember { mutableStateOf<List<MobileKey>>(emptyList()) }
    var keyStamps by remember { mutableStateOf<Map<String, Long>>(emptyMap()) }
    var scannedCounts by remember { mutableStateOf<Map<String, Int>>(emptyMap()) }
    var activeKey by remember { mutableStateOf<MobileKey?>(null) }
    var results by remember { mutableStateOf<List<ScanResult>>(emptyList()) }
    var screen by remember { mutableStateOf<Screen>(Screen.Home) }
    var processing by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var notice by remember { mutableStateOf<String?>(null) }
    var pendingOverwrite by remember { mutableStateOf<ScanResult?>(null) }
    var pendingDelete by remember { mutableStateOf<MobileKey?>(null) }
    var confirmClear by remember { mutableStateOf(false) }
    var resultPopup by remember { mutableStateOf<Pair<ScanResult, Boolean>?>(null) }
    var syncAuthorize by remember {
        mutableStateOf<((String?, String?) -> Unit)?>(null)
    }
    val syncLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartIntentSenderForResult()
    ) { result ->
        val callback = syncAuthorize
        syncAuthorize = null
        val data = result.data
        if (result.resultCode == Activity.RESULT_OK && data != null) {
            runCatching {
                Identity.getAuthorizationClient(context)
                    .getAuthorizationResultFromIntent(data)
                    .accessToken
            }.onSuccess { token ->
                if (token.isNullOrBlank()) {
                    callback?.invoke(null, "Google nie zwrócił tokenu dostępu.")
                } else {
                    callback?.invoke(token, null)
                }
            }.onFailure { error ->
                callback?.invoke(null, error.message ?: "Autoryzacja Google nie powiodła się.")
            }
        } else {
            callback?.invoke(null, "Autoryzacja Google została anulowana.")
        }
    }

    fun resultStoreFor(key: MobileKey): ResultStore =
        ResultStore(File(context.filesDir, "results/${key.id}.json"))

    fun refreshKeys() {
        val loaded = keyStore.list()
        keys = loaded
        keyStamps = loaded.associate { key -> key.id to keyStore.importedAt(key.id) }
        scannedCounts = loaded.associate { key -> key.id to resultStoreFor(key).load().size }
    }

    LaunchedEffect(Unit) {
        try {
            keyStore.migrateLegacy(
                File(context.filesDir, "mobile-key.json"),
                File(context.filesDir, "results.json")
            )
            refreshKeys()
        } catch (exception: Exception) {
            error = "Nie udało się wczytać kluczy: ${exception.message ?: "nieznany błąd"}"
        }
    }

    fun applyKey(raw: String) {
        try {
            val saved = keyStore.save(raw)
            refreshKeys()
            if (activeKey?.id == saved.id) {
                activeKey = saved
                results = resultStoreFor(saved).load()
            }
            screen = Screen.Home
            notice = "Klucz testu wczytany."
        } catch (exception: Exception) {
            error = "Nie udało się wczytać klucza: ${exception.message ?: "nieznany błąd"}"
        }
    }

    fun saveResult(result: ScanResult, replaced: Boolean) {
        val key = activeKey ?: return
        results = resultStoreFor(key).upsert(result)
        refreshKeys()
        screen = Screen.Result(result, replaced)
        resultPopup = result to replaced
    }

    fun processPhoto(file: File) {
        val key = activeKey ?: return
        processing = true
        scope.launch {
            try {
                val bitmap = withContext(Dispatchers.IO) { ImageLoader.load(file) }
                val page = try {
                    withContext(Dispatchers.Default) { OmrImage.read(bitmap, key.geometry) }
                } finally {
                    bitmap.recycle()
                }
                if (page.status != "ok" || page.copyCode == null) {
                    error = page.message.ifBlank { "Nie udało się odczytać arkusza." }
                    return@launch
                }
                val copy = key.copy(page.copyCode)
                if (copy == null) {
                    error = "Kod ${page.copyCode} nie należy do wczytanego klucza."
                    return@launch
                }
                val report = Grader.grade(copy, page.answers, key.negativePoints)
                var studentName = copy.student
                var groupName = copy.group
                var externalId = copy.externalId
                if (studentName.isBlank() && page.studentId != null) {
                    val match = key.students.firstOrNull {
                        normalizeDigits(it.externalId) == normalizeDigits(page.studentId)
                    }
                    if (match != null) {
                        studentName = match.name
                        groupName = match.group
                        externalId = match.externalId
                    } else {
                        studentName = "ID ${page.studentId}"
                    }
                }
                if (groupName.isBlank() && page.group != null) {
                    groupName = page.group
                }
                val result = ScanResult(
                    code = copy.code,
                    student = studentName,
                    group = groupName,
                    externalId = externalId,
                    score = report.score,
                    maxScore = report.maxScore,
                    answers = page.answers,
                    grades = report.questions,
                    ambiguous = page.bubbles.count { it.ambiguous },
                    scannedAt = Instant.now().toString()
                )
                val existing = results.firstOrNull { it.code == copy.code }
                if (existing != null) {
                    pendingOverwrite = result
                } else {
                    saveResult(result, replaced = false)
                }
            } catch (exception: Exception) {
                error = "Błąd odczytu: ${exception.message ?: "nieznany błąd"}"
            } finally {
                processing = false
                file.delete()
            }
        }
    }

    val importKey = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            scope.launch {
                try {
                    val raw = withContext(Dispatchers.IO) {
                        context.contentResolver.openInputStream(uri)
                            ?.bufferedReader()
                            ?.use { it.readText() }
                            ?: throw IllegalStateException("Nie można odczytać pliku.")
                    }
                    KeyParser.parse(raw)
                    applyKey(raw)
                } catch (exception: Exception) {
                    error = "Nie udało się wczytać klucza: ${exception.message ?: "nieznany błąd"}"
                }
            }
        }
    }

    val exportCsv = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("text/csv")
    ) { uri ->
        if (uri != null) {
            val snapshot = results
            scope.launch {
                try {
                    withContext(Dispatchers.IO) {
                        context.contentResolver.openOutputStream(uri)?.use { output ->
                            output.write(CsvExport.build(snapshot).toByteArray(Charsets.UTF_8))
                        } ?: throw IllegalStateException("Nie można zapisać pliku.")
                    }
                    notice = "Wyniki zapisane w CSV."
                } catch (exception: Exception) {
                    error = "Nie udało się zapisać CSV: ${exception.message ?: "nieznany błąd"}"
                }
            }
        }
    }

    fun openImport() {
        importKey.launch(arrayOf("application/json", "text/plain", "application/octet-stream", "*/*"))
    }

    fun openKey(key: MobileKey, target: Screen) {
        activeKey = key
        results = resultStoreFor(key).load()
        screen = target
    }

    fun back() {
        screen = when (screen) {
            is Screen.Detail -> Screen.Results
            else -> Screen.Home
        }
    }

    val title = when (val current = screen) {
        is Screen.Home -> "Klucze testów"
        is Screen.Scanner -> activeKey?.let { key ->
            val exam = key.examTitle.ifBlank { key.sessionName }
            if (key.sessionName.isNotBlank() && key.sessionName != exam) {
                "$exam · ${key.sessionName}"
            } else {
                exam
            }
        } ?: "Skanuj arkusz"
        is Screen.Result -> "Wynik skanu"
        is Screen.Results -> "Wyniki"
        is Screen.Detail -> "Szczegóły"
        is Screen.Sync -> "Synchronizacja"
    }

    BackHandler(enabled = screen !is Screen.Home) { back() }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(title) },
                navigationIcon = {
                    if (screen !is Screen.Home) {
                        TextButton(onClick = { back() }) { Text("Wróć") }
                    }
                },
                actions = {
                    TextButton(onClick = onToggleTheme) {
                        Text(if (darkMode) "Jasny" else "Ciemny")
                    }
                }
            )
        },
        snackbarHost = { SnackbarHost(snackbar) }
    ) { innerPadding ->
        Box(modifier = Modifier.fillMaxSize().padding(innerPadding)) {
            when (val current = screen) {
                is Screen.Home -> HomeScreen(
                    keys = keys,
                    stamps = keyStamps,
                    scanned = scannedCounts,
                    onImport = { openImport() },
                    onScan = { key -> openKey(key, Screen.Scanner) },
                    onResults = { key -> openKey(key, Screen.Results) },
                    onDelete = { key -> pendingDelete = key },
                    onSync = { screen = Screen.Sync }
                )

                is Screen.Scanner -> CameraScanner(
                    processing = processing,
                    onPhoto = { file -> processPhoto(file) },
                    onError = { error = it }
                )

                is Screen.Result -> ResultScreen(
                    result = current.result,
                    replaced = current.replaced,
                    onNext = { screen = Screen.Scanner },
                    onResults = { screen = Screen.Results },
                    onHome = { screen = Screen.Home }
                )

                is Screen.Results -> ResultsScreen(
                    key = activeKey,
                    results = results,
                    onOpen = { result -> screen = Screen.Detail(result) },
                    onExport = {
                        activeKey?.let { exportCsv.launch(csvFileName(it)) }
                    },
                    onClear = { confirmClear = true },
                    onHome = { screen = Screen.Home }
                )

                is Screen.Detail -> DetailScreen(
                    result = current.result,
                    onBack = { screen = Screen.Results }
                )

                is Screen.Sync -> SyncScreen(
                    passphraseStore = passphraseStore,
                    busy = processing,
                    onSync = { passphrase, remember, done ->
                        val activity = context.findActivity()
                        if (activity == null) {
                            done(null, "Brak aktywnego okna aplikacji.")
                        } else {
                            syncAuthorize = { token, error ->
                                if (token == null) {
                                    processing = false
                                    done(null, error)
                                } else {
                                    scope.launch {
                                        try {
                                            val report = withContext(Dispatchers.IO) {
                                                SyncManager(keyStore) { key -> resultStoreFor(key) }
                                                    .sync(token, passphrase)
                                            }
                                            runCatching {
                                                if (remember) passphraseStore.save(passphrase)
                                                else passphraseStore.clear()
                                            }
                                            refreshKeys()
                                            done(report, null)
                                        } catch (exception: Exception) {
                                            done(
                                                null,
                                                exception.message ?: "Synchronizacja nie powiodła się."
                                            )
                                        } finally {
                                            processing = false
                                        }
                                    }
                                }
                            }
                            processing = true
                            GoogleAuth.authorize(activity, syncLauncher) { token, error ->
                                val callback = syncAuthorize
                                syncAuthorize = null
                                callback?.invoke(token, error)
                            }
                        }
                    },
                    onBack = { screen = Screen.Home }
                )
            }
            resultPopup?.let { (result, replaced) ->
                ScanResultPopup(
                    result = result,
                    key = activeKey,
                    replaced = replaced,
                    onDismiss = { resultPopup = null },
                    onNext = {
                        resultPopup = null
                        screen = Screen.Scanner
                    },
                    onResults = {
                        resultPopup = null
                        screen = Screen.Results
                    }
                )
            }
        }
    }

    LaunchedEffect(notice) {
        notice?.let {
            snackbar.showSnackbar(it)
            notice = null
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

    pendingOverwrite?.let { result ->
        AlertDialog(
            onDismissRequest = { pendingOverwrite = null },
            title = { Text("Arkusz już zeskanowany") },
            text = {
                Text(
                    "${result.student.ifBlank { result.code }} ma już wynik " +
                        "${formatScore(result.score)} / ${formatScore(result.maxScore)}. " +
                        "Nadpisać go nowym skanem?"
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    pendingOverwrite = null
                    saveResult(result, replaced = true)
                }) { Text("Nadpisz") }
            },
            dismissButton = {
                TextButton(onClick = { pendingOverwrite = null }) { Text("Anuluj") }
            }
        )
    }

    pendingDelete?.let { key ->
        AlertDialog(
            onDismissRequest = { pendingDelete = null },
            title = { Text("Usunąć klucz?") },
            text = { Text("Usunięty zostanie klucz „${key.examTitle.ifBlank { key.sessionName }}” i jego wyniki.") },
            confirmButton = {
                TextButton(onClick = {
                    keyStore.delete(key.id)
                    resultStoreFor(key).clear()
                    if (activeKey?.id == key.id) {
                        activeKey = null
                        results = emptyList()
                        screen = Screen.Home
                    }
                    pendingDelete = null
                    refreshKeys()
                    notice = "Klucz usunięty."
                }) { Text("Usuń") }
            },
            dismissButton = {
                TextButton(onClick = { pendingDelete = null }) { Text("Anuluj") }
            }
        )
    }

    if (confirmClear) {
        AlertDialog(
            onDismissRequest = { confirmClear = false },
            title = { Text("Wyczyścić wyniki?") },
            text = { Text("Usunięte zostaną wszystkie skany zapisane dla tego klucza.") },
            confirmButton = {
                TextButton(onClick = {
                    activeKey?.let { resultStoreFor(it).clear() }
                    results = emptyList()
                    confirmClear = false
                    refreshKeys()
                    notice = "Wyniki wyczyszczone."
                }) { Text("Wyczyść") }
            },
            dismissButton = {
                TextButton(onClick = { confirmClear = false }) { Text("Anuluj") }
            }
        )
    }
}

@Composable
private fun SyncScreen(
    passphraseStore: PassphraseStore,
    busy: Boolean,
    onSync: (passphrase: String, remember: Boolean, done: (SyncReport?, String?) -> Unit) -> Unit,
    onBack: () -> Unit
) {
    val saved = remember { passphraseStore.load() }
    var passphrase by remember { mutableStateOf(saved.orEmpty()) }
    var remember by remember { mutableStateOf(saved != null) }
    var message by remember { mutableStateOf<String?>(null) }
    var report by remember { mutableStateOf<SyncReport?>(null) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Text(
                    "Logowanie Google i szyfrowana synchronizacja",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    "Komputer wysyła klucze sprawdzianów, a telefon pobiera je i " +
                        "odsyła wyniki skanów. Pliki na Dysku Google są szyfrowane " +
                        "AES-256-GCM; bez hasła nie da się ich odczytać.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                OutlinedTextField(
                    value = passphrase,
                    onValueChange = { passphrase = it },
                    label = { Text("Hasło synchronizacji") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth()
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        "Pamiętaj hasło na tym telefonie",
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.weight(1f)
                    )
                    Switch(checked = remember, onCheckedChange = { remember = it })
                }
                Button(
                    onClick = {
                        if (passphrase.isBlank()) {
                            message = "Podaj hasło synchronizacji."
                        } else {
                            message = "Łączę z Google Drive…"
                            report = null
                            onSync(passphrase, remember) { result, error ->
                                if (error != null) {
                                    message = error
                                } else {
                                    report = result
                                    message = "Synchronizacja zakończona."
                                }
                            }
                        }
                    },
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(if (busy) "Pracuję…" else "Zaloguj / synchronizuj z Google Drive")
                }
                if (busy) {
                    LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                }
            }
        }

        report?.let { result ->
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Text(
                        "Wynik",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text("Pobrane klucze: ${result.keysImported}")
                    Text("Wysłane pliki wyników: ${result.resultsUploaded}")
                    if (result.vaultCreated) Text("Utworzono nowy sejf synchronizacji.")
                }
            }
        }

        message?.let { text ->
            Text(
                text,
                style = MaterialTheme.typography.bodySmall,
                color = if (text.contains("Nie ", ignoreCase = true) ||
                    text.contains("błąd", ignoreCase = true)
                ) {
                    MaterialTheme.colorScheme.error
                } else {
                    MaterialTheme.colorScheme.onSurfaceVariant
                }
            )
        }

        Text(
            "Google: przy pierwszym połączeniu wybierz konto i zezwól aplikacji " +
                "na dostęp do ukrytego folderu SimpleTestSuite na Dysku. " +
                "To samo hasło wpisz na komputerze w ekranie Synchronizacja.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )

        OutlinedButton(onClick = onBack, modifier = Modifier.fillMaxWidth()) {
            Text("Wróć")
        }
    }
}

@Composable
private fun HomeScreen(
    keys: List<MobileKey>,
    stamps: Map<String, Long>,
    scanned: Map<String, Int>,
    onImport: () -> Unit,
    onScan: (MobileKey) -> Unit,
    onResults: (MobileKey) -> Unit,
    onDelete: (MobileKey) -> Unit,
    onSync: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    "Wgrane klucze",
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    "Wybierz test i skanuj jego arkusze. Każdy klucz ma osobne wyniki.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = onSync) { Text("Synchronizacja") }
                Button(onClick = onImport) { Text("Wgraj klucz") }
            }
        }

        if (keys.isEmpty()) {
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(18.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Text(
                        "Nie ma jeszcze kluczy",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text(
                        "W aplikacji na komputerze otwórz sprawdzian i kliknij " +
                            "„Klucz do telefonu”. Wczytaj tutaj plik JSON.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Button(onClick = onImport, modifier = Modifier.fillMaxWidth()) {
                        Text("Wybierz plik klucza")
                    }
                }
            }
        } else {
            keys.forEach { key ->
                Card(modifier = Modifier.fillMaxWidth()) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Text(
                            key.examTitle.ifBlank { key.sessionName },
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold
                        )
                        Text(
                            listOfNotNull(
                                key.sessionName.takeIf { it.isNotBlank() },
                                key.sessionDate.takeIf { it.isNotBlank() },
                                key.group.takeIf { it.isNotBlank() }
                            ).joinToString(" · "),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        HorizontalDivider(modifier = Modifier.padding(vertical = 4.dp))
                        Text(
                            "Arkusze: ${scanned[key.id] ?: 0} / ${key.copies.size}",
                            style = MaterialTheme.typography.bodyMedium
                        )
                        if ((stamps[key.id] ?: 0L) > 0L) {
                            Text(
                                "Wgrany: ${formatDate(stamps[key.id] ?: 0L)}",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(
                                onClick = { onScan(key) },
                                enabled = key.copies.isNotEmpty()
                            ) { Text("Skanuj") }
                            OutlinedButton(onClick = { onResults(key) }) { Text("Wyniki") }
                            TextButton(onClick = { onDelete(key) }) {
                                Text("Usuń", color = MaterialTheme.colorScheme.error)
                            }
                        }
                    }
                }
            }
        }
        Spacer(modifier = Modifier.height(8.dp))
    }
}

@Composable
private fun ScanResultPopup(
    result: ScanResult,
    key: MobileKey?,
    replaced: Boolean,
    onDismiss: () -> Unit,
    onNext: () -> Unit,
    onResults: () -> Unit
) {
    val passed = key?.isPassed(result.percent) ?: (result.percent >= 50.0)
    val grade = key?.gradeFor(result.percent).orEmpty().ifBlank { "—" }
    val accent = if (passed) PassGreen else FailRed
    Dialog(onDismissRequest = onDismiss) {
        Surface(
            modifier = Modifier.fillMaxWidth().padding(8.dp),
            shape = RoundedCornerShape(26.dp),
            tonalElevation = 10.dp,
            color = MaterialTheme.colorScheme.surface
        ) {
            Column(
                modifier = Modifier.padding(24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text(
                    if (replaced) "Wynik nadpisany" else "Wynik skanu",
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Text(
                    result.student.ifBlank { "Arkusz ${result.code}" },
                    style = MaterialTheme.typography.titleLarge,
                    fontWeight = FontWeight.Bold,
                    textAlign = TextAlign.Center
                )
                Text(
                    "Kod: ${result.code}" +
                        if (result.group.isNotBlank()) " · ${result.group}" else "",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center
                )
                Text(
                    "OCENA",
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    grade,
                    fontSize = 72.sp,
                    lineHeight = 76.sp,
                    fontWeight = FontWeight.ExtraBold,
                    color = accent
                )
                Text(
                    "${formatScore(result.score)} / ${formatScore(result.maxScore)} pkt",
                    fontSize = 28.sp,
                    fontWeight = FontWeight.Bold,
                    textAlign = TextAlign.Center
                )
                Text(
                    "${formatScore(result.percent)}%",
                    fontSize = 24.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = accent
                )
                Surface(
                    color = accent,
                    shape = RoundedCornerShape(16.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        if (passed) "ZDANE" else "NIEZDANE",
                        color = Color.White,
                        fontSize = 30.sp,
                        fontWeight = FontWeight.ExtraBold,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.padding(vertical = 12.dp)
                    )
                }
                Spacer(modifier = Modifier.height(4.dp))
                Button(onClick = onNext, modifier = Modifier.fillMaxWidth()) {
                    Text("Skanuj następny arkusz")
                }
                OutlinedButton(onClick = onResults, modifier = Modifier.fillMaxWidth()) {
                    Text("Wyniki")
                }
                TextButton(onClick = onDismiss) { Text("Zamknij") }
            }
        }
    }
}

@Composable
private fun ResultScreen(
    result: ScanResult,
    replaced: Boolean,
    onNext: () -> Unit,
    onResults: () -> Unit,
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
            if (replaced) "Wynik nadpisany" else "Arkusz odczytany",
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            result.student.ifBlank { "Arkusz ${result.code}" },
            style = MaterialTheme.typography.titleMedium
        )
        Text(
            "Kod: ${result.code}" + if (result.group.isNotBlank()) " · ${result.group}" else "",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )

        Card(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(18.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                Text(
                    "${formatScore(result.score)} / ${formatScore(result.maxScore)}",
                    style = MaterialTheme.typography.displaySmall,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    "${formatScore(result.percent)}%",
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.primary
                )
            }
        }

        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            CountTile("Dobrze", result.correct, Modifier.weight(1f))
            CountTile("Źle", result.wrong, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            CountTile("Puste", result.blank, Modifier.weight(1f))
            CountTile("Niejasne", result.ambiguous, Modifier.weight(1f))
        }

        if (result.ambiguous > 0) {
            Text(
                "Niejasne pola są liczone jak puste. Warto sprawdzić arkusz ręcznie.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error
            )
        }

        Button(onClick = onNext, modifier = Modifier.fillMaxWidth()) {
            Text("Skanuj następny arkusz")
        }
        OutlinedButton(onClick = onResults, modifier = Modifier.fillMaxWidth()) {
            Text("Wyniki")
        }
        OutlinedButton(onClick = onHome, modifier = Modifier.fillMaxWidth()) {
            Text("Strona główna")
        }
    }
}

@Composable
private fun ResultsScreen(
    key: MobileKey?,
    results: List<ScanResult>,
    onOpen: (ScanResult) -> Unit,
    onExport: () -> Unit,
    onClear: () -> Unit,
    onHome: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        val total = key?.copies?.size ?: 0
        val scanned = results.size
        val average = if (results.isEmpty()) 0.0 else results.map { it.percent }.average()

        Card(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Text(
                    "Zeskanowano $scanned z $total",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold
                )
                LinearProgressIndicator(
                    progress = { if (total > 0) scanned.toFloat() / total else 0f },
                    modifier = Modifier.fillMaxWidth()
                )
                Text(
                    "Średni wynik: ${formatScore(average)}%",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }

        if (results.isEmpty()) {
            Text(
                "Nie ma jeszcze żadnego wyniku. Wróć i zeskanuj pierwszy arkusz.",
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }

        results
            .sortedWith(compareBy({ it.student.ifBlank { it.code } }, { it.code }))
            .forEach { result ->
                Card(
                    modifier = Modifier.fillMaxWidth().clickable { onOpen(result) }
                ) {
                    Row(
                        modifier = Modifier.padding(16.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                result.student.ifBlank { "Arkusz ${result.code}" },
                                fontWeight = FontWeight.SemiBold
                            )
                            Text(
                                "Kod: ${result.code}" +
                                    if (result.group.isNotBlank()) " · ${result.group}" else "",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        Column(horizontalAlignment = Alignment.End) {
                            Text(
                                "${formatScore(result.score)} / ${formatScore(result.maxScore)}",
                                fontWeight = FontWeight.SemiBold
                            )
                            Text(
                                "${formatScore(result.percent)}%",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.primary
                            )
                        }
                    }
                }
            }

        val missing = key?.copies?.filter { copy -> results.none { it.code == copy.code } }.orEmpty()
        if (missing.isNotEmpty()) {
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Text("Brak skanu (${missing.size})", fontWeight = FontWeight.SemiBold)
                    missing.forEach { copy ->
                        Text(
                            "${copy.student.ifBlank { copy.code }} · ${copy.code}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
            }
        }

        Button(
            onClick = onExport,
            enabled = results.isNotEmpty(),
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("Eksport CSV")
        }
        OutlinedButton(
            onClick = onClear,
            enabled = results.isNotEmpty(),
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("Wyczyść wyniki")
        }
        OutlinedButton(onClick = onHome, modifier = Modifier.fillMaxWidth()) {
            Text("Strona główna")
        }
    }
}

@Composable
private fun DetailScreen(result: ScanResult, onBack: () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(
            result.student.ifBlank { "Arkusz ${result.code}" },
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            "Kod: ${result.code} · Wynik: ${formatScore(result.score)} / " +
                "${formatScore(result.maxScore)} (${formatScore(result.percent)}%)",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        HorizontalDivider()

        result.grades.sortedBy { it.number }.forEach { grade ->
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(12.dp),
                    verticalArrangement = Arrangement.spacedBy(2.dp)
                ) {
                    Text(
                        "Pytanie ${grade.number} · ${statusLabel(grade.status)}",
                        fontWeight = FontWeight.SemiBold,
                        color = statusColor(grade.status)
                    )
                    Text(
                        "Wybrano: ${optionsText(grade.selected)} · klucz: " +
                            optionsText(grade.expected),
                        style = MaterialTheme.typography.bodySmall
                    )
                    Text(
                        "${formatScore(grade.points)} / ${formatScore(grade.maxPoints)} pkt",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        }

        OutlinedButton(onClick = onBack, modifier = Modifier.fillMaxWidth()) {
            Text("Wróć do wyników")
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

private fun normalizeDigits(value: String): String {
    val digits = value.filter { it.isDigit() }
    if (digits.isEmpty()) return ""
    return digits.trimStart('0').ifBlank { "0" }
}

private fun formatScore(value: Double): String =
    if (value % 1.0 == 0.0) {
        value.toInt().toString()
    } else {
        String.format(Locale.US, "%.2f", value).trimEnd('0').trimEnd('.')
    }

private fun formatDate(millis: Long): String =
    SimpleDateFormat("dd.MM.yyyy HH:mm", Locale.getDefault()).format(Date(millis))

private fun optionsText(options: List<Int>): String =
    if (options.isEmpty()) "—" else options.joinToString(", ") { optionLetter(it) }

private fun optionLetter(index: Int): String =
    if (index in 0..25) ('A' + index).toString() else (index + 1).toString()

private fun statusLabel(status: String): String = when (status) {
    "correct" -> "dobrze"
    "wrong" -> "źle"
    "blank" -> "brak odpowiedzi"
    "invalid" -> "błędna odpowiedź"
    else -> status
}

@Composable
private fun statusColor(status: String) = when (status) {
    "correct" -> MaterialTheme.colorScheme.primary
    "wrong", "invalid" -> MaterialTheme.colorScheme.error
    else -> MaterialTheme.colorScheme.onSurfaceVariant
}

private fun csvFileName(key: MobileKey): String {
    val base = (key.sessionName.ifBlank { key.examTitle })
        .replace(Regex("[^A-Za-z0-9._-]+"), "-")
        .trim('-')
        .ifBlank { "wyniki" }
    return "$base.csv"
}
