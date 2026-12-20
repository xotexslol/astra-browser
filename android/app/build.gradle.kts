import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val sharedUiDir = rootProject.file("../shared/ui")

android {
    namespace = "ru.astra.browser"
    compileSdk = 35

    defaultConfig {
        applicationId = "ru.astra.browser"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
    }

    buildTypes {
        debug {
            isMinifyEnabled = false
        }
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            // APK подписывается debug-ключом, чтобы его можно было сразу установить на устройство.
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    lint {
        // release-сборка не должна зависеть от загрузки lint-gradle (важно для офлайн/CI-сборок)
        checkReleaseBuilds = false
        abortOnError = false
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlin {
        compilerOptions {
            jvmTarget.set(JvmTarget.JVM_17)
        }
    }
}

dependencies {
    // ProxyController (HTTP-прокси для WebView) и WebViewCompat
    implementation("androidx.webkit:webkit:1.14.0")
}

// Общий UI (стартовая, история, закладки, панель настроек) копируется из shared/ui в assets
val syncSharedUi = tasks.register<Copy>("syncSharedUi") {
    from(sharedUiDir)
    into(layout.projectDirectory.dir("src/main/assets/ui"))
}

tasks.named("preBuild") {
    dependsOn(syncSharedUi)
}
