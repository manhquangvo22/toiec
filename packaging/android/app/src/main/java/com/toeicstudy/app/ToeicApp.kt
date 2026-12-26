package com.toeicstudy.app

import android.app.Application

class ToeicApp : Application() {
    lateinit var serverManager: LocalServerManager
        private set

    override fun onCreate() {
        super.onCreate()
        serverManager = LocalServerManager(applicationContext)
    }
}
