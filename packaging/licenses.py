"""Writes the licenses of everything inside dist/Windar next to it, and stops the build if one is missing.

Run by scripts/build.ps1 after PyInstaller: `uv run python packaging/licenses.py`. It looks at what is really
in the bundle, not at a list kept by hand, so a new library cannot slip in without its license.
"""

import json
import re
import shutil
import sys
from collections.abc import Iterable
from importlib.metadata import Distribution, distribution, packages_distributions
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "dist" / "Windar"
UI_PACKAGES = ROOT / "build" / "packaging" / "ui-packages.json"  # written by vite.config.ts
TEXTS = ROOT / "packaging" / "licenses"

# Licenses an MIT app can carry in its installer by adding their text.
PERMISSIVE = re.compile(
    r"\b(MIT|MIT-0|MIT-CMU|ISC|BSD|BSD-\d-Clause|Apache|Apache-2\.0|PSF|PSF-2\.0|Python Software Foundation"
    r"|MPL-2\.0|0BSD)\b"
)
COPYLEFT = re.compile(r"\b[AL]?GPL|General Public License", re.IGNORECASE)
# LGPL: allowed because packaging/hooks keeps them as plain files that people can replace.
REPLACEABLE = {
    "pystray": "https://github.com/moses-palmer/pystray",
    "recurring-ical-events": "https://github.com/PyCalendar/recurring-ical-events",
    "x-wr-timezone": "https://github.com/pycalendar/x-wr-timezone",
}
# They carry a GPL or LGPL text all the same, read and settled by hand: pillow's FreeType offers the FreeType
# license instead, and the parts of the others are not in the bundle, which LEFT_OUT makes sure of.
SETTLED = {"pillow", "pywin32", "setuptools"}
LEFT_OUT = {"adodbapi", "autocommand"}
_COPYLEFT_TITLE = re.compile(r"^\s*GNU (LESSER |AFFERO )?GENERAL PUBLIC LICENSE\s*$", re.MULTILINE)
# Their metadata names no license, or they ship no text of it: read and settled by hand.
DECLARED = {"clr-loader": "MIT"}
OWN_TEXTS = {"proxy-tools": "proxy_tools.txt"}
# Modules that importlib.metadata does not connect to their library.
OWNERS = {
    name: "pywin32"
    for name in (
        "commctrl",
        "pythonwin",
        "pywin",
        "pywin32_system32",
        "win32",
        "win32con",
        "win32evtlogutil",
        "win32timezone",
        "win32traceutil",
        "winerror",
    )
}
OURS = {"wincal", "ui", "base_library", "windar_main"}
# Libraries of Python itself and of Visual C++, covered by Python's license.
PYTHON_FILES = re.compile(
    r"(api-ms-win-.*|ucrtbase|vcruntime140(_1)?|python3\d*|libcrypto-3.*|libssl-3.*|libffi-\d+|sqlite3)\.dll$",
    re.IGNORECASE,
)
_LICENSE_FILE = re.compile(r"(licen[sc]e|copying|notice)", re.IGNORECASE)
RULE = "=" * 100


def normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def license_of(library: Distribution) -> str:
    """What the library says about itself."""
    name = normal(library.metadata["Name"])
    classifiers = [c for c in library.metadata.get_all("Classifier") or [] if c.startswith("License ::")]
    said = [
        library.metadata.get("License-Expression") or "",
        (library.metadata.get("License") or "").strip().split("\n")[0],
        *(c.split(" :: ")[-1] for c in classifiers),
    ]
    return DECLARED.get(name) or next((s for s in said if s), "")


def texts_of(library: Distribution) -> list[str]:
    if own := OWN_TEXTS.get(normal(library.metadata["Name"])):
        return [(TEXTS / own).read_text("utf-8")]
    found: dict[str, None] = {}  # the same text once
    for file in library.files or []:
        if _LICENSE_FILE.search(file.name) and file.suffix not in (".py", ".pyc"):
            found[Path(str(file.locate())).read_text("utf-8", "replace").strip()] = None
    return list(found)


def problem_with(name: str, license_name: str, texts: list[str]) -> str | None:
    """Why this library cannot go in the installer, or None."""
    if not texts:
        return f"{name}: no license text"
    if normal(name) in REPLACEABLE:
        return None
    if COPYLEFT.search(license_name) or any(re.search(r"^License:\s*A?GPL", t, re.MULTILINE) for t in texts):
        return f"{name}: it is, or contains, GPL code"
    if normal(name) not in SETTLED and any(_COPYLEFT_TITLE.search(t) for t in texts):
        return f"{name}: it comes with a GPL or LGPL text that has not been reviewed"
    if not PERMISSIVE.search(license_name):
        return f"{name}: license {license_name!r} has not been reviewed"
    return None


def bundled_names(bundle: Path) -> tuple[set[str], set[str]]:
    """Top-level names of the modules and folders, and the loose files that belong to no library."""
    archive = CArchiveReader(str(bundle / "Windar.exe"))
    modules = archive.open_embedded_archive(next(n for n in archive.toc if n.endswith(".pyz"))).toc
    names = {name.split(".")[0] for name in modules}
    names |= LEFT_OUT & {part for name in modules for part in name.split(".")}
    loose = set()
    for entry in (bundle / "_internal").iterdir():
        if entry.name.endswith(".dist-info"):
            continue
        if entry.suffix.lower() == ".dll":
            loose.add(entry.name)
        else:
            names.add(entry.name.split(".")[0])
    return names - OURS - set(sys.stdlib_module_names), loose


def libraries(names: Iterable[str]) -> tuple[list[Distribution], list[str]]:
    owners = packages_distributions()
    found: dict[str, Distribution] = {}
    problems = []
    for name in sorted(names):
        candidates = [OWNERS[name]] if name in OWNERS else owners.get(name, [])
        if not candidates:
            problems.append(f"{name}: it is in the bundle, but no installed library owns it")
        for candidate in candidates:
            found[normal(candidate)] = distribution(candidate)
    return [found[key] for key in sorted(found)], problems


def section(title: str, license_name: str, texts: list[str]) -> str:
    return "\n\n".join([f"{RULE}\n{title}\nLicense: {license_name}\n{RULE}", *(t.strip() for t in texts)])


def collect(bundle: Path) -> tuple[list[str], list[str]]:
    """The sections of the notices file, and what is wrong."""
    names, loose = bundled_names(bundle)
    found, problems = libraries(names)
    problems += [f"{name}: LGPL code that must stay out of the bundle" for name in sorted(names & LEFT_OUT)]
    problems += [f"{dll}: unknown library file" for dll in sorted(loose) if not PYTHON_FILES.match(dll)]
    python = (Path(sys.base_prefix) / "LICENSE.txt").read_text("utf-8", "replace")
    parts = (TEXTS / "python-parts.txt").read_text("utf-8")
    sections = [
        section(f"Python {sys.version.split()[0]}", "PSF-2.0", [python, parts]),
        section("Microsoft WebView2 SDK", "BSD-3-Clause", [(TEXTS / "webview2.txt").read_text("utf-8")]),
    ]
    for library in found:
        name, license_name, texts = library.metadata["Name"], license_of(library), texts_of(library)
        if problem := problem_with(name, license_name, texts):
            problems.append(problem)
        sections.append(section(f"{name} {library.version}", license_name, texts))
    for package in json.loads(UI_PACKAGES.read_text("utf-8")):
        if problem := problem_with(package["name"], package["license"], [t for t in [package["text"]] if t]):
            problems.append(problem)
        sections.append(
            section(
                f"{package['name']} {package['version']}",
                package["license"],
                [t for t in [package["text"]] if t],
            )
        )
    return sections, problems


def intro() -> str:
    links = "\n".join(f"  - {name} {distribution(name).version}: {url}" for name, url in REPLACEABLE.items())
    return f"""Windar contains the software listed here. Each part keeps its own license, printed below.

These libraries are under the GNU LGPL, version 3. This is their source code:
{links}
They are plain files in the _internal folder next to Windar.exe. To use your own version, replace the
folder or file of the same name and start Windar again. You may change them for your own use, and
reverse engineer Windar to debug such changes."""


def main() -> int:
    sections, problems = collect(BUNDLE)
    internal = BUNDLE / "_internal"
    for name in REPLACEABLE:
        module = name.replace("-", "_")
        if not (internal / module).is_dir() and not (internal / f"{module}.py").is_file():
            problems.append(f"{name}: it must be a plain file in the bundle (see packaging/hooks)")
    if problems:
        print("The installer would break a license:", *problems, sep="\n  - ", file=sys.stderr)
        return 1
    shutil.copyfile(ROOT / "LICENSE", BUNDLE / "LICENSE.txt")
    notices = "\n\n\n".join([intro(), *sections]) + "\n"
    (BUNDLE / "THIRD-PARTY-LICENSES.txt").write_text(notices, encoding="utf-8")
    print(f"Licenses of {len(sections)} parts written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
