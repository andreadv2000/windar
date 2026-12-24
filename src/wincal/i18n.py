"""The language of what Windows shows for Windar: tray menu, notifications, jump list.

The pages have their own texts (frontend/src/lib/i18n), and translate the messages that come from here.
"""

from .config import AppConfig, Language
from .desktop.region import ui_language

_ITALIAN = {
    # Tray icon
    "Open Windar": "Apri Windar",
    "New event": "Nuovo evento",
    "New task": "Nuova attività",
    "Today": "Oggi",
    "Refresh": "Aggiorna",
    "Widget size": "Dimensione del widget",
    "Hide widget at screen edge": "Nascondi il widget al bordo dello schermo",
    "Start with Windows": "Avvia con Windows",
    "Open config folder": "Apri la cartella delle impostazioni",
    "Open logs": "Apri i log",
    "Quit": "Esci",
    "{keys} is already used by another program. Choose other keys in Windar's Settings.": (
        "{keys} è già usato da un altro programma. Scegli altri tasti nelle Impostazioni di Windar."
    ),
    # Notifications
    "1 hour": "1 ora",
    "{n} minutes": "{n} minuti",
    "Remind me in": "Ricordamelo tra",
    "Snooze": "Posticipa",
    "Dismiss": "Ignora",
    "Now": "Adesso",
    "Open": "Apri",
    "Due now": "Scade adesso",
    "Today, {time}": "Oggi, {time}",
    "Complete": "Completa",
    "All day": "Tutto il giorno",
    "In 1 minute": "Tra 1 minuto",
    "In {n} minutes": "Tra {n} minuti",
    "In 1 hour": "Tra 1 ora",
    "In {n} hours": "Tra {n} ore",
    "In 1 day": "Tra 1 giorno",
    "In {n} days": "Tra {n} giorni",
    # File dialogs
    "Photos": "Foto",
    "OAuth client file": "File client OAuth",
    "Calendar file": "File di calendario",
}


class _Current:
    language: Language = "en"


def set_language(config: AppConfig) -> bool:
    """Whether it is another one than before."""
    before = _Current.language
    _Current.language = ui_language() if config.language == "system" else config.language
    return _Current.language != before


def tr(text: str, **values: object) -> str:
    """`text` in the user's language, with `{name}` parts filled in."""
    found = _ITALIAN.get(text, text) if _Current.language == "it" else text
    return found.format(**values) if values else found
