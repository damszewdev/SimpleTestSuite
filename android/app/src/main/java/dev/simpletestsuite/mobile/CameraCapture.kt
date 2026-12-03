package dev.simpletestsuite.mobile

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.view.Surface
import android.view.WindowManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.suspendCancellableCoroutine
import java.io.File
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * CameraX preview with a document frame.  The captured JPEG is handed back to
 * the caller, which runs the local OMR pipeline on it.
 */
@Composable
fun CameraScanner(
    processing: Boolean,
    onPhoto: (File) -> Unit,
    onError: (String) -> Unit,
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current

    DisposableEffect(Unit) {
        val activity = context as? Activity
        activity?.window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        onDispose {
            activity?.window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
    }
    var granted by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) ==
                PackageManager.PERMISSION_GRANTED
        )
    }
    val permission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted = it }

    LaunchedEffect(Unit) {
        if (!granted) permission.launch(Manifest.permission.CAMERA)
    }

    val previewView = remember {
        PreviewView(context).apply { scaleType = PreviewView.ScaleType.FILL_CENTER }
    }
    val imageCapture = remember {
        ImageCapture.Builder()
            .setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY)
            .build()
    }
    var camera by remember { mutableStateOf<Camera?>(null) }
    var lensFacing by remember { mutableIntStateOf(CameraSelector.LENS_FACING_BACK) }
    var torch by remember { mutableStateOf(false) }
    var bindError by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(granted, lensFacing) {
        if (!granted) return@LaunchedEffect
        try {
            val provider = context.cameraProvider()
            provider.unbindAll()
            val preview = Preview.Builder().build().also {
                it.surfaceProvider = previewView.surfaceProvider
            }
            val selector = CameraSelector.Builder().requireLensFacing(lensFacing).build()
            camera = provider.bindToLifecycle(lifecycleOwner, selector, preview, imageCapture)
            camera?.cameraControl?.enableTorch(torch)
            bindError = null
        } catch (error: Exception) {
            bindError = error.message ?: "Kamera jest niedostępna."
        }
    }

    LaunchedEffect(torch) {
        runCatching { camera?.cameraControl?.enableTorch(torch && granted) }
    }

    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            val file = copyToCache(context, uri)
            if (file != null) onPhoto(file) else onError("Nie udało się odczytać zdjęcia.")
        }
    }

    fun capture() {
        if (processing) return
        imageCapture.targetRotation = displayRotation(context)
        val file = File(context.cacheDir, "scan-${System.currentTimeMillis()}.jpg")
        val options = ImageCapture.OutputFileOptions.Builder(file).build()
        imageCapture.takePicture(
            options,
            ContextCompat.getMainExecutor(context),
            object : ImageCapture.OnImageSavedCallback {
                override fun onImageSaved(outputFileResults: ImageCapture.OutputFileResults) {
                    onPhoto(file)
                }

                override fun onError(exception: ImageCaptureException) {
                    onError("Nie udało się zrobić zdjęcia: ${exception.message}")
                }
            }
        )
    }

    Box(modifier = Modifier.fillMaxSize().background(Color.Black)) {
        if (granted && bindError == null) {
            AndroidView(
                factory = { previewView },
                modifier = Modifier
                    .fillMaxSize()
                    .pointerInput(camera) {
                        detectTapGestures { offset ->
                            val target = camera ?: return@detectTapGestures
                            val point = previewView.meteringPointFactory
                                .createPoint(offset.x, offset.y)
                            val action = FocusMeteringAction.Builder(point).build()
                            runCatching { target.cameraControl.startFocusAndMetering(action) }
                        }
                    }
            )
            DocumentFrame(modifier = Modifier.fillMaxSize())
            Text(
                text = "Cały arkusz w ramce · równo i bez cieni",
                color = Color.White,
                style = MaterialTheme.typography.bodyMedium,
                textAlign = TextAlign.Center,
                modifier = Modifier
                    .align(Alignment.TopCenter)
                    .fillMaxWidth()
                    .background(Color.Black.copy(alpha = 0.45f))
                    .padding(vertical = 10.dp, horizontal = 16.dp)
            )
        } else {
            PermissionPanel(
                message = bindError ?: "Aplikacja potrzebuje dostępu do kamery, żeby skanować arkusze.",
                onRetry = { permission.launch(Manifest.permission.CAMERA) },
                onGallery = { gallery.launch("image/*") }
            )
        }

        Row(
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .background(Color.Black.copy(alpha = 0.55f))
                .padding(horizontal = 18.dp, vertical = 16.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            OutlinedButton(
                onClick = { torch = !torch },
                enabled = granted && bindError == null,
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White)
            ) {
                Text(if (torch) "Latarka wł." else "Latarka")
            }

            Button(
                onClick = { capture() },
                enabled = granted && bindError == null && !processing,
                shape = CircleShape,
                modifier = Modifier.size(76.dp)
            ) {
                Text("Zdjęcie", textAlign = TextAlign.Center, fontWeight = FontWeight.SemiBold)
            }

            OutlinedButton(
                onClick = {
                    if (lensFacing == CameraSelector.LENS_FACING_BACK) {
                        lensFacing = CameraSelector.LENS_FACING_FRONT
                    } else {
                        lensFacing = CameraSelector.LENS_FACING_BACK
                    }
                },
                enabled = granted && bindError == null,
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White)
            ) {
                Text(if (lensFacing == CameraSelector.LENS_FACING_BACK) "Przód" else "Tył")
            }
        }

        if (processing) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(Color.Black.copy(alpha = 0.55f)),
                contentAlignment = Alignment.Center
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    CircularProgressIndicator(color = Color.White)
                    Text(
                        text = "Odczytuję arkusz…",
                        color = Color.White,
                        modifier = Modifier.padding(top = 14.dp)
                    )
                }
            }
        }
    }
}

@Composable
private fun DocumentFrame(modifier: Modifier = Modifier) {
    Canvas(modifier = modifier.padding(horizontal = 26.dp, vertical = 90.dp)) {
        val width = size.width * 0.9f
        val height = minOf(size.height * 0.94f, width / 0.707f)
        val left = (size.width - width) / 2f
        val top = (size.height - height) / 2f
        val corner = minOf(width, height) * 0.09f
        val stroke = 3.dp.toPx()
        val color = Color.White.copy(alpha = 0.9f)

        drawRoundRect(
            color = color.copy(alpha = 0.35f),
            topLeft = Offset(left, top),
            size = Size(width, height),
            cornerRadius = androidx.compose.ui.geometry.CornerRadius(18f),
            style = Stroke(width = 1.dp.toPx())
        )

        // Four bright corner brackets make the sheet edges easy to line up.
        fun line(from: Offset, to: Offset) = drawLine(color, from, to, strokeWidth = stroke)
        line(Offset(left, top + corner), Offset(left, top))
        line(Offset(left, top), Offset(left + corner, top))
        line(Offset(left + width - corner, top), Offset(left + width, top))
        line(Offset(left + width, top), Offset(left + width, top + corner))
        line(Offset(left, top + height - corner), Offset(left, top + height))
        line(Offset(left, top + height), Offset(left + corner, top + height))
        line(Offset(left + width - corner, top + height), Offset(left + width, top + height))
        line(Offset(left + width, top + height), Offset(left + width, top + height - corner))
    }
}

@Composable
private fun PermissionPanel(
    message: String,
    onRetry: () -> Unit,
    onGallery: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(28.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(
            text = message,
            color = Color.White,
            textAlign = TextAlign.Center,
            style = MaterialTheme.typography.bodyLarge
        )
        Button(onClick = onRetry, modifier = Modifier.padding(top = 20.dp)) {
            Text("Zezwól na kamerę")
        }
        OutlinedButton(
            onClick = onGallery,
            modifier = Modifier.padding(top = 8.dp),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White)
        ) {
            Text("Wybierz zdjęcie z galerii")
        }
    }
}

private suspend fun Context.cameraProvider(): ProcessCameraProvider =
    suspendCancellableCoroutine { continuation ->
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener(
            {
                try {
                    continuation.resume(future.get())
                } catch (error: Exception) {
                    continuation.resumeWithException(error)
                }
            },
            ContextCompat.getMainExecutor(this)
        )
    }

private fun displayRotation(context: Context): Int = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
    context.display?.rotation ?: Surface.ROTATION_0
} else {
    @Suppress("DEPRECATION")
    (context.getSystemService(Context.WINDOW_SERVICE) as WindowManager).defaultDisplay.rotation
}

private fun copyToCache(context: Context, uri: Uri): File? = try {
    val file = File(context.cacheDir, "gallery-${System.currentTimeMillis()}.jpg")
    context.contentResolver.openInputStream(uri)?.use { input ->
        file.outputStream().use { output -> input.copyTo(output) }
    }
    if (file.exists() && file.length() > 0) file else null
} catch (_: Exception) {
    null
}
