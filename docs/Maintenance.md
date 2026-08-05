# Maintenance

Maintenance behavior is configured in
[`app/ui_notice/notice.config.js`](../app/ui_notice/notice.config.js).

```js
export const MODE = 'off'
export const INJECTED_NOTICE = 'This website will undergo maintenance soon.'
```

`MODE` supports:

- `off`: Pass requests through unchanged.
- `notice`: Inject a persistent PrimeVue warning Toast in the top-left corner.
- `maintenance`: Return the maintenance page with HTTP `503`.

## Announce maintenance

1. Set `MODE` to `notice`.
2. Update `injected_notice_summary` and `injected_notice_detail` in
   [`app/ui_notice/src/translate.json`](../app/ui_notice/src/translate.json).
3. Deploy the commit through the `Publish to jsDelivr` workflow.

The Toast is i18n-aware and resolves the user's language via `i18next-browser-languagedetector`
(querystring → cookie → localStorage → navigator).

Closing the Toast writes the current deployment SHA to `localStorage` under
`notice-dismissed`. A new deployment SHA displays the Toast again.

## Start maintenance

1. Set `MODE` to `maintenance`.
2. Update `maintenance_notice` in
   [`app/ui_notice/src/translate.json`](../app/ui_notice/src/translate.json) if needed.
3. Deploy the commit.

The Worker serves the published maintenance page from the notice CDN. There is
no embedded fallback page.

## Finish maintenance

Set `MODE` back to `off` and deploy again.
