import java.net.URI

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
    id("org.jetbrains.kotlin.kapt")
}
// A local candidate must never overwrite the published APK in outputs/apk/direct.
if (providers.gradleProperty("candidateBuild").orNull == "true") {
    layout.buildDirectory.set(layout.projectDirectory.dir("build/candidate"))
}
android {
    namespace = "pk.phoneproof.app"
    compileSdk = 36
    defaultConfig {
        applicationId = "pk.phoneproof.app"
        buildConfigField("boolean", "PLAY_DISTRIBUTION", "false")
        minSdk = 29
        targetSdk = 36
        versionCode = 3
        versionName = providers.gradleProperty("phoneproofVersionName").get()
        manifestPlaceholders["appLabel"] = "PhoneProof"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        val configuredApi = providers.gradleProperty("apiBaseUrl").getOrElse("")
        require(!configuredApi.contains('"') && !configuredApi.contains('\\') && configuredApi.none { it.isISOControl() }) { "Invalid apiBaseUrl" }
        buildConfigField("String", "API_BASE_URL", "\"$configuredApi\"")
        buildConfigField("boolean", "DIRECT_CREEM_CHECKOUT", "false")
    }
    testBuildType = providers.gradleProperty("deviceTestBuildType").getOrElse("debug")
    buildTypes {
        debug { applicationIdSuffix = ".debug"; manifestPlaceholders["cleartextAllowed"] = "true" }
        create("acceptance") {
            initWith(getByName("debug"))
            applicationIdSuffix = ".acceptance"
            matchingFallbacks += listOf("debug")
            manifestPlaceholders["appLabel"] = "PhoneProof Test"
        }
        create("verification") {
            initWith(getByName("debug"))
            applicationIdSuffix = if (providers.gradleProperty("isolatedQA").orNull == "true") ".fixture.verification" else ".verification"
            matchingFallbacks += listOf("debug")
            manifestPlaceholders["appLabel"] = "PhoneProof QA"
        }
        create("platformQa") {
            initWith(getByName("debug"))
            applicationIdSuffix = if (providers.gradleProperty("isolatedQA").orNull == "true") ".fixture.platformqa" else ".platformqa"
            matchingFallbacks += listOf("debug")
            manifestPlaceholders["appLabel"] = "PhoneProof Platform QA"
        }
        release {
            isMinifyEnabled = true
            buildConfigField("boolean", "PLAY_DISTRIBUTION", "true")
            manifestPlaceholders["cleartextAllowed"] = "false"
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            val store = providers.environmentVariable("PHONEPROOF_KEYSTORE").orNull
            if (store != null) {
                signingConfig = signingConfigs.create("production") {
                    storeFile = file(store)
                    storePassword = System.getenv("PHONEPROOF_STORE_PASSWORD")
                    keyAlias = System.getenv("PHONEPROOF_KEY_ALIAS")
                    keyPassword = System.getenv("PHONEPROOF_KEY_PASSWORD")
                }
            }
        }
        create("direct") {
            initWith(getByName("release"))
            applicationIdSuffix = ".direct"
            buildConfigField("boolean", "PLAY_DISTRIBUTION", "false")
            matchingFallbacks += listOf("release")
            manifestPlaceholders["appLabel"] = "PhoneProof Direct"
            buildConfigField("boolean", "DIRECT_CREEM_CHECKOUT", "true")
        }
    }
    buildFeatures { compose = true; buildConfig = true }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    packaging { resources.excludes += "/META-INF/{AL2.0,LGPL2.1}" }
    testOptions { unitTests.isReturnDefaultValues = true }
    sourceSets["androidTest"].assets.srcDir("$projectDir/schemas")
}
tasks.register("verifyReleaseConfiguration") {
    doLast {
        val configured = providers.gradleProperty("apiBaseUrl").orNull
        val uri = configured?.let { runCatching { URI(it) }.getOrNull() }
        check(uri?.scheme == "https" && !uri.host.isNullOrBlank() && uri.path == "/api/v1/" && uri.userInfo == null && uri.query == null && uri.fragment == null) {
            "Release requires an approved HTTPS API endpoint: -PapiBaseUrl=https://YOUR_HOST/api/v1/"
        }
    }
}
tasks.matching { it.name in setOf("preReleaseBuild", "preDirectBuild") }.configureEach { dependsOn("verifyReleaseConfiguration") }
kapt { arguments { arg("room.schemaLocation", "$projectDir/schemas") } }
dependencies {
    implementation(project(":diagnostics"))
    implementation(platform("androidx.compose:compose-bom:2025.04.01"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.fragment:fragment-ktx:1.8.6")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.9.0")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.9.0")
    implementation("androidx.room:room-runtime:2.7.1")
    implementation("androidx.room:room-ktx:2.7.1")
    kapt("androidx.room:room-compiler:2.7.1")
    implementation("androidx.work:work-runtime-ktx:2.10.1")
    implementation("androidx.biometric:biometric:1.1.0")
    implementation("androidx.credentials:credentials:1.5.0")
    implementation("androidx.credentials:credentials-play-services-auth:1.5.0")
    implementation("com.google.android.libraries.identity.googleid:googleid:1.1.1")
    implementation("androidx.camera:camera-camera2:1.4.2")
    implementation("androidx.camera:camera-lifecycle:1.4.2")
    implementation("androidx.camera:camera-view:1.4.2")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.8.1")
    implementation("com.google.zxing:core:3.5.3")
    implementation("com.google.mlkit:text-recognition:16.0.1")
    implementation("com.google.mlkit:barcode-scanning:17.3.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test:rules:1.6.1")
    androidTestImplementation("androidx.room:room-testing:2.7.1")
    androidTestImplementation(platform("androidx.compose:compose-bom:2025.04.01"))
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    // Optional Android Studio previews. Keep offline builds usable on inspection laptops.
    if (providers.gradleProperty("composePreview").orNull != "false") {
        debugImplementation("androidx.compose.ui:ui-tooling")
    }
}
