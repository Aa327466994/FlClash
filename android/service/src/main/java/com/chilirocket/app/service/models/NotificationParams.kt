package com.chilirocket.app.service.models

data class NotificationParams(
    val title: String = "ChiliRocket",
    val stopText: String = "STOP",
    val onlyStatisticsProxy: Boolean = false,
    val showStopAction: Boolean = true,
)
