pluginManagement {
    includeBuild("build-logic")
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "RevixAndroid"

include(":app")

include(":core:common")
include(":core:model")
include(":core:network")
include(":core:security")
include(":core:database")

include(":feature:auth")
include(":feature:orders")
include(":feature:work")
include(":feature:sync")
include(":feature:office")
