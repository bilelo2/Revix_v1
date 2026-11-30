# Assinatura (APK assinado, sem Play Store)

Esta pasta documenta o local padrão da keystore de release. **Não versionar**
`revix-release.jks`, `.keystore`, nem senhas.

`app/build.gradle.kts` resolve `storeFile` com `rootProject.file(...)`, ou seja,
o caminho padrão `signing/revix-release.jks` é relativo à raiz `RevixAndroid/`
(e não a `app/`).

O `gradle.properties` do projeto é versionado e contém **apenas placeholders
inofensivos** (`REVIX_KEYSTORE_FILE`, `REVIX_KEY_ALIAS`). As senhas devem ser
passadas em `-P` ou, de forma mais segura, no `~/.gradle/gradle.properties`
do usuário (nunca versionado):

```properties
REVIX_KEYSTORE_FILE=C:/caminho/seguro/revix-release.jks
REVIX_KEYSTORE_PASSWORD=...
REVIX_KEY_ALIAS=revix
REVIX_KEY_PASSWORD=...
```

Geração da keystore (fora do repositório):

```bat
keytool -genkeypair -v -keystore C:\caminho\seguro\revix-release.jks -alias revix -keyalg RSA -keysize 2048 -validity 10000
gradlew.bat :app:assembleRelease
```

Sem esses valores reais, `assembleRelease` falha na validação de assinatura —
isso é esperado e não deve ser contornado com segredo fake versionado.
