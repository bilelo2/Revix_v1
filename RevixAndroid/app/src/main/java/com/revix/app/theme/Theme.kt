package com.revix.app.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable

private val LightColors = lightColorScheme(
    primary = RevixColors.Primary,
    onPrimary = RevixColors.OnPrimary,
    surface = RevixColors.Surface,
    onSurface = RevixColors.OnSurface,
)

private val DarkColors = darkColorScheme(
    primary = RevixColors.PrimaryDark,
    onPrimary = RevixColors.OnPrimary,
)

@Composable
fun RevixTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        typography = RevixTypography,
        content = content,
    )
}
