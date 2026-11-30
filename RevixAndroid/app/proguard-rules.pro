# DTOs são (de)serializados pelo Gson via reflexão.
-keepattributes Signature
-keepattributes InnerClasses
-keepattributes AnnotationDefault
-keep class com.revix.core.model.** { *; }
-keep class com.revix.core.database.** { *; }
-keep class com.google.gson.** { *; }

# Retrofit / OkHttp
-dontwarn okhttp3.internal.**
-dontwarn retrofit2.**
-keep class retrofit2.** { *; }

# WorkManager / Hilt
-keep class * extends androidx.work.ListenableWorker { *; }
-keepnames class androidx.work.Configuration
