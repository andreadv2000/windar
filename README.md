# Windar

Windar is a calendar app for Windows 11 with two parts:

- **The widget**, pinned to the desktop: a month card and an agenda. It stays behind your windows, has no
  taskbar button and stays visible with Win+D.
- **The main window**: Day, 3 days, Work week, Week, Month, Year and Agenda views, a small month and agenda in the sidebar, search,
  **My calendars**, where you connect services and pick what Windar shows, and **Settings**.

Both show the events of Google Calendar (one or more accounts), Outlook.com, Microsoft 365 and iCloud,
Todoist tasks and read-only calendars from iCal (.ics) links, let you tick tasks off, and create, change and
delete events and tasks, offline too. One Windar runs at a time; it lives in the tray.

- **UI:** Svelte 5 + TypeScript + Tailwind CSS v4 (`frontend/`), built to a single HTML file.
- **App:** Python 3.13 + pywebview (WebView2) (`src/wincal/`). Google Calendar API v3, Todoist API v1.
- **Secrets:** tokens in Windows Credential Manager. Nothing secret is stored in files or in the repo.

Design: [docs/DESIGN.md](docs/DESIGN.md)

## Install

Run `Windar-Setup-<version>.exe` (built with `scripts\build.ps1`, see below). It installs for your user
only, without admin rights, into `%LOCALAPPDATA%\Programs\Windar`, adds Windar to the Start menu and
can start it when you sign in. The installer is not code-signed, so Windows SmartScreen shows "Windows
protected your PC" the first time: choose **More info › Run anyway**. Uninstall from Windows Settings ›
Apps; your cache and sign-ins are kept for a later reinstall.

## Requirements (from source)

- Windows 11 (WebView2 is preinstalled)
- [uv](https://docs.astral.sh/uv/) and [pnpm](https://pnpm.io/) (Node 22+)

## First run

```powershell
uv sync
pnpm --dir frontend install
pnpm --dir frontend build
uv run wincal
```

The first run creates `%APPDATA%\WinCalendarWidget\config.toml` and opens the main window. Open
the menu at the top left, choose **My calendars** and pick a service: its guide takes you through
connecting it step by step, with links to the right pages.

### Connect Todoist

Copy your API token from Todoist > Settings > Integrations > Developer, paste it at the end of the
**Todoist** guide and press **Connect**. You can also run `uv run wincal --connect-todoist`.

### Sign in to Outlook.com or Microsoft 365

The **Outlook.com** guide takes you through it. Microsoft wants an app registered by you: in
[App registrations](https://entra.microsoft.com), with a free Azure account, register one for "Any Entra ID
Tenant + Personal Microsoft accounts" and add the redirect address `http://localhost` under **Mobile and
desktop applications**. Paste its *Application (client) ID* into the guide and sign in in the browser.
Without an Azure account, use the read-only link below.

Outlook emails the guests about every change to a meeting. Windar cannot attach files there, move an event
to another calendar, or bring back a deleted meeting with guests.

### Sign in to iCloud

Make an app-specific password at [account.apple.com](https://account.apple.com) (*Sign-In and Security* >
*App-Specific Passwords*) and give it to the **Apple iCloud** guide with your Apple Account address. It is
sent only to `icloud.com` and kept in Credential Manager. Windar cannot change the guests of an iCloud
event, attach files or move it to another calendar.

### Outlook.com, iCloud, Moodle and other calendar links

Their guides show where to find the calendar's iCal link (`https://…` or `webcal://…`) and end by pasting
it, with a name and a color. Any other iCal link works too, e.g. a university timetable or the "Secret
address in iCal format" of a Google calendar. These calendars are read-only. The link is kept in
Credential Manager, because it usually works like a password.

### Connect Google Calendar

You need your own OAuth client once (free). For your own account, Google's
[setup for personal use](https://support.google.com/cloud/answer/15544987) is the short way: no
verification, no "unverified app" warning and no sign-in that expires after 7 days. The **Google
Calendar** guide in Windar follows it:

1. Open the [Personal mode page](https://console.cloud.google.com/auth/overview/personal?clientType=desktop)
   with the account whose calendar you want.
2. Create a new project with application type **Desktop app** and press **Continue**.
3. Press **Download JSON** before closing the dialog; Google does not show the secret again.
4. Enable the [Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com)
   and the [Google Drive API](https://console.cloud.google.com/apis/library/drive.googleapis.com) (for event
   attachments) in that project.
5. In Windar press **Choose file…** and pick that JSON. It is copied to
   `%APPDATA%\WinCalendarWidget\client_secret.json`.
6. Press **Sign in with Google**, or run `uv run wincal --connect-google`, and approve in the browser.

A project that already exists cannot be switched to personal use. To let other accounts sign in with the
same client, set up an *External* project instead:

1. In [Google Cloud Console](https://console.cloud.google.com/), create a project.
2. In **APIs & Services > Library**, enable **Google Calendar API** and **Google Drive API**.
3. In **Google Auth Platform > Branding**, fill in the app name and your email. Under **Audience**,
   choose *External* and add yourself as a test user.
4. In **Audience**, press **Publish app** ("In production"). In "Testing" mode Google expires the
   sign-in after 7 days. An unverified personal app is fine: you will see an "unverified app"
   warning once during sign-in.
5. In **Clients**, create an OAuth client of type **Desktop app** and download its JSON.
6. Finish with steps 5 and 6 above.

Windar asks only for `calendar.events` (read and create events),
`calendar.calendarlist.readonly` (list your calendars and their colors) and `drive.file` (upload event
attachments; it sees only the files it uploads itself). If you connected before attachments existed,
disconnect and sign in again to grant `drive.file`.

### Fill in events from a photo (optional)

The scan button in the **New event** form reads a photo (poster, ticket, screenshot, handwritten note) with
Claude Opus 5.6 and fills in the form as an event or a task; you check it and press **Add**. It takes JPG,
PNG and WebP files; save an iPhone's HEIC photo as JPG first. The first time it asks for an API key from
[Claude Console](https://platform.claude.com/settings/keys): it is paid by use (a few cents a photo) and
separate from a claude.ai plan. The key is kept in Credential Manager.

Each photo you choose is reduced, stripped of its metadata (GPS position included) and sent to Anthropic,
which keeps it for up to 30 days. If Opus declines a photo, the API retries it on another Claude model.

### More accounts

In **My calendars**, open a connected service and press **Add another account**. A "personal use" Google key
works only for the account that made it, so each Google account needs its own. A calendar shared between two
Google accounts is shown once. An event cannot move to another account.

## Using it

### Main window

- Switch views with the Day / Week / Month / Year control or the keys D, W, M, Y; **More** has 3 days (3),
  Work week (5) and Agenda (A). ← and → move, T goes to today, N adds an item.
- **Write it in words:** "Lunch with Anna tomorrow at 1pm" in the title of a new event or task (or "Pranzo
  domani alle 13") offers its date, time and length: press Enter to use them.
- **Find a time** in the event form lists the free hours of the next days, your guests' too when their Google
  calendar lets you see them. The form also says when the event overlaps another.
- **Templates** keep an event's title, place, length, guests and more, to start others from.
- An event of Google Calendar can have a color of its own.
- **Print** (Ctrl+P, or the menu) prints the view on screen; **Export** saves the events of a period as an
  `.ics` file.
- Click an event or task for its details; right-click it, or an empty place, for a menu. Click an empty slot
  in Day or Week to add an event at that time, or drag over the time it takes; double-click a day in Month.
- Rest the pointer on a card that does not show everything: it opens over the others, with the whole title,
  the time, the place and the calendar.
- Drag a card to move it: it comes along above the grid, with the time it would get. Esc puts it back.
- **Day** has what is on now, what comes next, the day's tasks and its free time beside the hours. In **Week**
  one day is wider, today at first: click another day's name to widen that one, and again to open it. Empty
  hours of the night are folded; click their thin row to see them.
- **Month** shows what lasts days as one bar; click a day for everything on it. **Year** shades each day by its
  hours, of all calendars or of the one picked above the months.
- Drag an event or task to another time or day, into or out of the all-day row, or an event by its top or
  bottom edge to change its length. Esc cancels.
- Ctrl+Z takes back the last change and Ctrl+Y makes it again, as long as Windar runs. Ctrl+C and Ctrl+V copy
  the selected item to where the pointer is, Ctrl+D duplicates it, Del deletes it. A copied event does not
  repeat and invites nobody. Todoist cannot bring back a deleted task: Undo makes it again with its subtasks,
  without its comments and reminders.
- **Repeating events** repeat every so many days, weeks, months or years, on chosen weekdays, until a date or
  for a number of times. Changing, moving or deleting one asks whether it is for that event, that and the
  following ones, or all.
- **Guests and meetings:** add guests by email address, with or without an email from Google about each
  change, and a Google Meet link. Invitations have Yes, Maybe and No; events with a Meet, Zoom, Teams, Webex
  or Whereby link have **Join the meeting**.
- **Tasks** can have a time, a duration, a repetition (in Todoist's words, e.g. "every 3 days"), labels and subtasks.
  **No date** in the sidebar, next to **Agenda**, lists the ones without a date: click one to give it one,
  or drag it to a day of the small calendar.
- **The small calendar** and the agenda under it move together. The bar under a day is as long as the day is
  full, in the colors of its calendars, and a small red square is a task due. Point at a day to see what is
  on it; the arrows or the mouse wheel change the month, and the month's name opens all twelve. The line
  below sums up the week; click it to fold the month to that week.
- **Search** (Ctrl+F) looks in titles, places and notes, also beyond the loaded days: in all of Google
  Calendar (the closest matches of each calendar), in calendar links five years each way, and in Todoist's
  completed tasks.
- **Offline** every change is kept and shown at once, and sent when the connection is back. If the item
  changed elsewhere meanwhile, the change is not made and a red line says so. Undoing a change already sent
  needs the connection.
- **My calendars** shows or hides each calendar, Todoist project and section, in both windows, and adds
  calendars.
- **The keyboard** works in every view: the down arrow enters the calendar, the arrows move between days and
  their events, Enter opens one and Space completes a task. Screen readers hear each day and event by name.
- **From anywhere in Windows:** Ctrl+Alt+N starts a new event while you use other programs (other keys, or
  none, in Settings). Right-click Windar on the taskbar for a new event, a new task or today. Double-click
  an `.ics` file to pick which of its events to add, and to which calendar. The last two need the installed
  Windar, and Windows may ask first which app opens `.ics` files.
- **The menu** at the top left shows or hides each calendar and Todoist project with a click, with the number
  of its events and open tasks in what is on screen. It also has the theme, **My calendars**, **Settings**, and
  when Windar last refreshed, with a button to do it now.
- **Settings** (in the menu at the top left) has the light or dark theme (or the same as Windows), Windar's
  colors or the accent color of Windows, English or Italian, the date and time formats and the first day of
  the week (by default as in Windows), week numbers, a second time zone beside the hours, the view
  Windar opens with, the calendar for new events, the default
  reminder, the widget's size and hiding, starting with Windows and how often to refresh. Changes are used at
  once, in both windows.
- Closing the window hides it: Windar keeps running in the tray. Start Windar again, or choose **Open
  Windar** in the tray, to bring it back. Drag its edges to resize it; double-click the toolbar to
  maximize. Point at the maximize button for Windows' snap layouts.
- Windows' contrast themes are followed, in both windows.

### Widget

- The calendar and the agenda are those of the main window's sidebar. Click a day to jump the agenda there;
  scrolling the agenda moves the selection. The bar under a day says how full it is, the title opens the
  twelve months, and the line below the days folds the month to one week (a low widget starts that way).
- Beside the calendar: the chosen day, the hours planned and the tasks due. Point at another day to see its.
- The red **+** opens the main window with the form for a new event on the chosen day; the button next to
  it opens the main window.
- Click a task's checkbox to complete or reopen it. *No date* lists the tasks without one: drag a task to a
  day of the calendar, or click it to choose a date.
- Drag the left part of the top card (the big date) to move the widget. The position is remembered.
- Drag the grip in the agenda's bottom-right corner to resize the widget (when narrow, the date goes above
  the calendar); **Settings** or the tray icon's **Widget size** menu zooms everything, text included.
- Windows notifications: a reminder before an event (the event's *Alert*, or its calendar's default
  reminders in Google Calendar, or `default_alert_minutes` when the calendar has none), a notice when a
  timed event starts (*Open* shows it in the agenda; if the PC was asleep it comes on waking, while the
  event is still running), and
  one when a Todoist task with a time is due (*Complete* checks it off). Turn them off or change how they
  look in Windows Settings › System › Notifications › Windar.
- The icon has a dark and a light version, and follows the theme of Windar: in the app, on the taskbar, in
  the notification area, in notifications and on the Start menu, desktop and taskbar shortcuts (while
  Windar is closed they keep the last one). `Windar.exe` itself always has the dark one. Windows 11 keeps
  the old icon of a program pinned to the taskbar until you sign in again. **Settings › Update the taskbar
  too** (off at first) restarts the taskbar when you choose a theme in Windar: it disappears for a few
  seconds and open folders close. It is not restarted while files are being copied, nor when Windows
  changes the theme.
- The tray icon offers Open Windar, Refresh, Widget size, Start with Windows, the config and log
  folders, and Quit.

### Configuration (`%APPDATA%\WinCalendarWidget\config.toml`)

Settings changes the keys marked ✓ here, leaving the rest of the file as it is. After editing the file by
hand, restart Windar.

| Key | Default | Meaning |
|---|---|---|
| `refresh_minutes` ✓ | 5 | Minutes between refreshes |
| `google_calendar_ids` | `[]` | Calendars to show of the first Google account; empty = the ones checked in Google Calendar |
| `google_enabled` / `todoist_enabled` | `true` | Turn a source off (every Google account, or Todoist) |
| `default_alert_minutes` ✓ | 10 | Reminder for timed events without one, when their calendar has none either; 0 = off |
| `theme` ✓ | `"system"` | Colors: `"light"`, `"dark"`, or `"system"` for the same as Windows |
| `refresh_taskbar` ✓ | `false` | Restart the taskbar when a theme is chosen, so that it shows the icon of that theme |
| `accent` ✓ | `"windar"` | Or `"windows"`: the accent color chosen in Windows |
| `language` ✓ | `"system"` | `"en"`, `"it"`, or `"system"` for Windows' own (English when it is another one) |
| `week_start` ✓ | `"system"` | As in Windows, or `"monday"`, `"sunday"`, `"saturday"` |
| `time_format` ✓ | `"system"` | As in Windows, or `"12h"`, `"24h"` |
| `date_format` ✓ | `"system"` | As in Windows, or `"dmy"`, `"mdy"`, `"ymd"` |
| `new_event_shortcut` ✓ | `"Ctrl+Alt+N"` | Starts a new event from any program; empty = off |
| `opening_view` ✓ | `"week"` | What the main window opens with: `"day"`, `"three"`, `"workweek"`, `"week"`, `"month"`, `"year"`, `"agenda"` |
| `week_numbers` ✓ | `true` | The number of each week beside the Month view |
| `second_time_zone` ✓ | `""` | A second time zone beside the hours, e.g. `"America/New_York"`; empty = none |
| `top_bar` ✓ | `"full"` | The main window's top bar: `"full"`, `"standard"` or `"narrow"`; it gets smaller by itself in a small window |
| `default_calendar` ✓ | `""` | Id of the calendar for new events; empty = the first one that can be changed |
| `width` / `height` | 492 / 860 | Size in logical pixels; height is capped to the screen |

The accounts after the first are listed in `accounts.json` beside it, without their passwords; each extra
Google account has its key file there too. Cache and window position are in `%LOCALAPPDATA%\WinCalendarWidget`, logs in its `Logs` folder.

## Development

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

### Build the installer

```powershell
.\scripts\build.ps1
```

It builds the UI, bundles `dist\Windar\Windar.exe` with PyInstaller (`packaging\windar.spec`) and, if
[Inno Setup 6](https://jrsoftware.org/isinfo.php) is installed (`winget install JRSoftware.InnoSetup`),
writes `dist\Windar-Setup-<version>.exe` from `packaging\installer.iss`. `-NoInstaller` stops after the
exe. The version comes from `src\wincal\__init__.py`.

`packaging\licenses.py` writes `LICENSE.txt` and `THIRD-PARTY-LICENSES.txt` next to the exe from what is
really in the bundle. The build stops if a library has no license text, contains GPL code or is new to it.

### Layout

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
  i18n.py             Italian for the tray, notifications and jump list
  models.py           shared data (camelCase on the wire)
  services/           calendar logic on Google's event format (google_calendar.py), spoken by Google, Outlook
                      (microsoft.py) and iCloud (icloud.py) through event_api.py; OAuth, repetition rules, Todoist, photo reading (Claude), keyring, .ics files, HTTP errors
  desktop/            desktop pinning, main window, single instance, tray, toasts, autostart, jump list, shortcut, taskbar, window frame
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
  lib/drag.ts         where dragged items land
packaging/            PyInstaller spec, Inno Setup script; scripts/build.ps1 runs both
  lib/pythonSource.ts bridge client; lib/mockSource.ts browser mock data
```

### Windows notes

- The window is see-through: the page background is transparent and the DWM frame is extended over the
  whole window (`DwmExtendFrameIntoClientArea`). WebView2 draws with DirectComposition, so a window
  region or a color key would not hide anything. A window region on the cards the UI reports still makes
  clicks between and around them reach the desktop.
- The widget is *owned* by the desktop window (Progman), which keeps it visible with Win+D. It is sent
  back to the bottom of the z-order whenever it loses focus, and pinned again when Explorer restarts.
- DPI awareness is per thread: every thread that sizes or shapes the window calls
  `make_thread_dpi_aware()` first.

## License

[MIT](LICENSE). The libraries inside the installer keep their own licenses, listed in
`THIRD-PARTY-LICENSES.txt` in the program folder.

## Report a problem

The log is `%LOCALAPPDATA%\WinCalendarWidget\Logs\wincal.log`. Windar hides codes, keys, email addresses
and private links in it, but read it before you attach it to a public issue.
