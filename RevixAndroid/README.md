# Revix Android (Fase 5a)

App nativo do mecânico: login por código da oficina, troca de senha provisória,
OS atribuídas (lista paginada + filtros), leitura técnica, diagnóstico e fotos
com sincronização offline e idempotência.

## Requisitos

- JDK 17 (AGP 8.5.2 / Gradle 8.7 não rodam no JBR 25 que acompanha o Android Studio atual).
- Android SDK com plataforma API 35 e build-tools 36.0.0 (ajuste em `build-logic/` se necessário).
- `local.properties` apontando para o SDK (copie `local.properties.example`).
- `android.overridePathCheck=true` em `gradle.properties` é **temporário**: o
  checkout atual contém `Padrão` (não-ASCII) e o AGP recusa esse caminho no
  Windows. Remova a propriedade ao mover o projeto para uma pasta ASCII.

## Build

```bat
set JAVA_HOME=<jdk17>
gradlew.bat :app:assembleDebug
```

Flavors: `homolog` e `producao`. A base URL vem de `BuildConfig.API_BASE_URL`,
configurada por `REVIX_API_BASE_URL` / `REVIX_API_BASE_URL_HOMOLOG` (sem `VITE_*`).
O `gradle.properties` deste projeto é **versionado** e só contém valores
inofensivos; valores reais e senhas devem ir em `-P...` ou no
`~/.gradle/gradle.properties` do usuário.

APK: `app/build/outputs/apk/<flavor>/debug/app-<flavor>-debug.apk`.

## Assinatura (APK assinado, sem Play Store)

`app/build.gradle.kts` declara `signingConfigs.release` com **placeholders** e
resolve `storeFile` via `rootProject.file(...)` (padrão: `RevixAndroid/signing/revix-release.jks`).
Antes de `assembleRelease`, gere sua keystore fora do repositório e passe as
propriedades via `-P` ou `~/.gradle/gradle.properties` (nunca versionado):

```bat
keytool -genkeypair -v -keystore C:\caminho\seguro\revix-release.jks -alias revix -keyalg RSA -keysize 2048 -validity 10000
gradlew.bat -PREVIX_KEYSTORE_FILE=... -PREVIX_KEYSTORE_PASSWORD=... -PREVIX_KEY_ALIAS=revix -PREVIX_KEY_PASSWORD=... :app:assembleRelease
```

Nenhuma keystore ou senha real está incluída neste projeto.

## Arquitetura

- `build-logic/`: convenções Compose/Hilt/minSdk 26/signingConfigs.
- `core/model`: DTOs; `core/common`: erro, dispatchers, clock.
- `core/network`: Retrofit/OkHttp, AuthInterceptor, Authenticator com fila,
  IdempotencyKeyInterceptor e mapeamento 401/403/409/422.
- `core/security`: Keystore + EncryptedSharedPreferences (senha NUNCA é gravada).
- `core/database`: Room com `tenant_id` em todas as entidades; trocar de oficina
  limpa Room e tokens.
- `feature/auth`, `feature/orders`, `feature/work`, `feature/sync`: UI Compose →
  ViewModel(StateFlow) → Repository → Remote/Local; outbox com WorkManager e
  UUID de idempotência persistido.

Conflito de versão (409/422) nunca sobrescreve silenciosamente: a operação fica
em `CONFLITO` e exige "Reabrir OS e reenviar", que gera nova chave com a versão
atual. Falhas transitivas (rede/5xx/425) usam o mesmo UUID e backoff exponencial.
Conflito de foto NÃO é reenviado (o endpoint de upload não é idempotente): as
fotos são descartadas e o usuário deve selecioná-las novamente.

Fotos pendentes ficam em `filesDir` (nunca `cacheDir`) e são apagadas em logout,
troca de oficina e troca confirmada de tenant no login. A sessão expirada limpa
tokens e usuário, mas preserva a outbox da mesma oficina para retomar após
novo login.
