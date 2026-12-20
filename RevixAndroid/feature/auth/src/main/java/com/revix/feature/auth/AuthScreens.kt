package com.revix.feature.auth

import androidx.compose.foundation.background
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.widthIn
import androidx.compose.runtime.remember
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.material3.Surface
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.hilt.navigation.compose.hiltViewModel

@Composable
fun LoginScreen(
    onSignedIn: () -> Unit,
    onMustChange: () -> Unit,
    viewModel: AuthViewModel = hiltViewModel(),
) {
    val state by viewModel.ui.collectAsStateWithLifecycle()

    androidx.compose.runtime.LaunchedEffect(state.signedInUser, state.mustChange) {
        if (state.mustChange) onMustChange() else if (state.signedInUser != null) onSignedIn()
    }

    AuthShell(title = "Bem-vindo.", subtitle = "Acesse seu ambiente de trabalho.") {
        OutlinedTextField(
            value = state.tenant,
            onValueChange = viewModel::onTenant,
            label = { Text("Código da oficina") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = state.username,
            onValueChange = viewModel::onUsername,
            label = { Text("Usuário") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = state.password,
            onValueChange = viewModel::onPassword,
            label = { Text("Senha") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            modifier = Modifier.fillMaxWidth(),
        )
        state.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = viewModel::submitLogin,
            enabled = !state.loading,
            modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp),
        ) { Text("Entrar no sistema") }
        if (state.loading) CircularProgressIndicator(Modifier.align(Alignment.CenterHorizontally))
    }
}

@Composable
fun ChangePasswordScreen(
    onDone: () -> Unit,
    viewModel: AuthViewModel = hiltViewModel(),
) {
    val state by viewModel.ui.collectAsStateWithLifecycle()

    androidx.compose.runtime.LaunchedEffect(state.mustChange, state.signedInUser) {
        if (!state.mustChange && state.signedInUser != null) onDone()
    }

    AuthShell(title = "Trocar senha provisória", subtitle = "Proteja o acesso à sua oficina.") {
        Text("Por segurança, defina uma nova senha antes de continuar.", color = MaterialTheme.colorScheme.onBackground)
        OutlinedTextField(
            value = state.oldPassword,
            onValueChange = viewModel::onOldPassword,
            label = { Text("Senha atual") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = state.newPassword,
            onValueChange = viewModel::onNewPassword,
            label = { Text("Nova senha (mín. 8 caracteres)") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth(),
        )
        state.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = viewModel::submitPasswordChange,
            enabled = !state.loading,
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Salvar nova senha") }
        if (state.loading) CircularProgressIndicator(Modifier.align(Alignment.CenterHorizontally))
    }
}

@Composable
private fun AuthShell(title: String, subtitle: String, content: @Composable ColumnScope.() -> Unit) {
    val navy = Color(0xFF111D32)
    val context = LocalContext.current
    val logoId = remember { context.resources.getIdentifier("logo_revix", "drawable", context.packageName) }
    Column(
        modifier = Modifier.fillMaxSize().background(navy)
            .imePadding().verticalScroll(rememberScrollState()).padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Spacer(Modifier.height(24.dp))
        if (logoId != 0) {
            Image(painterResource(logoId), "Revix - ERP para oficinas",
                Modifier.fillMaxWidth(0.7f).widthIn(max = 280.dp), contentScale = ContentScale.Fit)
        } else {
            Text("Revix", color = Color.White, style = MaterialTheme.typography.headlineLarge)
        }
        Spacer(Modifier.height(8.dp))
        Surface(
            color = MaterialTheme.colorScheme.surface,
            shape = MaterialTheme.shapes.large,
            shadowElevation = 6.dp,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(Modifier.padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(title, color = MaterialTheme.colorScheme.onSurface, style = MaterialTheme.typography.headlineMedium)
                Text(subtitle, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
                content()
            }
        }
    }
}
