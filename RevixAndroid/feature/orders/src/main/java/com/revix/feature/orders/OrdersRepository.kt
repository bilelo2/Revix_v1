package com.revix.feature.orders

import com.revix.core.common.AppDispatchers
import com.revix.core.database.LocalDataStore
import com.revix.core.database.OrderEntity
import com.revix.core.database.toEntity
import com.revix.core.network.ApiService
import com.revix.core.network.safeApiCall
import com.revix.core.security.SessionManager
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.withContext
import javax.inject.Inject
import javax.inject.Singleton

private const val PAGE_SIZE = 50

@Singleton
class OrdersRepository @Inject constructor(
    private val api: ApiService,
    private val store: LocalDataStore,
    private val session: SessionManager,
    private val dispatchers: AppDispatchers,
) {
    /** Room é a fonte da verdade da lista; a API apenas a alimenta. */
    fun observe(query: String, status: String): Flow<List<OrderEntity>> {
        val tenant = session.tenantKey() ?: return flowOf(emptyList())
        return store.database.orderDao().observe(tenant, query, status)
    }

    suspend fun summary(): Result<com.revix.core.model.OrdersSummary> = withContext(dispatchers.io) {
        runCatching {
            requireTenant()
            safeApiCall { api.ordersSummary() }
        }
    }

    suspend fun refresh(query: String, status: String): Result<Int> = withContext(dispatchers.io) {
        runCatching {
            val tenant = requireTenant()
            val page = safeApiCall {
                api.orders(
                    limit = PAGE_SIZE,
                    offset = 0,
                    query = query.ifBlank { null },
                    status = status.ifBlank { null },
                )
            }
            val dao = store.database.orderDao()
            dao.replacePage(tenant, page.items.map { it.toEntity(tenant) })
            page.total
        }
    }

    suspend fun loadMore(offset: Int, query: String, status: String): Result<Int> =
        withContext(dispatchers.io) {
            runCatching {
                val tenant = requireTenant()
                val page = safeApiCall {
                    api.orders(
                        limit = PAGE_SIZE,
                        offset = offset,
                        query = query.ifBlank { null },
                        status = status.ifBlank { null },
                    )
                }
                store.database.orderDao().upsertAll(page.items.map { it.toEntity(tenant) })
                page.total
            }
        }

    suspend fun technical(numero: String): Result<OrderEntity> = withContext(dispatchers.io) {
        runCatching {
            val tenant = requireTenant()
            val detail = safeApiCall { api.technical(numero) }
            val entity = detail.toEntity(tenant)
            store.database.orderDao().upsert(entity)
            entity
        }
    }

    fun cached(numero: String): Flow<com.revix.core.database.OrderEntity?> {
        val tenant = session.tenantKey() ?: return flowOf(null)
        return store.database.orderDao().observeOne(tenant, numero)
    }

    private fun requireTenant(): String =
        session.tenantKey() ?: error("Sessão sem oficina. Entre novamente.")
}
