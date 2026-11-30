plugins {
    id("revix.android.library")
    id("revix.android.hilt")
}

dependencies {
    implementation(libs.coroutines.core)
    testImplementation(libs.junit)
}
