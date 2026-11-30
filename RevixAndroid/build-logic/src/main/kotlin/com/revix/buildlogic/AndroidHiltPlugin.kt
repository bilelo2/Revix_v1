package com.revix.buildlogic

import org.gradle.api.Plugin
import org.gradle.api.Project

class AndroidHiltPlugin : Plugin<Project> {
    override fun apply(project: Project) {
        with(project) {
            pluginManager.apply("com.google.devtools.ksp")
            pluginManager.apply("com.google.dagger.hilt.android")
            dependencies.apply {
                add("implementation", "com.google.dagger:hilt-android:2.51.1")
                add("ksp", "com.google.dagger:hilt-android-compiler:2.51.1")
                add("compileOnly", "javax.inject:javax.inject:1")
            }
        }
    }
}
