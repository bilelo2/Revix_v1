package com.revix.app.navigation

/** Decisão pura do gate — testável sem Compose nem Android. */
enum class AppRoute(val value: String) {
    LOGIN("login"),
    PASSWORD("change_password"),
    ORDERS("orders"),
}

object NavigationGate {
    fun decide(state: MainUiState): AppRoute = when {
        state.expired || !state.loggedIn -> AppRoute.LOGIN
        state.mustChange -> AppRoute.PASSWORD
        else -> AppRoute.ORDERS
    }
}
