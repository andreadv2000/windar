import type { HelpTopic, LinkService, ServiceId } from "./types";

/**
 * The services Windar can show and the step-by-step guide to connect each. Steps follow the services'
 * own help pages (the `help` topic of each guide); check them there when a service changes its site.
 */
export interface GuideStep {
  title: string;
  /** Where to click, in order. */
  path?: string[];
  text: string[];
  links?: { label: string; topic: HelpTopic }[];
  /** What is done in Windar at this step; steps without one are done on the service's site. */
  action?: "file" | "signin" | "token" | "link" | "microsoft" | "icloud";
}

export interface Trouble {
  problem: string;
  fix: string;
}

export interface Service {
  id: ServiceId;
  name: string;
  /** Heading of the guide. */
  heading: string;
  /** One line under the name when it is not connected. */
  kind: string;
  /** What disconnecting (or removing a link) does. */
  leaving: string;
  intro: string;
  need: string[];
  access: string[];
  trouble: Trouble[];
  help: { label: string; topic: HelpTopic };
  steps: GuideStep[];
}

export const LINK_COLORS = [
  { name: "Orange", value: "#ff9f0a" },
  { name: "Green", value: "#30d158" },
  { name: "Blue", value: "#0a84ff" },
  { name: "Purple", value: "#bf5af2" },
  { name: "Pink", value: "#ff375f" },
  { name: "Cyan", value: "#64d2ff" },
];

const PASTE_LINK: GuideStep = {
  title: "Paste the link into Windar",
  text: [
    "Give the calendar a name and a color. They are only used in Windar.",
    "Paste the link and press Add. Windar checks that it is a calendar before saving it.",
  ],
  action: "link",
};
const LINK_ACCESS = [
  "Read the events in this calendar.",
  "It cannot add, change or delete anything there.",
  "The link is kept in Windows Credential Manager.",
];
const NOT_A_CALENDAR: Trouble = {
  problem: "“Not a valid iCal calendar”",
  fix: "You copied the address of a web page. Go back and copy the link that serves the calendar itself, often ending in .ics.",
};

export const SERVICES: Record<ServiceId, Service> = {
  google: {
    id: "google",
    name: "Google Calendar",
    heading: "Connect Google Calendar",
    kind: "Read, add and edit events",
    leaving: "Disconnecting removes the sign-in from this PC. Your events stay in Google.",
    intro:
      "Google asks you to create your own free key once. Its “personal use” setup does most of it on one page.",
    need: [
      "The Google account whose calendar you want to see.",
      "About ten minutes, on this PC.",
      "No payment card is needed.",
    ],
    access: [
      "Read, create, change and delete events in your calendars.",
      "See the list of your calendars and their colors.",
      "Upload files you attach to an event. It cannot see your other Drive files.",
    ],
    trouble: [
      {
        problem: "client_user_mismatch",
        fix: "You signed in with another account. Use the one that created the project in step 1.",
      },
      {
        problem: "Windar asks you to sign in every 7 days",
        fix: "The project was made the older way, in “Testing”. It cannot be switched, so repeat this guide with a new personal project.",
      },
      {
        problem: "You closed the window before downloading",
        fix: "Open Clients in Google Cloud, create another Desktop app client and download its file.",
      },
    ],
    help: { label: "Google’s own instructions", topic: "google_help" },
    steps: [
      {
        title: "Open Google’s setup for personal use",
        text: [
          "Sign in with the account whose calendar you want. Only that account will be able to use this key.",
          "If this is your first time in Google Cloud, accept its terms of service.",
        ],
        links: [{ label: "Open personal setup", topic: "google_personal" }],
      },
      {
        title: "Create the project and the key",
        path: ["Create a new project", "Desktop app", "Agree to the policy", "Continue"],
        text: [
          "Keep the suggested project name, or type Windar.",
          "Application type must be Desktop app. Windar refuses the other types.",
          "Leave “Use this client for an AI-powered agent” unticked.",
        ],
      },
      {
        title: "Download the file",
        path: ["OAuth client created", "Download JSON"],
        text: [
          "Download it before closing the window: Google does not show it again.",
          "The file name starts with client_secret. Keep it private, like a password.",
        ],
        links: [{ label: "Lost it? Open Clients", topic: "google_clients" }],
      },
      {
        title: "Turn on Calendar and Drive",
        path: ["Check the project name", "Enable"],
        text: [
          "Open both pages and press Enable on each. If you see Manage instead, it is already on.",
          "At the top of the page, the selected project must be the one from step 2.",
          "Drive is used only for files you attach to events.",
        ],
        links: [
          { label: "Google Calendar API", topic: "google_calendar_api" },
          { label: "Google Drive API", topic: "google_drive_api" },
        ],
      },
      {
        title: "Give the file to Windar",
        text: [
          "Choose the file from step 3. It is usually in Downloads.",
          "Windar makes its own copy, so you can delete the downloaded one afterwards.",
        ],
        action: "file",
      },
      {
        title: "Sign in",
        text: [
          "Your browser opens. Pick the same account as in step 1.",
          "Leave every permission ticked, then press Continue.",
          "When the page says Windar is connected, close the tab and come back here.",
        ],
        action: "signin",
      },
    ],
  },
  todoist: {
    id: "todoist",
    name: "Todoist",
    heading: "Connect Todoist",
    kind: "Tasks and projects",
    leaving: "Disconnecting removes the token from this PC. Your tasks stay in Todoist.",
    intro: "Todoist gives you a personal code, called an API token. You copy it once and paste it here.",
    need: ["A Todoist account, free or paid.", "About two minutes."],
    access: [
      "Read your tasks, projects and sections.",
      "Add, edit, complete and delete tasks when you do it in Windar.",
      "The token is kept in Windows Credential Manager.",
    ],
    trouble: [
      {
        problem: "Windar does not accept the token",
        fix: "Copy it again with the Copy API token button, without extra spaces.",
      },
      {
        problem: "You shared the token by mistake",
        fix: "Press Issue a new API token. This also signs you out of Todoist on all your devices.",
      },
    ],
    help: { label: "Todoist’s own instructions", topic: "todoist_help" },
    steps: [
      {
        title: "Open the Developer page in Todoist",
        path: ["Your avatar", "Settings", "Integrations", "Developer"],
        text: [
          "The button goes straight there. Sign in if Todoist asks.",
          "By hand: your avatar is at the bottom left of the web app.",
        ],
        links: [{ label: "Open Todoist", topic: "todoist_token" }],
      },
      {
        title: "Copy the token",
        path: ["Developer", "Copy API token"],
        text: [
          "Press Copy API token. It is now on your clipboard.",
          "Treat it like a password: it gives full access to your tasks.",
        ],
      },
      {
        title: "Paste it into Windar",
        text: [
          "Click the field, press Ctrl+V, then Connect.",
          "Your projects appear in My calendars straight away.",
        ],
        action: "token",
      },
    ],
  },
  github: {
    id: "github",
    name: "GitHub",
    heading: "Connect GitHub",
    kind: "Milestones and reviews, read-only",
    leaving:
      "Disconnecting removes the token and the chosen repositories from this PC. Nothing changes on GitHub.",
    intro:
      "GitHub gives you a personal code, called an access token, that can only read. You make it once and paste it here.",
    need: ["A GitHub account.", "About three minutes."],
    access: [
      "Read the milestones, releases and pull requests of the repositories you choose.",
      "It cannot change anything on GitHub.",
      "The token is kept in Windows Credential Manager.",
    ],
    trouble: [
      {
        problem: "A repository is not in the list",
        fix: "A token sees the repositories of one owner: choose the organization as Resource owner to see its own. Forks and archived repositories are left out.",
      },
      {
        problem: "Windar asks for a new token",
        fix: "The old one has expired. Make another and paste it here: the repositories you chose stay.",
      },
      {
        problem: "You only work on it as an outside collaborator",
        fix: "GitHub does not let these tokens see an organization’s repositories you were invited to from outside.",
      },
    ],
    help: { label: "GitHub’s own instructions", topic: "github_help" },
    steps: [
      {
        title: "Open the page for a new token",
        path: ["Your picture", "Settings", "Developer settings", "Fine-grained tokens"],
        text: [
          "The button goes straight there. Sign in if GitHub asks.",
          "Write a name, such as Windar, and choose when the token expires.",
        ],
        links: [{ label: "Open GitHub", topic: "github_token" }],
      },
      {
        title: "Choose what it can read",
        path: ["Repository access", "Permissions", "Generate token"],
        text: [
          "Under Repository access choose All repositories, or only some of them.",
          "Under Permissions add Pull requests, for milestones and reviews, and Contents, for releases. Leave both on Read-only.",
          "Press Generate token and copy it: GitHub shows it only once.",
        ],
      },
      {
        title: "Paste the token into Windar",
        text: [
          "Click the field, press Ctrl+V, then Connect.",
          "Then turn on the repositories you want to see. They all start off.",
        ],
        action: "token",
      },
    ],
  },
  outlook: {
    id: "outlook",
    name: "Outlook.com",
    heading: "Connect Outlook.com",
    kind: "Read-only, from a link",
    leaving: "Removing deletes the link from this PC. To close the link itself, unpublish it in Outlook.",
    intro: "Outlook can publish a calendar as a link. Windar reads it, but cannot change your events.",
    need: [
      "An @outlook, @hotmail, @live or @msn account.",
      "Anyone who has the link can read that calendar, so keep it to yourself.",
      "About three minutes.",
    ],
    access: LINK_ACCESS,
    trouble: [
      { problem: "“Not a valid iCal calendar”", fix: "You copied the HTML link. Copy the ICS one." },
      {
        problem: "Publishing is missing",
        fix: "On work and school accounts the administrator can turn it off.",
      },
      {
        problem: "New events arrive late",
        fix: "Windar checks every few minutes, but Outlook decides how often the link is updated.",
      },
    ],
    help: { label: "Microsoft’s own instructions", topic: "outlook_help" },
    steps: [
      {
        title: "Open your Outlook calendar",
        text: ["Sign in with your Microsoft account. The steps below are for Outlook in the browser."],
        links: [
          { label: "Open Outlook calendar", topic: "outlook_calendar" },
          { label: "Work or school account", topic: "outlook_work" },
        ],
      },
      {
        title: "Go to Shared calendars",
        path: ["Settings", "Calendar", "Shared calendars"],
        text: ["Settings is the gear at the top right.", "Scroll to “Publish a calendar”."],
      },
      {
        title: "Publish the calendar",
        path: ["Choose a calendar", "Choose the details", "Publish"],
        text: ["Choose to share all details. With less, Windar shows only when you are busy."],
      },
      {
        title: "Copy the ICS link",
        path: ["ICS link", "Copy link"],
        text: ["Outlook shows two links, HTML and ICS. Copy the ICS one."],
      },
      PASTE_LINK,
    ],
  },
  icloud: {
    id: "icloud",
    name: "Apple iCloud",
    heading: "Connect Apple iCloud",
    kind: "Read-only, from a link",
    leaving:
      "Removing deletes the link from this PC. To close the link itself, turn off Public Calendar in iCloud.",
    intro: "iCloud can share a calendar with a public link. Windar reads it, but cannot change your events.",
    need: [
      "An Apple Account with iCloud Calendar turned on.",
      "A calendar you own: you cannot publish one shared with you.",
      "Anyone who has the link can read that calendar.",
    ],
    access: LINK_ACCESS,
    trouble: [
      {
        problem: "The share icon is missing",
        fix: "Hold the pointer over the calendar’s name. It appears only for calendars you own.",
      },
      {
        problem: "You have several calendars",
        fix: "Each one has its own link. Repeat this guide for each.",
      },
      NOT_A_CALENDAR,
    ],
    help: { label: "Apple’s own instructions", topic: "icloud_help" },
    steps: [
      {
        title: "Open iCloud Calendar",
        text: ["Sign in with your Apple Account, on a computer or a tablet."],
        links: [{ label: "Open iCloud Calendar", topic: "icloud_calendar" }],
      },
      {
        title: "Open sharing for the calendar",
        path: ["Sidebar", "Point at the calendar", "Share icon"],
        text: ["Hold the pointer over the calendar’s name in the sidebar, then click the icon that appears."],
      },
      {
        title: "Make it public and copy the link",
        path: ["Public Calendar on", "Copy"],
        text: [
          "Turn on Public Calendar, then press Copy.",
          "The link starts with webcal://. Windar understands it.",
        ],
      },
      PASTE_LINK,
    ],
  },
  moodle: {
    id: "moodle",
    name: "Moodle",
    heading: "Connect Moodle",
    kind: "Read-only, from a link",
    leaving: "Removing deletes the link from this PC. Your Moodle calendar does not change.",
    intro: "Moodle can export your deadlines and course events as a link that stays up to date.",
    need: ["Your university or school Moodle login.", "About three minutes."],
    access: LINK_ACCESS,
    trouble: [
      {
        problem: "Old or distant events are missing",
        fix: "The link only holds the time range you chose. Make a new link with a wider one.",
      },
      {
        problem: "The link stopped working",
        fix: "It can stop when your Moodle password changes. Make a new one and add it again.",
      },
      NOT_A_CALENDAR,
    ],
    help: { label: "Moodle’s own instructions", topic: "moodle_help" },
    steps: [
      {
        title: "Open the calendar in your Moodle",
        path: ["Your Moodle", "Dashboard", "Calendar"],
        text: [
          "Every school has its own address, so open yours as you usually do and sign in.",
          "Click the month’s name to open the full calendar.",
        ],
      },
      {
        title: "Open the export page",
        path: ["Bottom of the calendar", "Export calendar"],
        text: ["On some versions the button is called “Import or export calendars”."],
      },
      {
        title: "Choose events and get the link",
        path: ["All events", "Widest time range", "Get calendar URL"],
        text: [
          "Choose All events to include your deadlines.",
          "Choose Get calendar URL, not Export: Export downloads a file that never updates. Older versions say Get URL address.",
          "Copy the whole link. It contains your personal access code.",
        ],
      },
      PASTE_LINK,
    ],
  },
  link: {
    id: "link",
    name: "Another calendar link",
    heading: "Connect a calendar link",
    kind: "Any iCal or .ics address",
    leaving: "Removing deletes the link from this PC. The original calendar does not change.",
    intro: "Timetables, sports clubs and most calendar apps offer an iCal link. Windar can read any of them.",
    need: [
      "A link that starts with https:// or webcal://.",
      "It may work like a password, so do not share it.",
    ],
    access: LINK_ACCESS,
    trouble: [
      NOT_A_CALENDAR,
      {
        problem: "The site only offers a download",
        fix: "A downloaded .ics file never updates. Look for Subscribe or Copy link instead.",
      },
    ],
    help: { label: "Google’s help on calendar addresses", topic: "ical_help" },
    steps: [
      {
        title: "Find the link",
        path: ["Subscribe", "iCal or .ics", "Copy link"],
        text: [
          "Look for words such as Subscribe, iCal, ICS or Add to calendar.",
          "Right-click the button and copy its address if there is no Copy.",
        ],
      },
      {
        title: "Only for a Google calendar",
        path: ["Settings", "Your calendar’s name", "Integrate calendar", "Secret address in iCal format"],
        text: [
          "This is a quick, read-only alternative to connecting Google.",
          "Skip this step for any other calendar.",
        ],
        links: [{ label: "Open Google Calendar settings", topic: "google_calendar_settings" }],
      },
      PASTE_LINK,
    ],
  },
};

/** To sign in to an account and change its events: Outlook and iCloud, which can also be read from a link,
 * and one more Google account. */
export const ACCOUNT_GUIDES: Partial<Record<ServiceId, Service>> = {
  google: {
    ...SERVICES.google,
    heading: "Add another Google account",
    intro:
      "A “personal use” key works only for the account that made it, so each Google account needs a key of its own.",
    need: ["The other Google account, and its password.", "About ten minutes, on this PC."],
    steps: SERVICES.google.steps.map((step, i) =>
      i === 0
        ? {
            ...step,
            text: [
              "On Google’s page, switch to the other account first: its picture is at the top right.",
              "Only the account that makes the key will be able to use it.",
            ],
          }
        : step.action === "signin"
          ? {
              ...step,
              text: [
                "Your browser opens. Pick the other account, the one of step 1.",
                "Leave every permission ticked, then press Continue.",
                "When the page says Windar is connected, close the tab and come back here.",
              ],
            }
          : step,
    ),
  },
  outlook: {
    id: "outlook",
    name: "Outlook.com",
    heading: "Sign in to Outlook",
    kind: "Read, add and edit events",
    leaving: "Disconnecting removes the sign-in from this PC. Your events stay in Outlook.",
    intro: "Microsoft asks you to register Windar once as an app of your own. It takes a free Azure account.",
    need: [
      "An Outlook.com or Microsoft 365 account.",
      "A free Azure account. Microsoft asks for a phone number and a payment card to check who you are.",
      "Without them, use the read-only link instead.",
    ],
    access: [
      "Read, create, change and delete events in your calendars.",
      "Read your email address, to name the account.",
      "Outlook emails the guests about every change to a meeting.",
      "It cannot read your mail.",
    ],
    trouble: [
      {
        problem: "“Need admin approval”",
        fix: "Your work or school decides which apps can sign in. Ask its administrator, or use the read-only link.",
      },
      {
        problem: "The redirect address is not valid",
        fix: "In step 3 the address must be exactly http://localhost, under Mobile and desktop applications.",
      },
      {
        problem: "unauthorized_client",
        fix: "The app was registered for other kinds of account. Register it again with the one in step 2.",
      },
    ],
    help: { label: "Microsoft’s own instructions", topic: "microsoft_help" },
    steps: [
      {
        title: "Open App registrations",
        text: [
          "Sign in with a Microsoft account that has Azure. It can be another one than your calendar’s.",
          "If the page says you have no access, create the free Azure account first.",
        ],
        links: [
          { label: "Open App registrations", topic: "microsoft_apps" },
          { label: "Create a free Azure account", topic: "microsoft_azure" },
        ],
      },
      {
        title: "Register the app",
        path: ["New registration", "Any Entra ID Tenant + Personal Microsoft accounts", "Register"],
        text: ["Name it Windar.", "Leave the redirect address empty for now."],
      },
      {
        title: "Let it sign in on this PC",
        path: ["Authentication", "Add Redirect URI", "Mobile and desktop applications", "Configure"],
        text: ["As the custom redirect address, write http://localhost and nothing else."],
      },
      {
        title: "Sign in",
        text: [
          "On the app’s Overview page, copy the Application (client) ID and paste it here.",
          "Your browser opens. Pick the account whose calendar you want and accept.",
          "When the page says Windar is connected, close the tab and come back here.",
        ],
        action: "microsoft",
      },
    ],
  },
  icloud: {
    id: "icloud",
    name: "Apple iCloud",
    heading: "Sign in to iCloud",
    kind: "Read, add and edit events",
    leaving:
      "Disconnecting removes the password from this PC. To end it for good, revoke it in your Apple Account.",
    intro: "Apple gives each app a password of its own, so Windar never sees the one of your Apple Account.",
    need: [
      "An Apple Account with iCloud Calendar turned on.",
      "Two-factor authentication on that account. Apple requires it.",
      "About three minutes.",
    ],
    access: [
      "Read, create, change and delete events in your calendars.",
      "Apple does not limit this password to the calendar. Windar uses it only for that.",
      "The password is kept in Windows Credential Manager.",
      "iCloud tells the guests about every change. To add or remove guests, use iCloud.com.",
    ],
    trouble: [
      {
        problem: "Apple does not accept the password",
        fix: "It must be the app-specific one, not the one of your Apple Account.",
      },
      {
        problem: "It stopped working",
        fix: "Changing the password of your Apple Account ends all app-specific ones. Make a new one, then disconnect and connect again.",
      },
    ],
    help: { label: "Apple’s own instructions", topic: "apple_passwords_help" },
    steps: [
      {
        title: "Open your Apple Account",
        text: ["Sign in with the account whose calendar you want."],
        links: [{ label: "Open Apple Account", topic: "apple_account" }],
      },
      {
        title: "Make a password for Windar",
        path: ["Sign-In and Security", "App-Specific Passwords", "Generate"],
        text: ["Name it Windar. Apple shows the password only once, so copy it now."],
      },
      {
        title: "Give it to Windar",
        text: ["Write the address of your Apple Account and paste the password you just made."],
        action: "icloud",
      },
    ],
  },
};

const BROWSER_CLOSED: Trouble = {
  problem: "You closed the browser before the end",
  fix: "Nothing has changed. Press the button again.",
};
const COME_BACK = "When the page says Windar is connected, close the tab and come back here.";

/** To sign in with Windar's own key, where it has one: one step, nothing to create. The headings are those of
 * the other guides. */
export const ONE_CLICK_GUIDES: Partial<Record<ServiceId, Service>> = {
  google: {
    ...SERVICES.google,
    intro: "You sign in on Google’s own page, in your browser. There is nothing to create or copy.",
    need: ["The Google account whose calendar you want to see."],
    trouble: [
      {
        problem: "“Google hasn’t verified this app”",
        fix: "Google shows this until it has finished checking Windar. To go on, press Advanced and then the link to Windar.",
      },
      {
        problem: "Google blocks the access",
        fix: "A work or school can decide which apps may sign in: ask its administrator. You can also use a key of your own.",
      },
      BROWSER_CLOSED,
    ],
    steps: [
      {
        title: "Sign in",
        text: [
          "Your browser opens. Pick the account whose calendar you want.",
          "Leave every permission ticked, then press Continue.",
          COME_BACK,
        ],
        action: "signin",
      },
    ],
  },
  outlook: {
    ...(ACCOUNT_GUIDES.outlook as Service),
    intro: "You sign in on Microsoft’s own page, in your browser. There is nothing to create or copy.",
    need: [
      "An Outlook.com or Microsoft 365 account.",
      "With a work or school account, its administrator may have to approve Windar first.",
    ],
    trouble: [
      {
        problem: "“Need admin approval”",
        fix: "Your work or school decides which apps can sign in. Ask its administrator, or use the read-only link.",
      },
      BROWSER_CLOSED,
    ],
    steps: [
      {
        title: "Sign in",
        text: ["Your browser opens. Pick the account whose calendar you want and accept.", COME_BACK],
        action: "microsoft",
      },
    ],
  },
  todoist: {
    ...SERVICES.todoist,
    intro: "You sign in on Todoist’s own page, in your browser. There is nothing to create or copy.",
    need: ["A Todoist account, free or paid."],
    access: [
      "Read your tasks, projects and sections.",
      "Add, edit, complete and delete tasks when you do it in Windar.",
      "The sign-in is kept in Windows Credential Manager.",
    ],
    trouble: [
      {
        problem: "Windar asks for full access",
        fix: "On Todoist’s page you chose read-only access. Sign in again and choose full access: Windar also changes and completes tasks.",
      },
      BROWSER_CLOSED,
    ],
    steps: [
      {
        title: "Sign in",
        text: ["Your browser opens. Sign in to Todoist if it asks, then allow full access.", COME_BACK],
        action: "signin",
      },
    ],
  },
  github: {
    ...SERVICES.github,
    intro: "You confirm a short code on GitHub’s own page, in your browser. There is no token to create.",
    need: ["A GitHub account."],
    access: [
      "Read the milestones, releases and pull requests of the repositories you choose.",
      "It cannot change anything on GitHub.",
      "The sign-in is kept in Windows Credential Manager.",
    ],
    trouble: [
      {
        problem: "A repository is not in the list",
        fix: "GitHub shows Windar only the repositories you allow. Press Choose repositories on GitHub to add it. Forks and archived repositories are left out.",
      },
      {
        problem: "The repositories of an organization",
        fix: "Its owners decide which apps can read them. GitHub sends them your request.",
      },
      {
        problem: "The code has expired",
        fix: "It lasts 15 minutes. Press the button again for a new one.",
      },
    ],
    steps: [
      {
        title: "Sign in",
        text: [
          "Windar shows a code. Copy it, type it on GitHub’s page and press Authorize.",
          "Come back here, then choose on GitHub which repositories Windar can read.",
        ],
        action: "signin",
      },
    ],
  },
};

/** Whether Windar's own key could connect it: not for a link. */
export function hasOneClick(id: ServiceId, account: boolean): boolean {
  return id in ONE_CLICK_GUIDES && (account || !isLinkService(id));
}

/** `oneClick`: with Windar's own key. */
export function guideOf(id: ServiceId, account: boolean, oneClick = false): Service {
  if (oneClick && hasOneClick(id, account)) return ONE_CLICK_GUIDES[id] as Service;
  return (account && ACCOUNT_GUIDES[id]) || SERVICES[id];
}

export const SERVICE_IDS = Object.keys(SERVICES) as ServiceId[];

export function isLinkService(id: ServiceId): id is LinkService {
  return id !== "google" && id !== "todoist" && id !== "github";
}
