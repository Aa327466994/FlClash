package com.flclash.app

import android.app.Application
import android.content.Context
import com.flclash.app.common.GlobalState

class FlClashApplication : Application() {
    override fun attachBaseContext(base: Context?) {
        super.attachBaseContext(base)
        GlobalState.init(this)
    }
}
