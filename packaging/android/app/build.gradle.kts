plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

val toeicVersionCode: Int = (findProperty("toeicVersionCode")?.toString()?.toIntOrNull()) ?: 1
val toeicVersionName: String = findProperty("toeicVersionName")?.toString()?.takeIf { it.isNotBlank() } ?: "1.0.0"
val toeicAbis: List<String> = (findProperty("toeicAbis")?.toString() ?: "arm64-v8a")
    .split(",")
    .map { it.trim() }
    .filter { it.isNotEmpty() }
val toeicBuildPython: String? = (
    findProperty("toeicBuildPython")?.toString()
        ?: System.getenv("TOEIC_BUILD_PYTHON")
    )?.trim()?.takeIf { it.isNotEmpty() }

android {
    namespace = "com.toeicstudy.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.toeicstudy.app"
        minSdk = 24
        targetSdk = 35
        versionCode = toeicVersionCode
        versionName = toeicVersionName

        ndk {
            abiFilters += toeicAbis
        }
    }

    androidResources {
        // Keep toeic_bundle.zip uncompressed inside APK to avoid double-compression & speed up extraction
        noCompress += listOf("zip")
    }

    val keystorePath = System.getenv("ANDROID_KEYSTORE_PATH")?.takeIf { it.isNotBlank() }
    signingConfigs {
        if (keystorePath != null && file(keystorePath).isFile) {
            create("release") {
                storeFile = file(keystorePath)
                storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD") ?: ""
                keyAlias = System.getenv("ANDROID_KEY_ALIAS") ?: ""
                keyPassword = System.getenv("ANDROID_KEY_PASSWORD") ?: ""
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("release") ?: signingConfigs.getByName("debug")
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
        debug {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

chaquopy {
    defaultConfig {
        version = "3.12"
        if (toeicBuildPython != null) {
            buildPython(toeicBuildPython)
        }
        pip {
            // Bundled Mozilla CA root certificates for reliable HTTPS cloud sync on Android
            install("certifi")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.activity:activity-ktx:1.9.3")
    implementation("androidx.webkit:webkit:1.12.1")
}
