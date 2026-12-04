plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

// The Python package version is the single source of truth.  When the Android
// project is opened on its own the fallback keeps Gradle configuration valid.
val versionFile = rootProject.layout.projectDirectory.file("../pyproject.toml")
val appVersion = if (versionFile.asFile.exists()) {
    Regex("""(?m)^version\s*=\s*"([^"]+)"""")
        .find(versionFile.asFile.readText())
        ?.groupValues
        ?.get(1)
        ?: "0.0.0"
} else {
    "0.0.0"
}

fun versionCodeOf(version: String): Int =
    version.split(".", "-").take(3).fold(0) { code, part ->
        code * 100 + (part.toIntOrNull() ?: 0).coerceIn(0, 99)
    }

android {
    namespace = "dev.simpletestsuite.mobile"
    compileSdk = 35

    defaultConfig {
        applicationId = "dev.simpletestsuite.mobile"
        minSdk = 26
        targetSdk = 35
        versionCode = versionCodeOf(appVersion)
        versionName = appVersion

        // OpenCV ships four ABIs; phones are arm64 and emulators x86_64.
        ndk {
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
    }

    // A committed test key keeps local and CI debug APKs update-compatible.
    // It is public and must not be used for production releases.
    signingConfigs {
        getByName("debug") {
            storeFile = rootProject.file("keystore/debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.ui)
    implementation(libs.androidx.ui.graphics)
    implementation(libs.androidx.ui.tooling.preview)
    implementation(libs.androidx.material3)
    implementation(libs.androidx.camera.core)
    implementation(libs.androidx.camera.camera2)
    implementation(libs.androidx.camera.lifecycle)
    implementation(libs.androidx.camera.view)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.opencv)
    implementation(libs.play.services.auth)

    testImplementation(libs.junit)
    testImplementation(libs.json)
    // Desktop OpenCV natives let the JVM tests exercise the OMR port.
    testImplementation(libs.openpnp.opencv)
}

configurations.configureEach {
    if (name.startsWith("test")) {
        exclude(group = "org.opencv", module = "opencv")
    }
}
