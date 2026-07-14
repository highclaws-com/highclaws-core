# Locales

The application supports the following locales in this fixed order:

| Order | Locale | Display name |
| ---: | --- | --- |
| 1 | `en-US` | English |
| 2 | `de-DE` | Deutsch |
| 3 | `fr-FR` | Français |
| 4 | `zh-CN` | 简体中文 |
| 5 | `zh-TW` | 繁體中文 |
| 6 | `ja-JP` | 日本語 |
| 7 | `ko-KR` | 한국어 |
| 8 | `es-ES` | Español |
| 9 | `pt-BR` | Português |

This order is fixed and consistent across every application language menu.

Locale resources use the full BCP 47 key as their directory and resource key, for example `src/locales/zh-TW/`.

Full locale keys are preserved across application boundaries. Locale subtags are not trimmed, and bare language aliases such as `en` or `zh` are not used.

Related resource keys and top-level directories exactly match the application locale keys. External integrations may translate these keys only when they require a different locale identifier.

`en-US` is the fallback locale. Adding or removing a locale requires updating every localized application, the tutorial resources, this ordered list, and the affected build checks together.
