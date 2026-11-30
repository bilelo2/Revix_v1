package com.revix.core.database

import android.content.Context
import androidx.room.Room
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.android.scopes.ActivityRetainedScoped
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Fonte local da verdade. Cache é descartável: fallbackToDestructiveMigration
 * é aceitável porque nenhum dado do servidor vive apenas aqui (outbox é
 * recriado pelo usuário em caso de migration incompatível).
 */
@Singleton
class LocalDataStore @Inject constructor(@ApplicationContext context: Context) {
    val database: RevixDatabase by lazy {
        Room.databaseBuilder(context, RevixDatabase::class.java, "revix_local.db")
            .addMigrations(RevixDatabase.MIGRATION_1_2)
            .fallbackToDestructiveMigration()
            .build()
    }

    suspend fun clearAll() = database.clearEverything()
}

/** Facade injetável usada por auth/orders/work/sync sem acoplar Hilt módulos. */
class TenantDataCleaner @Inject constructor(private val store: LocalDataStore) {
    suspend fun clear() = store.clearAll()
}

/** Marcação de escopo apenas para documentar que DAOs não são singletons de UI. */
@ActivityRetainedScoped
class DaoAccess @Inject constructor(store: LocalDataStore) {
    val orders: OrderDao = store.database.orderDao()
    val pending: PendingDao = store.database.pendingDao()
    val photos: LocalPhotoDao = store.database.photoDao()
}
