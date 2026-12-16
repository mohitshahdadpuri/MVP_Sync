plugins {
    id("com.android.application")
}

android {
    namespace = "com.example.notes"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.example.notes"
        minSdk = 30
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }

    lint {
        abortOnError = true
        checkReleaseBuilds = false
    }
}
