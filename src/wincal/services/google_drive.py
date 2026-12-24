"""Google Drive API v3: upload a local file so a calendar event can attach it.

Uses the drive.file scope: the widget sees only the files it uploaded itself.
"""

import mimetypes
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from .errors import AuthRequired, ServiceError
from .http import TIMEOUT, json_body, send

UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
MAX_BYTES = 25 * 1024 * 1024
_UPLOAD_TIMEOUT = httpx.Timeout(120.0, connect=5.0)


class GoogleDriveClient:
    def __init__(self, token: Callable[[], str], http: httpx.Client | None = None) -> None:
        self._token = token
        self._http = http or httpx.Client(timeout=TIMEOUT)

    def close_connection(self) -> None:
        self._http.close()

    def upload(self, path: Path) -> dict[str, Any]:
        """Upload a file (resumable protocol, one chunk). Returns the event attachment for it:
        {fileUrl, title, mimeType, fileId}."""
        size = path.stat().st_size
        if size > MAX_BYTES:
            raise ServiceError(f"{path.name} is larger than {MAX_BYTES // (1024 * 1024)} MB")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        headers = {"Authorization": f"Bearer {self._token()}"}
        try:
            start = send(
                self._http,
                "POST",
                UPLOAD_URL,
                params={"uploadType": "resumable", "fields": "id,name,mimeType,webViewLink"},
                json={"name": path.name},
                headers={**headers, "X-Upload-Content-Type": mime, "X-Upload-Content-Length": str(size)},
            )
        except ServiceError as exc:
            if "403" in str(exc):  # a sign-in from before attachments existed lacks the Drive scope
                raise AuthRequired("Reconnect Google Calendar to allow attachments") from exc
            raise
        session = start.headers.get("Location")
        if not session:
            raise ServiceError("Google Drive did not start the upload")
        body = json_body(
            send(
                self._http,
                "PUT",
                session,
                content=path.read_bytes(),
                headers={**headers, "Content-Type": mime},
                timeout=_UPLOAD_TIMEOUT,
            )
        )
        return {
            "fileUrl": body["webViewLink"],
            "title": body.get("name", path.name),
            "mimeType": body.get("mimeType", mime),
            "fileId": body["id"],
        }
