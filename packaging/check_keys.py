"""Says whether this build signs in with one click, before scripts/build.ps1 starts the long part.

`--public`: stop unless Windar's public keys for every service are there.
"""

import sys

from wincal.services.app_keys import APP_KEYS_FILE, AppKeys, read_app_keys


def problem(keys: AppKeys) -> str | None:
    """Why these keys are not for a public build."""
    if not (keys.google and keys.microsoft and keys.todoist and keys.github):
        return "a public build needs Windar's keys for Google, Microsoft, Todoist and GitHub"
    if keys.test:
        return "these are the test keys"
    return None


def main(arguments: list[str]) -> int:
    try:
        keys = read_app_keys()
    except FileNotFoundError:
        keys = AppKeys()
    except (OSError, ValueError) as exc:
        print(exc)
        return 1
    services = {
        "Google": keys.google,
        "Microsoft": keys.microsoft,
        "Todoist": keys.todoist,
        "GitHub": keys.github,
    }
    for name, there in services.items():
        print(f"{name}: {'one-click sign-in' if there else 'only with a key of your own'}")
    if keys.test:
        print("With the test keys")
    wrong = problem(keys) if "--public" in arguments else None
    if wrong:
        print(f"{APP_KEYS_FILE}: {wrong}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
