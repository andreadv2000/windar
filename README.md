<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/design/app-icon-dark.svg">
  <img src="docs/design/app-icon-light.svg" width="96" alt="Windar icon">
</picture>

# Windar

**A calendar for Windows 11 that also lives on your desktop.**

Google Calendar, Outlook, iCloud, Todoist and GitHub together, in a full app and a widget that is always in view.

[![License: MIT](https://img.shields.io/badge/license-MIT-e5382b)](LICENSE)
![Windows 11](https://img.shields.io/badge/Windows-11-0078d4)
![Status: beta](https://img.shields.io/badge/status-beta-f4b740)

[Install](#install) · [Features](#features) · [Connect your accounts](docs/connect-accounts.md) · [User guide](docs/user-guide.md)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cover-dark.webp">
  <img src="docs/images/cover-light.webp" alt="Windar's main window in Week view, with the desktop widget beside it">
</picture>

## Install

1. Download `Windar-Setup-<version>.exe` from the
   [Releases](https://github.com/andreadv2000/windar/releases) page and run it. It installs for your user only and does not ask for administrator rights.
2. The installer is not signed yet, so Windows may show "Windows protected your PC". If you got the file from
   this repository, choose **More info › Run anyway**.
3. Open the menu at the top left, choose **My calendars** and sign in to a service.

You need 64-bit Windows 11. To remove Windar, use Windows Settings › Apps.

## Features

- **Everything in one place.** Several accounts side by side, with events you can create, move and delete.
- **A real desktop widget.** It stays behind your windows and remains visible with Win+D.
- **A view for every need.** Day, 3 days, work week, week, month, year and agenda.
- **Write it in words.** "Lunch with Anna tomorrow at 1pm" becomes an event, in English or Italian.
- **Tasks beside events.** Todoist tasks with times, labels and subtasks: drag them onto a day to plan them.
- **Works offline.** Changes are kept and sent when the connection is back; undo and redo are there too.
- **Meetings.** Guests, free time, Google Meet links and a **Join the meeting** button.
- **Weather.** Choose a city and the main window shows the temperature, the next 7 days and a warning when rain
  or snow is likely as an event starts. It is off until you choose one.
- **At home in Windows.** Notifications, light and dark themes, snap layouts, global shortcuts and full
  keyboard use. In English and Italian.

<table>
  <tr>
    <td width="66%"><img src="docs/images/month.webp" alt="Month view, with events and tasks in the colors of their calendars"></td>
    <td width="34%"><img src="docs/images/widget.webp" alt="The desktop widget: a small calendar above the agenda"></td>
  </tr>
  <tr>
    <td align="center">Month view</td>
    <td align="center">Desktop widget</td>
  </tr>
</table>

<p align="center">
  <img src="docs/images/quick-entry.webp" width="420" alt="New event form: a sentence is read as a title, a date and a time"><br>
  Type a sentence, press Enter
</p>

## Supported services

| Service | What you can do | What you need |
|---|---|---|
| **Google Calendar** | Read and edit events, guests, Meet, attachments | Your Google account |
| **Outlook.com, Microsoft 365** (beta) | Read and edit events, guests | Your Microsoft account |
| **Apple iCloud** (beta) | Read and edit events | An app-specific password |
| **Todoist** | Read and edit tasks | Your Todoist account |
| **GitHub** (beta) | See milestones, releases and reviews asked of you, read only | Your GitHub account |
| **Moodle and any iCal link** | Read only | The calendar's link |

[Connect your accounts](docs/connect-accounts.md) has the steps for each. Outlook and GitHub
have had little testing with real accounts so far; iCloud has been tested with a simulated service only.

## Privacy

The full text is in the [privacy policy](PRIVACY.md). Windar has no server, no account of its own, no ads and no usage tracking. It talks directly to:

- **the services you connect**, to read and change your calendars and tasks (GitHub: only to read, and only
  the repositories you choose);
- **OpenStreetMap**, with the text you typed, only when you search for a place;
- **Open-Meteo**, only if you use the weather, with the city name as you type it, the app's language, the
  city's coordinates and your time zone, never your events;
- **Anthropic**, with a photo you chose, only if you use the optional photo scan with your own API key.

Sign-ins, passwords and private links are kept in Windows Credential Manager. The Google key file you choose,
the settings and a copy of your events for offline use are files in your Windows user folder, which Windar
does not encrypt.

## Known limits

- The weather comes from [Open-Meteo](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)),
  with cities from [GeoNames](https://www.geonames.org/). Open-Meteo's free service is for non-commercial use
  only: a commercial version of Windar needs a paid plan.
- The installer is not signed and Windar does not update itself yet.
- Google has not verified Windar yet: it shows a warning when you sign in and accepts 100 new users at most. After
  that you need [a key of your own](docs/connect-accounts.md#google-calendar).
- A work or school account may need the approval of its administrator.
- HEIC photos must be saved as JPG before a photo scan.
- iCloud guests cannot be changed, and files can be attached to Google events only.

## Help and development

- **Using Windar:** the [user guide](docs/user-guide.md) has every feature, shortcut and setting.
- **Something does not work:** [open an issue](https://github.com/andreadv2000/windar/issues). The log is
  `%LOCALAPPDATA%\WinCalendarWidget\Logs\wincal.log`. Windar hides codes, keys, email addresses and private
  links in it, but read it before you attach it.
- **Building or changing it:** see [development](docs/development.md). Windar is made with Python, pywebview,
  Svelte and TypeScript.

## License

[MIT](LICENSE) © 2026 Andrea Di Vincenzo. The libraries inside the installer keep their own licenses, listed
in `THIRD-PARTY-LICENSES.txt` in the program folder.

Windar is an independent project, not affiliated with or endorsed by Google, Microsoft, Apple, Doist, GitHub,
Moodle or Anthropic. Their names and logos belong to their owners.
