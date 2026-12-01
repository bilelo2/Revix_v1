package com.revix.app.navigation

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.revix.feature.auth.ChangePasswordScreen
import com.revix.feature.auth.LoginScreen
import com.revix.feature.orders.OrdersScreen
import com.revix.feature.work.WorkScreen

@Composable
fun RevixNavHost() {
    val navController: NavHostController = rememberNavController()
    val mainViewModel: MainViewModel = hiltViewModel()
    val gate by mainViewModel.ui.collectAsStateWithLifecycle()

    val targetRoute = NavigationGate.decide(gate).value
    LaunchedEffect(targetRoute) {
        if (navController.currentDestination?.route != targetRoute) {
            navController.navigate(targetRoute) {
                popUpTo(0) { inclusive = true }
                launchSingleTop = true
            }
        }
    }

    NavHost(
        navController = navController,
        startDestination = targetRoute,
    ) {
        composable(ROUTE_LOGIN) {
            LoginScreen(
                onSignedIn = {
                    navController.navigate(ROUTE_ORDERS) {
                        popUpTo(ROUTE_LOGIN) { inclusive = true }
                    }
                },
                onMustChange = {
                    navController.navigate(ROUTE_PASSWORD) {
                        popUpTo(ROUTE_LOGIN) { inclusive = true }
                    }
                },
            )
        }
        composable(ROUTE_PASSWORD) {
            ChangePasswordScreen(
                onDone = {
                    navController.navigate(ROUTE_ORDERS) {
                        popUpTo(ROUTE_PASSWORD) { inclusive = true }
                    }
                },
            )
        }
        composable(ROUTE_ORDERS) {
            OrdersScreen(
                onOpenOrder = { numero -> navController.navigate("work/$numero") },
                onLogout = mainViewModel::logout,
                workshopName = gate.workshopName,
                userName = gate.userName,
                role = gate.role,
            )
        }
        composable("work/{numero}") {
            WorkScreen(onBack = navController::popBackStack)
        }
    }
}

private const val ROUTE_LOGIN = "login"
private const val ROUTE_PASSWORD = "change_password"
private const val ROUTE_ORDERS = "orders"
