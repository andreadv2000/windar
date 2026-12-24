import importlib.util
from email.message import Message
from importlib.metadata import distribution
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("windar_licenses", ROOT / "packaging" / "licenses.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


licenses = _load()


@pytest.mark.parametrize(
    ("name", "license_name", "texts", "problem"),
    [
        ("fine", "MIT", ["Permission is granted"], None),
        ("fine", "Apache-2.0 OR BSD-3-Clause", ["text"], None),
        ("pystray", "LGPLv3", ["text"], None),
        ("silent", "MIT", [], "no license text"),
        ("strict", "GPL-3.0-only", ["text"], "GPL code"),
        ("weak", "LGPL-3.0-or-later", ["text"], "GPL code"),
        ("hidden", "BSD-3-Clause", ["Name: codec\nLicense: GPLv2\nFiles: codec.dll"], "GPL code"),
        (
            "mixed",
            "MIT",
            ["text", "  GNU LESSER GENERAL PUBLIC LICENSE\n  Version 3"],
            "has not been reviewed",
        ),
        ("odd", "Proprietary", ["text"], "has not been reviewed"),
        ("unknown", "", ["text"], "has not been reviewed"),
    ],
)
def test_what_may_go_in_the_installer(
    name: str, license_name: str, texts: list[str], problem: str | None
) -> None:
    found = licenses.problem_with(name, license_name, texts)
    assert found is None if problem is None else problem in found


def test_a_module_without_a_library_is_a_problem() -> None:
    found, problems = licenses.libraries({"httpx", "win32con", "nobody_owns_this"})
    assert [library.metadata["Name"] for library in found] == ["httpx", "pywin32"]
    assert len(problems) == 1
    assert "nobody_owns_this" in problems[0]


def test_the_replaceable_libraries_have_a_hook_and_their_texts() -> None:
    for name in licenses.REPLACEABLE:
        library = distribution(name)
        assert isinstance(library.metadata, Message)
        assert "LGPL" in licenses.license_of(library)
        assert (ROOT / "packaging" / "hooks" / f"hook-{name.replace('-', '_')}.py").is_file()
        assert name in licenses.intro()
    gpl = "\n".join(licenses.texts_of(distribution("pystray")))
    assert "GNU GENERAL PUBLIC LICENSE" in gpl  # the LGPL is an addition to it: both must be there
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in gpl


def test_windar_itself_is_mit() -> None:
    text = (ROOT / "LICENSE").read_text("utf-8")
    assert text.startswith("MIT License")
    assert "Andrea Di Vincenzo" in text
