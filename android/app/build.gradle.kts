import java.net.URI

plugins {
    id("com.android.application")
}

/** gradle.properties 의 app.* */
fun 설정(이름: String): String = providers.gradleProperty("app.$이름").get()

/** app.site · app.server — 비워 둔 채로 만들면 아무 데도 못 여는 앱이 나온다 */
fun 주소(이름: String): String = 설정(이름).trimEnd('/').also {
    require(Regex("https://[^/\\s]+").matches(it)) { "android/gradle.properties 의 app.$이름 에 https:// 로 시작하는 주소를 적어 주세요" }
}

android {
    namespace = "kr.stockplatform.app"
    compileSdk = 37

    defaultConfig {
        applicationId = 설정("id")
        minSdk = 29                 // 안드로이드 10 — 크롬(WebView)이 새 판을 주는 가장 낮은 판
        targetSdk = 36              // 구글플레이가 새 앱에 요구하는 판(2026-08-31 부터 36)
        versionCode = 설정("versionCode").toInt()
        versionName = 설정("versionName")

        resValue("string", "app_name", 설정("name"))
        buildConfigField("String", "SITE", "\"${주소("site")}\"")
        buildConfigField("String", "SERVER", "\"${주소("server")}\"")
        buildConfigField("String", "UA_SUFFIX", "\"${설정("uaSuffix")}\"")
        manifestPlaceholders["siteHost"] = URI(주소("site")).host
    }

    buildFeatures {
        buildConfig = true
        resValues = true
    }

    // 서명 열쇠는 저장소에 두지 않는다. 환경변수 네 개가 있으면 그것으로 서명하고, 없으면 서명하지 않은 채 만든다
    val 열쇠자리 = providers.environmentVariable("ANDROID_KEYSTORE").orNull
    if (열쇠자리 != null) {
        signingConfigs.create("store") {
            storeFile = file(열쇠자리)
            storePassword = providers.environmentVariable("ANDROID_KEYSTORE_PASSWORD").get()
            keyAlias = providers.environmentVariable("ANDROID_KEY_ALIAS").get()
            keyPassword = providers.environmentVariable("ANDROID_KEY_PASSWORD").get()
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
            signingConfig = signingConfigs.findByName("store")
        }
    }

    lint {
        // 낮은 판에서는 무시될 뿐인 속성(위젯 견본·모서리), 구글플레이가 요구하는 것보다 높은 targetSdk 권유, 줄여 쓰기 권유
        disable += setOf("UnusedAttribute", "OldTargetApi", "UseKtx")
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation("androidx.activity:activity:1.13.1")
    implementation("androidx.core:core:1.20.0")
    implementation("androidx.core:core-remoteviews:1.1.0")
    implementation("androidx.webkit:webkit:1.18.0")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20261213")
}
