plugins {
    `kotlin-dsl`
}

group = "com.revix.buildlogic"
version = "1.0.0"

repositories {
    google()
    mavenCentral()
    gradlePluginPortal()
}

dependencies {
    // Versoes fixas: build-logic e a unica fonte de config dos plugins de convencao.
    implementation("com.android.tools.build:gradle:8.5.2")
    implementation("org.jetbrains.kotlin:kotlin-gradle-plugin:1.9.24")
    implementation("com.google.devtools.ksp:com.google.devtools.ksp.gradle.plugin:1.9.24-1.0.20")
    implementation("com.google.dagger:hilt-android-gradle-plugin:2.51.1")
}

gradlePlugin {
    plugins {
        register("revix.android.application") {
            id = "revix.android.application"
            implementationClass = "com.revix.buildlogic.AndroidApplicationPlugin"
        }
        register("revix.android.library") {
            id = "revix.android.library"
            implementationClass = "com.revix.buildlogic.AndroidLibraryPlugin"
        }
        register("revix.android.compose") {
            id = "revix.android.compose"
            implementationClass = "com.revix.buildlogic.AndroidComposePlugin"
        }
        register("revix.android.hilt") {
            id = "revix.android.hilt"
            implementationClass = "com.revix.buildlogic.AndroidHiltPlugin"
        }
    }
}
