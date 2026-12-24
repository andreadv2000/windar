# Connect your accounts

Open the menu at the top left, choose **My calendars** and pick a service. Its guide takes you through the
steps, with links to the right pages. This page has the same steps, with more background.

![My calendars, with a guide for each service](images/services.webp)

- [Google Calendar](#google-calendar)
- [Outlook.com and Microsoft 365](#outlookcom-and-microsoft-365)
- [Apple iCloud](#apple-icloud)
- [Todoist](#todoist)
- [Calendar links (iCal): Moodle, timetables and others](#calendar-links-ical-moodle-timetables-and-others)
- [More than one account](#more-than-one-account)
- [Photo scan with Claude (optional)](#photo-scan-with-claude-optional)

## Google Calendar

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

### Let other accounts use the same key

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

### What Windar asks for

Windar asks only for `calendar.events` (read and create events),
`calendar.calendarlist.readonly` (list your calendars and their colors), `calendar.freebusy` (see when the
guests of an event are busy) and `drive.file` (upload event attachments; it sees only the files it uploads
itself). If you connected before attachments existed, disconnect and sign in again to grant `drive.file`.

## Outlook.com and Microsoft 365

> **Beta.** This connection has been tested with a simulated service, not yet with real accounts.

The **Outlook.com** guide takes you through it. Microsoft wants an app registered by you: in
[App registrations](https://entra.microsoft.com), with a free Azure account, register one for "Any Entra ID
Tenant + Personal Microsoft accounts" and add the redirect address `http://localhost` under **Mobile and
desktop applications**. Paste its *Application (client) ID* into the guide and sign in in the browser.
Without an Azure account, use the read-only link below.

Outlook emails the guests about every change to a meeting. Windar cannot attach files there, move an event
to another calendar, or bring back a deleted meeting with guests.

## Apple iCloud

> **Beta.** This connection has been tested with a simulated service, not yet with real accounts.

Make an app-specific password at [account.apple.com](https://account.apple.com) (*Sign-In and Security* >
*App-Specific Passwords*) and give it to the **Apple iCloud** guide with your Apple Account address. It is
sent only to `icloud.com` and kept in Credential Manager. Windar cannot change the guests of an iCloud
event, attach files or move it to another calendar.

## Todoist

Copy your API token from Todoist > Settings > Integrations > Developer, paste it at the end of the
**Todoist** guide and press **Connect**. You can also run `uv run wincal --connect-todoist`.

## Calendar links (iCal): Moodle, timetables and others

Their guides show where to find the calendar's iCal link (`https://…` or `webcal://…`) and end by pasting
it, with a name and a color. Any other iCal link works too, e.g. a university timetable or the "Secret
address in iCal format" of a Google calendar. These calendars are read-only. The link is kept in
Credential Manager, because it usually works like a password.

## More than one account

In **My calendars**, open a connected service and press **Add another account**. A "personal use" Google key
works only for the account that made it, so each Google account needs its own. A calendar shared between two
Google accounts is shown once. An event cannot move to another account.

## Photo scan with Claude (optional)

The scan button in the **New event** form reads a photo (poster, ticket, screenshot, handwritten note) with
Claude Opus 5.6 and fills in the form as an event or a task; you check it and press **Add**. It takes JPG,
PNG and WebP files; save an iPhone's HEIC photo as JPG first. The first time it asks for an API key from
[Claude Console](https://platform.claude.com/settings/keys): it is paid by use (a few cents a photo) and
separate from a claude.ai plan. The key is kept in Credential Manager.

Each photo you choose is reduced, stripped of its metadata (GPS position included) and sent to Anthropic,
which keeps it for up to 30 days. If Opus declines a photo, the API retries it on another Claude model.
