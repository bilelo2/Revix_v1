package com.revix.app.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

private val RevixLightColors = lightColorScheme(
    primary = RevixColors.Primary,
    onPrimary = RevixColors.White,
    primaryContainer = RevixColors.PrimarySoft,
    onPrimaryContainer = RevixColors.PrimaryDark,
    inversePrimary = RevixColors.Accent,
    secondary = RevixColors.NavyActive,
    onSecondary = RevixColors.White,
    secondaryContainer = RevixColors.PrimarySoft,
    onSecondaryContainer = RevixColors.PrimaryOnSoft,
    tertiary = RevixColors.Success,
    background = RevixColors.Background,
    onBackground = RevixColors.Ink,
    surface = RevixColors.White,
    onSurface = RevixColors.Ink,
    surfaceVariant = RevixColors.SurfaceAlt,
    onSurfaceVariant = RevixColors.Muted,
    surfaceTint = Color.Transparent,
    outline = RevixColors.Line,
    outlineVariant = RevixColors.LineSoft,
    inverseSurface = RevixColors.Navy,
    inverseOnSurface = RevixColors.White,
    error = RevixColors.Danger,
    onError = RevixColors.White,
    errorContainer = RevixColors.DangerBg,
    onErrorContainer = RevixColors.Danger,
)

@Composable
fun RevixTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = RevixLightColors,
        typography = RevixTypography,
        shapes = Shapes(
            extraSmall = RoundedCornerShape(7.dp),
            small = RoundedCornerShape(9.dp),
            medium = RoundedCornerShape(11.dp),
            large = RoundedCornerShape(13.dp),
            extraLarge = RoundedCornerShape(17.dp),
        ),
        content = content,
    )
}
