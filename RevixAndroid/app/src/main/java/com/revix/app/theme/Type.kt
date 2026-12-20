package com.revix.app.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import com.revix.app.R

@OptIn(ExperimentalTextApi::class)
private fun variable(res: Int, weight: FontWeight) = Font(
    resId = res,
    weight = weight,
    variationSettings = FontVariation.Settings(FontVariation.weight(weight.weight)),
)

private val weights = listOf(FontWeight.Normal, FontWeight.Medium, FontWeight.SemiBold, FontWeight.Bold, FontWeight.ExtraBold)

/** Fontes embutidas (OFL): Outfit para títulos e DM Sans para o corpo, como no web. */
val OutfitFamily = FontFamily(weights.map { variable(R.font.outfit_variable, it) })
val DmSansFamily = FontFamily(weights.map { variable(R.font.dmsans_variable, it) })

private val base = Typography()
private fun TextStyle.heading(weight: FontWeight) = copy(fontFamily = OutfitFamily, fontWeight = weight)
private fun TextStyle.body(weight: FontWeight? = null) =
    copy(fontFamily = DmSansFamily, fontWeight = weight ?: fontWeight)

val RevixTypography = Typography(
    displayLarge = base.displayLarge.heading(FontWeight.Bold),
    displayMedium = base.displayMedium.heading(FontWeight.Bold),
    displaySmall = base.displaySmall.heading(FontWeight.Bold),
    headlineLarge = base.headlineLarge.heading(FontWeight.Bold),
    headlineMedium = base.headlineMedium.heading(FontWeight.Bold),
    headlineSmall = base.headlineSmall.heading(FontWeight.Bold),
    titleLarge = base.titleLarge.heading(FontWeight.SemiBold),
    titleMedium = base.titleMedium.heading(FontWeight.SemiBold),
    titleSmall = base.titleSmall.body(FontWeight.SemiBold),
    bodyLarge = base.bodyLarge.body(),
    bodyMedium = base.bodyMedium.body(),
    bodySmall = base.bodySmall.body(),
    labelLarge = base.labelLarge.body(FontWeight.SemiBold),
    labelMedium = base.labelMedium.body(FontWeight.SemiBold),
    labelSmall = base.labelSmall.body(FontWeight.Medium),
)
