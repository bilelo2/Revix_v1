plugins {
    id("revix.android.library")
    id("revix.android.hilt")
}

dependencies {
    implementation(project(":core:model"))
    implementation(libs.security.crypto)
    implementation(libs.gson)
    implementation(libs.coroutines.core)

    testImplementation(libs.junit)
}
