# User guide

- [Install and remove](#install-and-remove)
- [Main window](#main-window)
- [Widget](#widget)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Configuration file](#configuration-file)

## Install and remove

The installer puts Windar in `%LOCALAPPDATA%\Programs\Windar`, for your user only, adds it to the Start menu
and can start it when you sign in. One Windar runs at a time, and it lives in the tray. When you uninstall it
from Windows Settings › Apps, your cache and sign-ins are kept for a later reinstall.

## Main window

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
- **Weather:** choose your city with **Set city** in the top bar, which then shows the temperature. Click it for
  the next hours, with your events on the same line and a warning when rain or snow is likely as one starts,
  and for the next 7 days: click one to go to it. In the views with columns each of those days has its own
  weather beside its name. It is refreshed every half hour; without a connection the last one stays, in grey,
  with its time. **Change city** also removes the city, and then nothing is asked for. Degrees are Celsius.
- **Offline** every change is kept and shown at once, and sent when the connection is back. If the item
  changed elsewhere meanwhile, the change is not made and a red line says so. Undoing a change already sent
  needs the connection.
- **My calendars** shows or hides each calendar, Todoist project and section, in both windows, and adds
  calendars. Each account is a row that names what it shows: click it for the switches. For GitHub, turn on
  the repositories to show.
- **GitHub** items are read only: open one, then **Open on GitHub** to act on it. See
  [how to connect it](connect-accounts.md#github).
- **The keyboard** works in every view: the down arrow enters the calendar, the arrows move between days and
  their events, Enter opens one and Space completes a task. Screen readers hear each day and event by name.
- **From anywhere in Windows:** Ctrl+Alt+N starts a new event while you use other programs (other keys, or
  none, in Settings). Right-click Windar on the taskbar for a new event, a new task or today. Double-click
  an `.ics` file to pick which of its events to add, and to which calendar. The last two need the installed
  Windar, and Windows may ask first which app opens `.ics` files.
- **The menu** at the top left shows or hides each calendar, Todoist project and chosen GitHub repository with a click, with the number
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

## Widget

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

## Keyboard shortcuts

**Settings** › **App** › **Keyboard shortcuts** turns each shortcut on or off and changes its keys: click
them, then press the new ones. A shortcut that is off remembers its keys.

These work in any program. All but the first are off until you turn them on, because Windows takes the keys
away from the other programs:

| Keys | What they do |
|---|---|
| `Ctrl+Alt+N` | New event |
| `Ctrl+Alt+T` | New task |
| `Ctrl+Alt+W` | Open Windar |
| `Ctrl+Alt+G` | Go to today |
| `Ctrl+Alt+F` | Search |

These work in the main window:

| Keys | What they do |
|---|---|
| `D` `W` `M` `Y` | Day, Week, Month, Year |
| `3` `5` `A` | 3 days, Work week, Agenda |
| `T` | Go to today |
| `N` · `Shift+N` | New event or task · new task |
| `Ctrl+F` | Search |
| `Ctrl+D` | Duplicate |
| `Ctrl+P` | Print |
| `R` · `S` | Refresh now · open Settings |

And these always stay the same:

| Keys | What they do |
|---|---|
| `←` `→` | Move back and forward |
| `Ctrl+Z` · `Ctrl+Y` | Undo · redo |
| `Ctrl+C` · `Ctrl+V` | Copy · paste |
| `Del` | Delete |
| `↓`, then arrows · `Enter` · `Space` | Enter the calendar and move · open · complete a task |
| `Esc` | Cancel or close |

## Configuration file

The settings are in `%APPDATA%\WinCalendarWidget\config.toml`.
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
| `shortcuts` ✓ | `{}` | Shortcuts with other keys than the usual ones, e.g. `{ new-event = "Ctrl+Alt+E" }`. It replaces `new_event_shortcut`, which is read only until a shortcut is changed in Settings |
| `shortcuts_off` ✓ | `["new-task", "open", "today", "search"]` | The shortcuts that are off |
| `opening_view` ✓ | `"week"` | What the main window opens with: `"day"`, `"three"`, `"workweek"`, `"week"`, `"month"`, `"year"`, `"agenda"` |
| `week_numbers` ✓ | `true` | The number of each week beside the Month view |
| `second_time_zone` ✓ | `""` | A second time zone beside the hours, e.g. `"America/New_York"`; empty = none |
| `top_bar` ✓ | `"full"` | The main window's top bar: `"full"`, `"standard"` or `"narrow"`; it gets smaller by itself in a small window |
| `default_calendar` ✓ | `""` | Id of the calendar for new events; empty = the first one that can be changed |
| `width` / `height` | 492 / 860 | Size in logical pixels; height is capped to the screen |

The accounts after the first are listed in `accounts.json` beside it, without their passwords; each extra
Google account has its key file there too. The city of the weather is in `weather.json`. Cache and window position are in `%LOCALAPPDATA%\WinCalendarWidget`, logs in its `Logs` folder.
