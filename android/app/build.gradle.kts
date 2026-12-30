import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

// The app is the same Python and the same page as on Windows, copied from the folder above.
val shared = rootDir.parentFile
val pyDir = layout.buildDirectory.dir("shared/python")
val webDir = layout.buildDirectory.dir("shared/assets")
val copyPython = tasks.register<Sync>("copyPython") {
    from(shared) { include("server.py", "link.py", "ssc.py", "measure.py", "rew.py", "rewparse.py", "simulator.py", "themes.py") }
    into(pyDir)
}
val copyWeb = tasks.register<Sync>("copyWeb") {
    from(shared) { include("index.html", "fonts/*.ttf") }
    into(webDir.map { it.dir("web") })
}

// Never committed: storeFile, storePassword, keyAlias, keyPassword
val keys = Properties().apply { rootProject.file("keystore.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) } }

android {
    namespace = "com.tryptz.khcontrol"
    compileSdk = 36
    defaultConfig {
        applicationId = "com.tryptz.khcontrol"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"
        ndk { abiFilters += if (project.hasProperty("emulator")) "x86_64" else "arm64-v8a" }
    }
    signingConfigs {
        if (keys.containsKey("storeFile")) create("release") {
            storeFile = file(keys.getProperty("storeFile")); storePassword = keys.getProperty("storePassword")
            keyAlias = keys.getProperty("keyAlias"); keyPassword = keys.getProperty("keyPassword")
        }
    }
    buildTypes { release { signingConfig = signingConfigs.findByName("release") } }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    sourceSets["main"].assets.srcDir(webDir)
}

chaquopy {
    defaultConfig {
        version = "3.13"
        pip { install("numpy==2.6.0") }
    }
    sourceSets.getByName("main") { srcDir(pyDir) }
}

tasks.configureEach {
    if (name.startsWith("merge") && name.endsWith("PythonSources")) dependsOn(copyPython)
    if (name.startsWith("merge") && name.endsWith("Assets") || name.contains("lint", ignoreCase = true)) dependsOn(copyWeb)
    if (name.contains("lint", ignoreCase = true)) dependsOn(copyPython)
}
