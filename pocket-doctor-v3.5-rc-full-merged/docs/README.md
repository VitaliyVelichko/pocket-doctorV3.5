
# Pocket Doctor — V2.9 Core UI (Classic)
SwiftUI + Jetpack Compose екрани **Today** і **Twin**, підключені до нашого API.

## iOS (SwiftUI, iOS 16+)
- Відкрий Xcode → File → Add Packages… → Add Local → вибери `mobile/ios/PocketDoctorUI`.
- Використання:
```swift
import PocketDoctorUI
@main struct DemoApp: App { var body: some Scene { WindowGroup { TodayView() } } }
```
- Для Twin: `TwinView()`.
- Налаштуй `ApiConfig.baseURL` якщо бекенд не на localhost.

## Android (Compose)
- Скопіюй `mobile/android/PocketDoctorUI/*.kt` у свій `app/src/main/java/...` пакет.
- Додай залежності Compose + Coroutines. У емуляторі бекенд `http://10.0.2.2:8000`.
- Використання в `setContent { TodayScreen() }` або `TwinScreen()`.

## API очікується сумісним з V2.8 FULL
- /v1/auth/login → Bearer JWT
- /v2/daily/overview
- /v2/twin/simulate
