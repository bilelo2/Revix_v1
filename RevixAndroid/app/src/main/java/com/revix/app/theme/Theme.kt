package com.revix.app.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

private val IndustrialColors = lightColorScheme(
    primary = RevixColors.ActionRed,
    onPrimary = RevixColors.White,
    primaryContainer = Color(0xFFFFE2E3),
    onPrimaryContainer = Color(0xFF82141C),
    secondary = RevixColors.Steel,
    onSecondary = RevixColors.White,
    secondaryContainer = Color(0xFFE3E8EF),
    onSecondaryContainer = RevixColors.Graphite,
    tertiary = RevixColors.Success,
    background = RevixColors.Ice,
    onBackground = RevixColors.Graphite,
    surface = RevixColors.White,
    onSurface = RevixColors.Graphite,
    surfaceVariant = Color(0xFFE3E8EF),
    onSurfaceVariant = RevixColors.Muted,
    outline = RevixColors.Line,
    inverseSurface = RevixColors.Graphite,
    inverseOnSurface = RevixColors.White,
    error = Color(0xFFB3261E),
)

@Composable
fun RevixTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = IndustrialColors,
        typography = RevixTypography,
        shapes = Shapes(
            small = RoundedCornerShape(8.dp),
            medium = RoundedCornerShape(12.dp),
            large = RoundedCornerShape(18.dp),
        ),
        content = content,
    )
}
