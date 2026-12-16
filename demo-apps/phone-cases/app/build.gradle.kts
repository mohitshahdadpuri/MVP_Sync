plugins {
    id("com.android.application")
}

android {
    namespace = "com.example.phonecases"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.example.phonecases"
        minSdk = 30
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }

    lint {
        abortOnError = true
        checkReleaseBuilds = false
        textReport = true
        textOutput = file("stdout")
        // Each screen is a deliberate example of something API 37 breaks,
        // such as reflection on hidden fields, so these lint checks would
        // only report the test cases themselves.
        disable += setOf(
            "BlockedPrivateApi",
            "SoonBlockedPrivateApi",
            "DiscouragedPrivateApi",
            "DiscouragedApi",
            "SourceLockedOrientationActivity",
            "ExportedActivity",
            "GestureBackNavigation",
        )
    }
}
