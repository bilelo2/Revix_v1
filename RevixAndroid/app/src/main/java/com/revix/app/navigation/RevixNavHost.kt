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
import com.revix.core.network.ROLE_MECANICO
import com.revix.feature.office.ChecklistScreen
import com.revix.feature.office.AvisosScreen
import com.revix.feature.office.EstoqueScreen
import com.revix.feature.office.SinoAvisos
import com.revix.feature.office.SuporteScreen
import com.revix.feature.office.FaixaAssinatura
import com.revix.feature.office.FinanceScreen
import com.revix.feature.office.OsFormScreen
import com.revix.feature.office.OsScreen
import com.revix.feature.orders.OrdersScreen
import com.revix.feature.work.WorkScreen

@Composable
fun RevixNavHost() {
    val navController: NavHostController = rememberNavController()
    val mainViewModel: MainViewModel = hiltViewModel()
    val gate by mainViewModel.ui.collectAsStateWithLifecycle()

    val targetRoute = NavigationGate.decide(gate).value
    LaunchedEffect(targetRoute) {
        val atual = navController.currentDestination?.route
        // Só redireciona de/para login e troca de senha: recriar a Activity (câmera,
        // rotação) não pode tirar o usuário da tela em que estava.
        val dentro = targetRoute == ROUTE_ORDERS && atual != null && atual != ROUTE_LOGIN && atual != ROUTE_PASSWORD
        if (atual != targetRoute && !dentro) {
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
                onOpenOrder = { numero ->
                    navController.navigate(if (gate.role == ROLE_MECANICO) "work/$numero" else "os/$numero")
                },
                onLogout = mainViewModel::logout,
                gestao = gate.role != ROLE_MECANICO,
                codigoOficina = gate.codigoOficina,
                onNovaOs = if ("os.write" in gate.permissions) ({ navController.navigate("os_form") }) else null,
                onFinanceiro = if ("finance.read" in gate.permissions) ({ navController.navigate("finance") }) else null,
                sino = { SinoAvisos(onClick = { navController.navigate("avisos") }) },
                onSuporte = if (gate.role == "administrador" || gate.role == "gerente") ({ navController.navigate("suporte") }) else null,
                faixa = { FaixaAssinatura() },
                onEstoque = if ("estoque.read" in gate.permissions) ({ navController.navigate("estoque") }) else null,
            )
        }
        composable("work/{numero}") { entry ->
            WorkScreen(
                onBack = navController::popBackStack,
                onChecklist = { navController.navigate("checklist/${entry.arguments?.getString("numero")}") },
            )
        }
        composable("os/{numero}") {
            OsScreen(
                onBack = navController::popBackStack,
                onEditar = { navController.navigate("os_form?numero=$it") },
                onChecklist = { navController.navigate("checklist/$it") },
            )
        }
        composable("os_form?numero={numero}") {
            OsFormScreen(
                onBack = navController::popBackStack,
                onSalvo = { numero ->
                    navController.popBackStack()
                    if (navController.currentDestination?.route == ROUTE_ORDERS) navController.navigate("os/$numero")
                },
            )
        }
        composable("checklist/{numero}") {
            ChecklistScreen(onBack = navController::popBackStack)
        }
        composable("avisos") {
            AvisosScreen(
                onBack = navController::popBackStack,
                onAbrir = { a ->
                    when {
                        a.osNumero.isNotBlank() ->
                            navController.navigate(if (gate.role == ROLE_MECANICO) "work/${a.osNumero}" else "os/${a.osNumero}")
                        "finance.read" in gate.permissions -> navController.navigate("finance")
                    }
                },
            )
        }
        composable("suporte") {
            SuporteScreen(onBack = navController::popBackStack)
        }
        composable("estoque") {
            EstoqueScreen(onBack = navController::popBackStack)
        }
        composable("finance") {
            FinanceScreen(onBack = navController::popBackStack)
        }
    }
}

private const val ROUTE_LOGIN = "login"
private const val ROUTE_PASSWORD = "change_password"
private const val ROUTE_ORDERS = "orders"
