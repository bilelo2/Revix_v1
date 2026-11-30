package com.revix.core.database

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

@Database(
    entities = [
        OrderEntity::class,
        PendingOperationEntity::class,
        LocalPhotoEntity::class,
    ],
    version = 2,
    exportSchema = false,
)
abstract class RevixDatabase : RoomDatabase() {
    abstract fun orderDao(): OrderDao
    abstract fun pendingDao(): PendingDao
    abstract fun photoDao(): LocalPhotoDao

    /** Usado ao trocar de oficina: nenhum registro sobrevive no mesmo aparelho. */
    fun clearEverything() {
        clearAllTables()
    }

    companion object {
        /** v2: posse do lease por operação + contador de expirações de sessão. */
        val MIGRATION_1_2 = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("ALTER TABLE pending_operations ADD COLUMN claim_token TEXT")
                db.execSQL("ALTER TABLE pending_operations ADD COLUMN auth_resets INTEGER NOT NULL DEFAULT 0")
            }
        }
    }
}
