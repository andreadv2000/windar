# Development

Windar has a Python part, which talks to the services and to Windows, and a web interface shown in WebView2.

| Part | Built with |
|---|---|
| App (`src/wincal`) | Python 3.13, pywebview (WebView2), pydantic, httpx |
| Interface (`frontend`) | Svelte 5, TypeScript, Tailwind CSS 4, built to a single HTML file |
| Installer (`packaging`) | PyInstaller, Inno Setup 6 |

## Set up

You need Windows 11, [uv](https://docs.astral.sh/uv/) and [pnpm](https://pnpm.io/) with Node 22 or later.

```powershell
uv sync
pnpm --dir frontend install
pnpm --dir frontend build
uv run wincal
```

The first run creates `%APPDATA%\WinCalendarWidget\config.toml` and opens the main window. Only one Windar
runs at a time: quit the installed one from its tray icon first. Build the interface before the tests, which
read the built page.

## Run it while you work

```powershell
pnpm --dir frontend dev       # UI in the browser with mock data: http://localhost:5173
uv run wincal --dev --devtools   # desktop window loading the dev server (live reload, devtools)
uv run wincal --debug            # verbose logs, no devtools
```

Checks:

```powershell
uv run ruff check .; uv run ruff format --check .; uv run mypy; uv run pytest
```

```powershell
pnpm --dir frontend check; pnpm --dir frontend lint; pnpm --dir frontend test
```

`uv run pre-commit install` runs the same checks before each commit.

## Build the installer

```powershell
.\scripts\build.ps1
```

It builds the UI, bundles `dist\Windar\Windar.exe` with PyInstaller (`packaging\windar.spec`) and, if
[Inno Setup 6](https://jrsoftware.org/isinfo.php) is installed (`winget install JRSoftware.InnoSetup`),
writes `dist\Windar-Setup-<version>.exe` from `packaging\installer.iss`. `-NoInstaller` stops after the
exe. The version comes from `src\wincal\__init__.py`.

`packaging\licenses.py` writes `LICENSE.txt` and `THIRD-PARTY-LICENSES.txt` next to the exe from what is
really in the bundle. The build stops if a library has no license text, contains GPL code or is new to it.

### Windar's own sign-in keys

With them people sign in to Google, Microsoft, Todoist and GitHub with one click; without them they need a key
or a token of their own.
They go in `src\wincal\app_keys.json`, which git ignores and the build bundles:

```json
{
  "google": { "client_id": "….apps.googleusercontent.com", "client_secret": "…" },
  "microsoft": "00000000-0000-0000-0000-000000000000",
  "todoist": "tdd_00000000000000000000000000000000",
  "github": { "client_id": "Iv…", "app": "windar" },
  "test": true
}
```

- `google`: an OAuth client of type **Desktop app**, in an *External* project with the Google Calendar and Google
  Drive APIs enabled. The permissions are the `SCOPES` of `services/google_auth.py`. Until Google verifies the
  project, people see an "unverified app" warning and at most 100 new users can sign in.
- `microsoft`: the *Application (client) ID* of an app for "Any Entra ID Tenant + Personal Microsoft accounts",
  with `http://localhost` under **Mobile and desktop applications**. It is not a secret.
- `todoist`: the `client_id` that a POST to `https://api.todoist.com/oauth/register` answers with
  ([Dynamic Client Registration](https://developer.todoist.com/api/v1/#dynamic-client-registration)), for a public
  client: `token_endpoint_auth_method` "none", `grant_types` "authorization_code" and "refresh_token", `scope`
  "data:read_write data:delete" and `http://localhost` addresses in `redirect_uris`. It is not a secret. Todoist
  documents `localhost` only "for testing"; it accepted any port when tried in December 2026.
- `github`: a [GitHub App](https://github.com/settings/apps/new) for **Any account**, with **Enable Device Flow** on,
  the webhook off, and read-only access to the repositories' Contents and Pull requests. `client_id` is its *Client
  ID*, not the App ID; `app` is its name in `github.com/apps/<app>`. Neither is a secret, and none is needed.
- `test`: true for the keys of test projects. Each of the four keys can be left out.

`.\scripts\build.ps1 -Public` stops if a key is missing or if they are the test ones. Google's secret can be
extracted from the app: that is expected of desktop apps, but do not commit it. Changing the keys signs out the
people who used the old ones.

## Layout

```
src/wincal/
  app.py              entry point: widget, main window, tray, notifications
  bridge.py           methods the UI calls (window.pywebview.api)
  sync.py             merges every account + Todoist, cache fallback, offline queue
  accounts.py         the calendar accounts; ids of all but the first start with the account's name
  store.py            templates and the length of tasks
  cache.py            SQLite snapshot and changes waiting to be sent
  changes.py          a change made in the app, and how it looks before it is sent
  history.py          undo and redo
  settings.py         the Settings page: config.toml, widget and start-up options
  logs.py             the log file, without codes, keys and addresses
  i18n.py             Italian for the tray, notifications and jump list
  models.py           shared data (camelCase on the wire)
  services/           calendar logic on Google's event format (google_calendar.py), spoken by Google,
                      Outlook (microsoft.py) and iCloud (icloud.py) through event_api.py; OAuth,
                      repetition rules, Todoist, GitHub (read only), photo reading (Claude), weather (Open-Meteo), keyring, .ics files, HTTP
  desktop/            desktop pinning, main window, single instance, tray, toasts, autostart, jump list, global shortcuts, taskbar, window frame
frontend/src/
  App.svelte          widget: layout, scroll sync, window shape reporting
  MainApp.svelte      main window: sidebar, toolbar, views, popovers
  lib/components/     widget parts; app/ holds the main window's (TimeGrid, MonthView, YearView…)
  lib/calendarView.ts view ranges, the time-grid layout and search
  app.css             every color, as a light and a dark one
  contrast.css        Windows' contrast themes
  lib/i18n/           t("English text") and its Italian; dates in the order chosen
  lib/theme.svelte.ts puts the chosen theme and accent on the page
  lib/prefs.svelte.ts the settings, as every view reads them
  lib/weather.ts      what the forecast says about each day and its events
  lib/drag.ts         where dragged items land
  lib/pythonSource.ts bridge client; lib/mockSource.ts browser mock data
packaging/            PyInstaller spec, Inno Setup script, licenses; scripts/build.ps1 runs them
```

## Windows notes

- The window is see-through: the page background is transparent and the DWM frame is extended over the
  whole window (`DwmExtendFrameIntoClientArea`). WebView2 draws with DirectComposition, so a window
  region or a color key would not hide anything. A window region on the cards the UI reports still makes
  clicks between and around them reach the desktop.
- The widget is *owned* by the desktop window (Progman), which keeps it visible with Win+D. It is sent
  back to the bottom of the z-order whenever it loses focus, and pinned again when Explorer restarts.
- DPI awareness is per thread: every thread that sizes or shapes the window calls
  `make_thread_dpi_aware()` first.

The look of the first version is described in [DESIGN.md](DESIGN.md).
