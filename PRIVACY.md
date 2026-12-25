# Privacy policy

Effective from the release of Windar 0.2.0. Windar is a free desktop app published by Andrea Di Vincenzo.

**In short:** Windar has no server. Your calendars and tasks go directly between your PC and the services you
connect. The publisher of Windar receives none of your data, and there are no ads and no usage tracking.

## What Windar reads and why

You choose which services to connect. Windar uses their data only to show and change your calendar on your PC.

| Service | What Windar can access | What for |
|---|---|---|
| Google | Events; the list of your calendars; when guests are busy; the files Windar itself uploads to Drive | Show and change events, find a free time, attach files |
| Microsoft | Your profile (for the account's address) and your calendars | Show and change events |
| Apple iCloud | Your calendars, with an app-specific password | Show and change events |
| Todoist | Tasks, projects, sections and labels | Show and change tasks |
| GitHub | Milestones, releases and pull requests of the repositories you allow, read only | Show them in the calendar |
| Calendar links | The calendar behind the link, read only | Show its events |

## Google user data

Windar's use of information received from Google APIs adheres to the
[Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy),
including the Limited Use requirements. Google data is not sold, not used for advertising, not used to train AI
models and not read by the publisher of Windar.

## Other connections

Windar contacts these only when you use the feature:

- **OpenStreetMap (Nominatim):** the text you type, when you search for a place.
- **Open-Meteo:** the city you type, the app's language, the city's coordinates and your time zone, when you use
  the weather.
- **Anthropic:** a photo you choose, without its metadata such as the position, when you use the photo scan with
  your own API key.

Like any website, each service you use also sees your IP address. What it does with the data is covered by its own
privacy policy. Changing an event with guests can make its service send them an email.

## What stays on your PC

- **Windows Credential Manager:** sign-ins, passwords, API keys and private calendar links.
- **Your Windows user folder:** settings, a copy of events and tasks for offline use, the names of your accounts,
  and a log. These files are not encrypted by Windar. The log is written to leave out codes, keys, email addresses
  and private links; it is never sent anywhere.

## Removing your data

- **Disconnect a service** in **My calendars**: its sign-in is deleted from your PC.
- **Take the access back** on the service itself:
  [Google](https://myaccount.google.com/connections), [Microsoft](https://account.live.com/consent/Manage),
  [GitHub](https://github.com/settings/installations), or Todoist under Settings > Integrations.
- **Uninstalling keeps your data** for a later reinstall. To delete it, first disconnect every service, then
  uninstall Windar and delete the folders `%APPDATA%\WinCalendarWidget` and `%LOCALAPPDATA%\WinCalendarWidget`.

## Changes and questions

Changes to this page are visible in its history on GitHub. For questions,
[open an issue](https://github.com/andreadv2000/andreadv2000.github.io/issues), without personal details: issues are public.
