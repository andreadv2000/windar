# Connect your accounts

Open the menu at the top left, choose **My calendars** and pick a service. Its guide takes you through the
steps, with links to the right pages. This page has the same steps, with more background.

![My calendars, with a guide for each service](images/services.webp)

- [Signing in with one click](#signing-in-with-one-click)
- [Google Calendar](#google-calendar)
- [Outlook.com and Microsoft 365](#outlookcom-and-microsoft-365)
- [Apple iCloud](#apple-icloud)
- [Todoist](#todoist)
- [GitHub](#github)
- [Calendar links (iCal): Moodle, timetables and others](#calendar-links-ical-moodle-timetables-and-others)
- [More than one account](#more-than-one-account)
- [Photo scan with Claude (optional)](#photo-scan-with-claude-optional)

## Signing in with one click

If your copy of Windar has its own key for the service, the guide is a single button: press **Sign in with
Google**, **Microsoft**, **Todoist** or **GitHub** and approve in the browser. The link under the button (such as
**Use a key of your own**) opens the steps below. The released installer has these keys. Copies without them,
such as those built from the source, show only the steps.

- Google has not verified Windar yet, so it shows "Google hasn't verified this app": press **Advanced** and then the
  link to Windar. It accepts 100 new users at most; after that, use a key of your own.
- An account keeps the key it was connected with. To change it, disconnect the account and connect it again.
- For Google, leave ticked the permissions for your events and for the list of your calendars: without them
  Windar does not connect the account. Without the other two you cannot attach files or see when guests are busy.
- For GitHub, press **Sign in with GitHub**, copy the code that appears and type it on GitHub's page. Then, in **My
  calendars**, press **Choose repositories on GitHub** and pick those Windar can read. The link under the button is
  **Use an access token**. To take the access back, remove Windar on GitHub under Settings > Applications.
- For Todoist, allow full access: with read-only access Windar does not connect the account.
- When the first Google account moves to Windar's key, your key file is kept as `client_secret-unused.json`.

## Google Calendar

With a key of your own, you need an OAuth client once (free). For your own account, Google's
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

> **Beta.** This connection has had little testing with real accounts so far.

The **Outlook.com** guide takes you through it. With a key of your own, Microsoft wants an app registered by you: in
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

With an API token of your own, copy it from Todoist > Settings > Integrations > Developer, paste it at the end of the
**Todoist** guide and press **Connect**. You can also run `uv run wincal --connect-todoist`.

## GitHub

Windar only reads from GitHub. With an access token of your own, use a fine-grained one:

1. On GitHub open [a new fine-grained token](https://github.com/settings/personal-access-tokens/new). Give it
   a name and an expiration.
2. Under **Repository access** choose all your repositories, or only some of them.
3. Under **Permissions** add **Pull requests** (for milestones and reviews) and **Contents** (for releases),
   both **Read-only**.
4. Press **Generate token**, copy it, paste it at the end of the **GitHub** guide and press **Connect**.

Then choose in **My calendars** what to show and turn on the repositories. They all start off, and nothing is
read from those that are off. Forks and archived repositories are not listed.

| What | Where it appears | At first |
|---|---|---|
| Open milestones with a due date | All day, on the due date | On |
| Open pull requests waiting for your review | Among the tasks without a date | On |
| Published releases (about the latest 1,000 of each repository) | All day, on the day they came out | Off |

- A token sees the repositories of one owner. For those of an organization choose it as **Resource owner**; it
  may have to approve the token. Windar keeps one token at a time.
- These tokens do not see the repositories of an organization you only work with as an outside collaborator.
- When the token expires, press **Use a new token** in **My calendars**: your repositories stay chosen. **Disconnect**
  removes the token, kept in Credential Manager, and the choice.

## Calendar links (iCal): Moodle, timetables and others

Their guides show where to find the calendar's iCal link (`https://…` or `webcal://…`) and end by pasting
it, with a name and a color. Any other iCal link works too, e.g. a university timetable or the "Secret
address in iCal format" of a Google calendar. These calendars are read-only. The link is kept in
Credential Manager, because it usually works like a password.

## More than one account

In **My calendars**, open a connected service and press **Add another account**. A "personal use" Google key
works only for the account that made it, so with keys of your own each Google account needs one. A calendar shared between two
Google accounts is shown once. An event cannot move to another account.

## Photo scan with Claude (optional)

The scan button in the **New event** form reads a photo (poster, ticket, screenshot, handwritten note) with
Claude Opus 5.6 and fills in the form as an event or a task; you check it and press **Add**. It takes JPG,
PNG and WebP files; save an iPhone's HEIC photo as JPG first. The first time it asks for an API key from
[Claude Console](https://platform.claude.com/settings/keys): it is paid by use (a few cents a photo) and
separate from a claude.ai plan. The key is kept in Credential Manager.

Each photo you choose is reduced, stripped of its metadata (GPS position included) and sent to Anthropic,
which keeps it for up to 30 days. If Opus declines a photo, the API retries it on another Claude model.
