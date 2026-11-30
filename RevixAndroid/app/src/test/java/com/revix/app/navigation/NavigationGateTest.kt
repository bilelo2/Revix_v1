package com.revix.app.navigation

import org.junit.Assert.assertEquals
import org.junit.Test

/** Gate de navegação puro: sem Compose, sem Android, sem sessão real. */
class NavigationGateTest {
    @Test
    fun logged_out_goes_to_login() {
        assertEquals(AppRoute.LOGIN, NavigationGate.decide(MainUiState()))
    }

    @Test
    fun expired_session_goes_to_login_even_if_logged_in_flag_is_stale() {
        val state = MainUiState(loggedIn = true, expired = true)
        assertEquals(AppRoute.LOGIN, NavigationGate.decide(state))
    }

    @Test
    fun must_change_goes_to_password_screen() {
        val state = MainUiState(loggedIn = true, mustChange = true)
        assertEquals(AppRoute.PASSWORD, NavigationGate.decide(state))
    }

    @Test
    fun expired_wins_over_must_change() {
        val state = MainUiState(loggedIn = true, mustChange = true, expired = true)
        assertEquals(AppRoute.LOGIN, NavigationGate.decide(state))
    }

    @Test
    fun normal_session_goes_to_orders() {
        assertEquals(AppRoute.ORDERS, NavigationGate.decide(MainUiState(loggedIn = true)))
    }
}
