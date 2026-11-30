package com.revix.buildlogic

import com.android.build.api.dsl.ApplicationExtension
import com.android.build.api.dsl.LibraryExtension
import org.gradle.api.Plugin
import org.gradle.api.Project
import org.gradle.kotlin.dsl.configure

/** Habilita Compose em modulos library e no :app. */
class AndroidComposePlugin : Plugin<Project> {
    override fun apply(project: Project) {
        with(project) {
            pluginManager.apply("org.jetbrains.kotlin.android")
            if (plugins.findPlugin("com.android.library") != null) {
                extensions.configure<LibraryExtension> {
                    buildFeatures.compose = true
                    composeOptions.kotlinCompilerExtensionVersion = "1.5.14"
                }
            } else if (plugins.findPlugin("com.android.application") != null) {
                extensions.configure<ApplicationExtension> {
                    buildFeatures.compose = true
                    composeOptions.kotlinCompilerExtensionVersion = "1.5.14"
                }
            }
            dependencies.apply {
                add("implementation", platform("androidx.compose:compose-bom:2024.06.00"))
                add("implementation", "androidx.compose.ui:ui")
                add("implementation", "androidx.compose.material3:material3")
                add("implementation", "androidx.compose.material:material-icons-core")
            }
        }
    }
}
