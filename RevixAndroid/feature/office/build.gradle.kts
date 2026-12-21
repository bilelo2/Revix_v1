plugins {
    id("revix.android.library")
    id("revix.android.compose")
    id("revix.android.hilt")
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:model"))
    implementation(project(":core:network"))
    implementation(project(":core:security"))
    implementation(project(":core:database"))
    implementation(project(":feature:work"))

    implementation(libs.hilt.navigation.compose)
    implementation(libs.compose.foundation)
    implementation(libs.lifecycle.viewmodel.compose)
    implementation(libs.lifecycle.viewmodel.savedstate)
    implementation(libs.lifecycle.runtime.compose)
    implementation(libs.activity.compose)
    implementation(libs.retrofit)
    implementation(libs.okhttp)
    implementation(libs.gson)

    testImplementation(libs.junit)
}
