plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "io.github.realink"
    compileSdk = 35
    defaultConfig {
        applicationId = "io.github.realink"
        minSdk = 29
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
    }
    // release key from packaging/build-apk.sh: path and password come from the environment, never from files in git
    val releaseKey = System.getenv("PHONEDESK_KEYSTORE")
    signingConfigs {
        create("release") {
            if (releaseKey != null) {
                storeFile = file(releaseKey)
                storePassword = System.getenv("PHONEDESK_KEY_PASSWORD")
                keyAlias = "phonedesk"
                keyPassword = System.getenv("PHONEDESK_KEY_PASSWORD")
            }
        }
    }
    buildTypes {
        release {
            signingConfig = if (releaseKey != null) signingConfigs.getByName("release") else null
        }
    }
    buildFeatures { compose = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2025.06.00")
    implementation(composeBom)
    implementation("androidx.core:core-ktx:1.16.0")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20250517")
}
