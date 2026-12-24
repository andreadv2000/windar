import base64
import io
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest
from anthropic import Anthropic, DefaultHttpxClient
from PIL import Image

from wincal.services.errors import AuthRequired, ServiceError, ServiceUnavailable
from wincal.services.photo import MAX_EDGE, MODEL, PhotoReader, prepare_photo, preview
from wincal.services.secrets import CLAUDE_API_KEY, MemoryStore

NOW = datetime(2026, 12, 22, 10, 30)
ANSWER: dict[str, Any] = {
    "found": True,
    "kind": "event",
    "title": "Jazz Night",
    "location": "Blue Room, Sampletown",
    "all_day": False,
    "start_date": "2027-01-15",
    "start_time": "20:00",
    "end_date": None,
    "end_time": None,
    "recurrence": None,
    "notes": "Tickets 12 EUR",
    "more_items": False,
}

Handler = Callable[[httpx2.Request], httpx2.Response]


def reply(answer: object, stop_reason: str = "end_turn") -> httpx2.Response:
    text = answer if isinstance(answer, str) else json.dumps(answer)
    return httpx2.Response(
        200,
        json={
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": MODEL,
            "content": [{"type": "text", "text": text}],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        },
    )


def failure(status: int, message: str = "no") -> httpx2.Response:
    return httpx2.Response(status, json={"type": "error", "error": {"type": "x", "message": message}})


def reader(handler: Handler, key: str | None = "sk-test") -> tuple[PhotoReader, MemoryStore]:
    store = MemoryStore({CLAUDE_API_KEY: key} if key else {})

    def client(api_key: str) -> Anthropic:
        http = DefaultHttpxClient(transport=httpx2.MockTransport(handler))
        return Anthropic(api_key=api_key, max_retries=0, http_client=http)

    return PhotoReader(store, client), store


@pytest.fixture
def photo(tmp_path: Path) -> Path:
    path = tmp_path / "poster.png"
    Image.new("RGB", (300, 200), "red").save(path)
    return path


def test_photo_is_upright_smaller_and_without_metadata(tmp_path: Path) -> None:
    path = tmp_path / "phone.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # turned on its side
    exif[0x010F] = "SecretPhone"
    exif.get_ifd(0x8825)[1] = "N"  # GPS
    Image.new("RGB", (4000, 3000), "blue").save(path, exif=exif, comment=b"SecretComment")
    data = prepare_photo(path)
    sent = Image.open(io.BytesIO(data))
    assert sent.format == "JPEG"
    assert sent.size == (1500, MAX_EDGE)
    assert not sent.getexif()
    assert b"Secret" not in data


def test_transparent_areas_become_white(tmp_path: Path) -> None:
    path = tmp_path / "shot.png"
    Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(path)
    assert Image.open(io.BytesIO(prepare_photo(path))).getpixel((25, 25)) == (255, 255, 255)


def test_the_preview_is_a_small_jpeg(photo: Path) -> None:
    assert preview(photo).startswith("data:image/jpeg;base64,")


@pytest.mark.parametrize("name", ["iphone.heic", "IPHONE.HEIF", "renamed.jpg"])
def test_heic_photos_say_what_to_do(tmp_path: Path, name: str) -> None:
    path = tmp_path / name
    path.write_bytes(b"\0\0\0\x18ftypheic" + bytes(20))
    with pytest.raises(ServiceError, match="as JPG"):
        preview(path)


def test_other_files_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "fake.jpg"
    path.write_text("not a photo")
    with pytest.raises(ServiceError, match="cannot open"):
        prepare_photo(path)
    with pytest.raises(ServiceError, match="cannot open"):
        prepare_photo(tmp_path / "gone.jpg")


def test_reads_an_event(photo: Path) -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return reply(ANSWER)

    reading = reader(handler)[0].read(photo, NOW)
    assert reading.title == "Jazz Night"
    assert (reading.start_date, reading.start_time, reading.end_time) == ("2027-01-15", "20:00", None)

    body = json.loads(requests[0].content)
    assert requests[0].headers["authorization"] == "Bearer sk-test"
    assert body["model"] == "claude-opus-5-6"
    assert body["fallbacks"] == "default"
    assert body["output_config"]["format"]["schema"]["additionalProperties"] is False
    image, text = body["messages"][0]["content"]
    assert base64.b64decode(image["source"]["data"]) == prepare_photo(photo)
    assert "2026-12-22, a Tuesday" in text["text"]


def test_unreadable_dates_and_times_are_left_out(photo: Path) -> None:
    odd = ANSWER | {"start_date": "2027-02-30", "start_time": "8pm", "end_time": "25:00", "end_date": "soon"}
    reading = reader(lambda _: reply(odd))[0].read(photo, NOW)
    assert (reading.start_date, reading.start_time, reading.end_date, reading.end_time) == (None,) * 4


def test_long_text_is_cut_to_what_the_form_takes(photo: Path) -> None:
    long = ANSWER | {"title": "a\n" * 900, "location": "b" * 5000, "notes": "c" * 9000}
    reading = reader(lambda _: reply(long))[0].read(photo, NOW)
    assert len(reading.title) <= 500
    assert "\n" not in reading.title
    assert len(reading.location or "") == 1024
    assert len(reading.notes or "") == 6000


@pytest.mark.parametrize("answer", [ANSWER | {"found": False}, ANSWER | {"title": "  "}])
def test_nothing_found(photo: Path, answer: dict[str, Any]) -> None:
    with pytest.raises(ServiceError, match="No event or task"):
        reader(lambda _: reply(answer))[0].read(photo, NOW)


@pytest.mark.parametrize(
    "response",
    [
        reply(ANSWER, "refusal"),
        reply(ANSWER, "schema_enforcement_failed"),
        reply('{"found": tr', "max_tokens"),
        reply("{}"),
        reply("oops"),
    ],
)
def test_unusable_answers(photo: Path, response: httpx2.Response) -> None:
    with pytest.raises(ServiceError, match="could not read this photo"):
        reader(lambda _: response)[0].read(photo, NOW)


@pytest.mark.parametrize(
    ("response", "error", "message"),
    [
        (failure(401), AuthRequired, "API key"),
        (failure(403), ServiceError, "cannot use"),
        (failure(400, "Your credit balance is too low"), ServiceError, "no credit"),
        (failure(400), ServiceError, "could not read"),
        (failure(429), ServiceUnavailable, "too many"),
        (failure(529), ServiceUnavailable, "not available"),
    ],
)
def test_service_errors(
    photo: Path, response: httpx2.Response, error: type[ServiceError], message: str
) -> None:
    with pytest.raises(error, match=message):
        reader(lambda _: response)[0].read(photo, NOW)


def test_offline(photo: Path) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no network", request=request)

    with pytest.raises(ServiceUnavailable, match="connection"):
        reader(handler)[0].read(photo, NOW)


def test_needs_a_key(photo: Path) -> None:
    with pytest.raises(AuthRequired):
        reader(lambda _: reply(ANSWER), key=None)[0].read(photo, NOW)


def test_connect_keeps_only_keys_that_work() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == f"/v1/models/{MODEL}"
        if request.headers["authorization"] != "Bearer sk-good":
            return failure(401)
        model = {"id": MODEL, "type": "model", "display_name": "x", "created_at": "2026-01-01T00:00:00Z"}
        return httpx2.Response(200, json=model)

    photos, store = reader(handler, key=None)
    for bad in ("sk-bad", "", "chiave è", "a b\nc"):
        with pytest.raises(ServiceError):
            photos.connect(bad)
    assert not photos.connected()
    photos.connect("  sk-good \n")
    assert store.get(CLAUDE_API_KEY) == "sk-good"
    photos.disconnect()
    assert not photos.connected()
