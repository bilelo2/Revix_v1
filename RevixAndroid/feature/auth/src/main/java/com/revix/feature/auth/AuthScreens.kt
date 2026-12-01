package com.revix.feature.auth

import androidx.compose.foundation.Image
import androidx.compose.ui.res.painterResource
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.background
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.heightIn
import androidx.compose.material3.darkColorScheme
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
    val colors = darkColorScheme(
        primary = Color(0xFFFF4545),
        onPrimary = Color(0xFF171E29),
        background = Color(0xFF171E29),
        surface = Color(0xFF293342),
        onSurface = Color(0xFFF1F3F6),
        onBackground = Color(0xFFF1F3F6),
        onSurfaceVariant = Color(0xFFB7C2D0),
        outline = Color(0xFF758398),
        error = Color(0xFFFFB4AB),
    )
    MaterialTheme(colorScheme = colors) {
        Surface(color = colors.background, contentColor = colors.onBackground) {
        Column(
            modifier = Modifier.fillMaxSize().background(colors.background)
                .imePadding().verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Spacer(Modifier.height(32.dp))
            Image(painterResource(com.revix.core.common.R.drawable.revix_wordmark), contentDescription = "Revix", modifier = Modifier.widthIn(max = 280.dp).fillMaxWidth().height(48.dp))
            Text("ERP PARA OFICINAS", color = colors.onBackground, style = MaterialTheme.typography.labelMedium)
            Spacer(Modifier.height(16.dp))
            Text(title, color = colors.onBackground, style = MaterialTheme.typography.headlineMedium)
            Text(subtitle, color = colors.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
            Column(
                modifier = Modifier.fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(12.dp),
                content = content,
            )
        }
        }
    }
}
