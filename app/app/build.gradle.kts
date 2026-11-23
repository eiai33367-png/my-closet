plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.me.closet"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.me.closet"
        minSdk = 26
        targetSdk = 35
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1.0." + (System.getenv("GITHUB_RUN_NUMBER") ?: "0")
    }

    // 업데이트 APK를 덮어 설치할 수 있도록 항상 같은 키로 서명한다.
    signingConfigs {
        create("mine") {
            storeFile = rootProject.file("closet.p12")
            storePassword = "closet-app"
            keyAlias = "closet"
            keyPassword = "closet-app"
            storeType = "pkcs12"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("mine")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("androidx.webkit:webkit:1.12.1")
}
