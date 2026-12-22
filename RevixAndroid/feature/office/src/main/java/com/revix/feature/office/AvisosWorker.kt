package com.revix.feature.office

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.hilt.work.HiltWorker
import androidx.work.*
import com.revix.core.security.SessionManager
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import java.util.concurrent.TimeUnit

/**
 * A cada ~15 min consulta os avisos do servidor e mostra uma notificação do
 * Android para cada aviso novo (sem Firebase). O último aviso já visto fica
 * guardado por usuário, então nada é notificado duas vezes.
 */
@HiltWorker
class AvisosWorker @AssistedInject constructor(
    @Assisted private val context: Context,
    @Assisted params: WorkerParameters,
    private val office: OfficeApi,
    private val session: SessionManager,
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val atual = session.snapshot() ?: return Result.success()
        if (atual.user.mustChange || atual.user.isPlatform) return Result.success()
        val resposta = runCatching { office.avisos() }.getOrNull() ?: return Result.retry()
        val prefs = context.getSharedPreferences("revix_avisos", Context.MODE_PRIVATE)
        val chave = "ultimo_${atual.user.id}"
        val ultimo = if (prefs.contains(chave)) prefs.getInt(chave, 0) else null
        val novos = AvisosLogica.paraNotificar(resposta.itens, ultimo)
        if (novos.isNotEmpty()) notificar(novos)
        prefs.edit().putInt(chave, maxOf(ultimo ?: 0, AvisosLogica.maiorId(resposta.itens))).apply()
        return Result.success()
    }

    private fun notificar(novos: List<Aviso>) {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) return
        if (Build.VERSION.SDK_INT >= 26) {
            context.getSystemService(NotificationManager::class.java).createNotificationChannel(
                NotificationChannel(CANAL, "Avisos da oficina", NotificationManager.IMPORTANCE_DEFAULT),
            )
        }
        val abrir = context.packageManager.getLaunchIntentForPackage(context.packageName)?.let {
            PendingIntent.getActivity(context, 0, it, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        }
        val gerente = NotificationManagerCompat.from(context)
        // Mais de 5 de uma vez viram um resumo; o resto fica no sino do app.
        val lista = if (novos.size > 5) novos.takeLast(1) else novos
        lista.forEach { a ->
            val titulo = if (novos.size > 5) "${novos.size} avisos novos" else a.titulo
            val texto = if (novos.size > 5) "Abra o Revix para ver." else a.texto
            gerente.notify(
                if (novos.size > 5) 0 else a.id,
                NotificationCompat.Builder(context, CANAL)
                    .setSmallIcon(android.R.drawable.ic_dialog_info)
                    .setContentTitle(titulo).setContentText(texto)
                    .setAutoCancel(true).setContentIntent(abrir).build(),
            )
        }
    }

    companion object {
        private const val CANAL = "avisos"
        private const val TRABALHO = "revix-avisos"

        fun agendar(context: Context) {
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                TRABALHO, ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<AvisosWorker>(15, TimeUnit.MINUTES)
                    .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                    .build(),
            )
        }
    }
}
