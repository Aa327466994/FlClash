package com.chilirocket.app

import android.app.Application
import android.content.Context
import com.chilirocket.app.common.GlobalState

class ChiliRocketApplication : Application() {
    override fun attachBaseContext(base: Context?) {
        super.attachBaseContext(base)
        GlobalState.init(this)
    }

    override fun onCreate() {
        super.onCreate()
        UsageCollector.launch()
    }
}
