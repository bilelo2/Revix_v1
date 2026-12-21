plugins {
    id("revix.android.application")
    id("revix.android.compose")
    id("revix.android.hilt")
}

val apiProducao = (project.findProperty("REVIX_API_BASE_URL") as? String)
    ?: "https://api.revix.example.invalid"
val apiHomolog = (project.findProperty("REVIX_API_BASE_URL_HOMOLOG") as? String)
    ?: "https://homolog.revix.example.invalid"

// Impede publicar APK/AAB de produção apontando para URL de exemplo.
gradle.taskGraph.whenReady {
    val producaoRelease = allTasks.any {
        it.project == project && it.name.contains("ProducaoRelease", ignoreCase = true) &&
            (it.name.startsWith("assemble") || it.name.startsWith("bundle"))
    }
    if (producaoRelease && apiProducao.contains(".invalid")) {
        throw GradleException("REVIX_API_BASE_URL aponta para URL de exemplo (.invalid). Configure a URL real do backend.")
    }
}

android {
    namespace = "com.revix.app"

    defaultConfig {
        applicationId = "com.revix.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    // Caminho resolvido a partir da RAIZ do projeto (signing/ fica em RevixAndroid/signing).
    // Senhas NÃO ficam no gradle.properties versionado: apenas -P ou ~/.gradle/gradle.properties.
    signingConfigs {
        create("release") {
            storeFile = rootProject.file(
                (project.findProperty("REVIX_KEYSTORE_FILE") as? String)
                    ?: "signing/revix-release.jks",
            )
            storePassword = (project.findProperty("REVIX_KEYSTORE_PASSWORD") as? String).orEmpty()
            keyAlias = (project.findProperty("REVIX_KEY_ALIAS") as? String) ?: "revix"
            keyPassword = (project.findProperty("REVIX_KEY_PASSWORD") as? String).orEmpty()
        }
    }

    buildTypes {
        getByName("debug") {
            isMinifyEnabled = false
        }
        getByName("release") {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
            signingConfig = signingConfigs.getByName("release")
        }
    }

    flavorDimensions += "environment"
    productFlavors {
        create("homolog") {
            dimension = "environment"
            buildConfigField("String", "API_BASE_URL", "\"$apiHomolog\"")
        }
        create("producao") {
            dimension = "environment"
            buildConfigField("String", "API_BASE_URL", "\"$apiProducao\"")
        }
    }
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:model"))
    implementation(project(":core:network"))
    implementation(project(":core:security"))
    implementation(project(":core:database"))
    implementation(project(":feature:auth"))
    implementation(project(":feature:orders"))
    implementation(project(":feature:work"))
    implementation(project(":feature:sync"))
    implementation(project(":feature:office"))

    implementation(libs.androidx.core.ktx)
    implementation(libs.activity.compose)
    implementation(libs.navigation.compose)
    implementation(libs.hilt.navigation.compose)
    implementation(libs.hilt.work)
    implementation(libs.compose.foundation)
    implementation(libs.compose.ui.tooling.preview)
    implementation(libs.lifecycle.runtime.ktx)
    implementation(libs.lifecycle.runtime.compose)
    implementation(libs.lifecycle.viewmodel.compose)
    implementation(libs.work.runtime.ktx)

    testImplementation(libs.junit)
}
