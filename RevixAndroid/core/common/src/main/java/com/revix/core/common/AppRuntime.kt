package com.revix.core.common

import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class AppDispatchers @Inject constructor() {
    val io: CoroutineDispatcher = Dispatchers.IO
    val default: CoroutineDispatcher = Dispatchers.Default
    val main: CoroutineDispatcher = Dispatchers.Main.immediate
}

interface AppClock {
    fun nowMillis(): Long
}

@Singleton
class SystemClock @Inject constructor() : AppClock {
    override fun nowMillis(): Long = System.currentTimeMillis()
}
