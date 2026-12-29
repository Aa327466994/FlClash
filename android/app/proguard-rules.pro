
-keep class com.chilirocket.app.models.** { *; }

-keep class com.chilirocket.app.service.models.** { *; }

# Gson serializes the observation and its run identity by field name.
-keep class com.chilirocket.app.ServiceStateMachine$Observation { *; }
-keep class com.chilirocket.app.common.RunId { *; }
