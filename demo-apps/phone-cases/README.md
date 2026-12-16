# phone-cases demo app

A small XML-views app with one screen per mvpsync check that can be seen on a phone. Each screen does the thing an Android 17 (API 37) change breaks, then writes one line to logcat with the tag `MvpSyncE2E`:

```
token=<run token> case=<recipe id> result=<outcome> detail=<extra>
```

| Screen | Checks |
|---|---|
| `InsetsActivity` (launcher) | E2E-010, E2E-011, E2E-012, E2E-020 |
| `CutoutActivity` | E2E-013 |
| `BackActivity`, `KeyBackActivity`, `OptOutBackActivity` | PB-001, PB-002, PB-003 |
| `TextHeightActivity` | TXT-001 |
| `ReflectionActivity` | MQ-001, REF-001 |
| `LocalNetworkActivity` | NET-001 |
| `AudioActivity` | AUD-001 (hand check only, see the docs) |
| `ContactsActivity` | CP2-001 |

It targets API 35 as written. [`scripts/e2e/run-phone-e2e.ps1`](../../scripts/e2e/run-phone-e2e.ps1) builds it three ways and compares them; see [docs/phone-e2e.md](../../docs/phone-e2e.md).

Some lint checks are turned off in `app/build.gradle.kts`, because the screens use hidden APIs on purpose.
