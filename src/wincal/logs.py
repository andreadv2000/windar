"""The log file, without anything private: people attach it to bug reports.

Every line goes through `redact`, whoever wrote it (Windar, a library, a traceback). It is the safety net:
code should still not log what the user wrote.
"""

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlsplit

HIDDEN = "***"
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

# They write requests, sign-in codes, tokens or photos at INFO or DEBUG.
_TALKATIVE = (
    "google_auth_oauthlib",
    "requests_oauthlib",
    "oauthlib",
    "urllib3",
    "httpx",
    "httpcore",
    "anthropic",
    "httpx2",
)

# The path of these addresses says which call failed. Elsewhere it can be the secret of a private link.
_API_HOSTS = {"www.googleapis.com", "api.todoist.com", "graph.microsoft.com"}

_URL = re.compile(r"\b(?:https?|webcals?)://[^\s\"'<>]+", re.IGNORECASE)
_QUERY = re.compile(r"([?&][\w.%-]+=)[^&\s\"']+")
_EMAIL = re.compile(r"[\w.+-]+(?:@|%40)[\w-]+(?:\.[\w-]+)+", re.IGNORECASE)
_KEY = re.compile(
    r"\bya29\.[\w.-]+|\b1//[\w-]{10,}|\bGOCSPX-[\w-]+|\bsk-ant-[\w-]+|\bgh[a-z]_\w+|\bgithub_pat_\w+|\b[0-9a-f]{40}\b|\beyJ[\w-]+\.[\w.-]+"
)
_BEARER = re.compile(r"\b(Bearer|Basic) [\w.~+/=-]{8,}")
_FIELD = re.compile(
    r"([\"']?(?:access_token|refresh_token|id_token|client_secret|code|device_code|password|api_key)[\"']?"
    r"\s*[:=]\s*)([\"'])[^\"']*\2",
    re.IGNORECASE,
)
_INPUT = re.compile(r"input_value=.*(?=, input_type=)")  # pydantic quotes what it was given
_TITLE = re.compile(r"“[^”\n]*”")
# The last line of a traceback. These errors quote names of the code, others quote the user's data.
_ERROR = re.compile(
    r"^(?!(?:KeyError|AttributeError|TypeError|NameError|ImportError|ModuleNotFoundError|\w*OSError"
    r"|FileNotFoundError|PermissionError)\b)([\w.]*(?:Error|Exception|Invalid\w*): )(.*)$",
    re.MULTILINE,
)
_QUOTED = re.compile(r"'[^'\n]*'|\"[^\"\n]*\"")
_HOME = re.compile(re.escape(str(Path.home())).replace(r"\\", r"[\\/]+"), re.IGNORECASE)


def _short_url(match: re.Match[str]) -> str:
    try:
        parts = urlsplit(match[0])
        host = parts.hostname or HIDDEN
    except ValueError:
        return HIDDEN
    if host in _API_HOSTS:
        return f"{parts.scheme}://{host}{parts.path}" + (f"?{HIDDEN}" if parts.query else "")
    return f"{parts.scheme}://{host}" + (f"/{HIDDEN}" if parts.path.strip("/") or parts.query else "")


def redact(text: str) -> str:
    """`text` without codes, keys, email addresses, private links, titles and the user's folder name."""
    text = _URL.sub(_short_url, text)
    text = _QUERY.sub(rf"\g<1>{HIDDEN}", text)
    text = _FIELD.sub(rf"\g<1>\g<2>{HIDDEN}\g<2>", text)
    text = _BEARER.sub(rf"\g<1> {HIDDEN}", text)
    text = _KEY.sub(HIDDEN, text)
    text = _EMAIL.sub(HIDDEN, text)
    text = _INPUT.sub(f"input_value={HIDDEN}", text)
    text = _TITLE.sub(f"“{HIDDEN}”", text)
    text = _ERROR.sub(lambda m: m[1] + _QUOTED.sub(f"'{HIDDEN}'", m[2]), text)
    return _HOME.sub("~", text)


class SafeFormatter(logging.Formatter):
    """Redacts the finished text, so that arguments and tracebacks are covered too."""

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def setup(folder: Path, *, debug: bool) -> None:
    file = RotatingFileHandler(folder / "wincal.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handlers: list[logging.Handler] = [file]
    if sys.stderr is not None:  # the installed Windar.exe has no console
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(SafeFormatter(FORMAT))
    logging.basicConfig(level=logging.INFO, handlers=handlers)
    if debug:
        logging.getLogger("wincal").setLevel(logging.DEBUG)  # only our own logger: libraries stay at INFO
    for name in _TALKATIVE:
        logging.getLogger(name).setLevel(logging.WARNING)
