plugins {
    id("revix.android.library")
    id("revix.android.hilt")
}

ksp {
    // Esquemas versionados: base para escrever migrações reais do Room.
    arg("room.schemaLocation", "$projectDir/schemas")
}

android {
    testOptions {
        unitTests.isIncludeAndroidResources = true
    }
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:model"))

    api(libs.room.runtime)
    implementation(libs.room.ktx)
    ksp(libs.room.compiler)

    testImplementation(libs.junit)
    testImplementation(libs.coroutines.core)
    testImplementation(libs.androidx.test.core)
    testImplementation(libs.robolectric)
    testImplementation(libs.room.testing)
}
