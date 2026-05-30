#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import socket
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from sage_retrieval import box_access_token


UPLOAD_URL = "https://upload.box.com/api/2.0/files/content"


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload cleaned Sage txt chunks to a Box folder.")
    parser.add_argument("directory", type=Path, help="Directory containing .txt chunks.")
    parser.add_argument("--folder-id", default=os.environ.get("BOX_FOLDER_ID"), help="Destination Box folder ID.")
    parser.add_argument("--limit", type=int, default=0, help="Optional max files to upload for smoke tests.")
    parser.add_argument("--start-after", help="Resume after this filename in sorted upload order.")
    parser.add_argument("--retries", type=int, default=4, help="Retries for transient upload failures.")
    parser.add_argument(
        "--on-conflict",
        choices=("skip", "fail"),
        default="skip",
        help="What to do when a file with the same name already exists in Box.",
    )
    args = parser.parse_args()

    required = ["BOX_ACCESS_TOKEN", "BOX_SECRET"]
    if os.environ.get("BOX_SUBJECT_TYPE") == "user":
        required.append("BOX_SUBJECT_ID")
    else:
        required.append("BOX_ENTERPRISE_ID")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        print(f"Set {', '.join(missing)} before uploading.", file=sys.stderr)
        return 2
    if not args.folder_id:
        print("Set BOX_FOLDER_ID or pass --folder-id.", file=sys.stderr)
        return 2

    token = box_access_token()

    files = sorted(args.directory.glob("*.txt"))
    if args.start_after:
        files = [path for path in files if path.name > args.start_after]
    if args.limit:
        files = files[: args.limit]

    for index, path in enumerate(files, start=1):
        started = time.perf_counter()
        response = upload_file_with_retries(token, args.folder_id, path, args.on_conflict, args.retries)
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        if response.get("skipped"):
            print(f"{index}/{len(files)} skipped existing {path.name} in {elapsed_ms}ms", flush=True)
            continue
        entry = (response.get("entries") or [{}])[0]
        print(f"{index}/{len(files)} uploaded {path.name} -> {entry.get('id')} in {elapsed_ms}ms", flush=True)

    return 0


def upload_file_with_retries(
    token: str,
    folder_id: str,
    path: Path,
    on_conflict: str,
    retries: int,
) -> dict:
    for attempt in range(retries + 1):
        try:
            return upload_file(token, folder_id, path, on_conflict)
        except TransientUploadError as exc:
            if attempt >= retries:
                raise
            delay = min(2**attempt, 16)
            print(f"retrying {path.name} after transient error: {exc}; sleeping {delay}s", flush=True)
            time.sleep(delay)
    raise RuntimeError("unreachable")


def upload_file(token: str, folder_id: str, path: Path, on_conflict: str) -> dict:
    boundary = f"----sage-{uuid.uuid4().hex}"
    attributes = json.dumps({"name": path.name, "parent": {"id": folder_id}})
    content_type = mimetypes.guess_type(path.name)[0] or "text/plain"
    body = multipart_body(
        boundary,
        [
            ("attributes", None, "application/json", attributes.encode("utf-8")),
            ("file", path.name, content_type, path.read_bytes()),
        ],
    )
    request = urllib.request.Request(
        UPLOAD_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        if exc.code == 409 and on_conflict == "skip":
            return {"skipped": True, "detail": detail}
        if exc.code in {429, 500, 502, 503, 504}:
            raise TransientUploadError(f"HTTP {exc.code} {detail}") from exc
        raise RuntimeError(f"Box upload failed for {path}: HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise TransientUploadError(str(exc.reason)) from exc
    except (ConnectionError, TimeoutError, socket.timeout) as exc:
        raise TransientUploadError(str(exc)) from exc


def multipart_body(boundary: str, parts: list[tuple[str, str | None, str, bytes]]) -> bytes:
    chunks: list[bytes] = []
    for name, filename, content_type, data in parts:
        disposition = f'form-data; name="{name}"'
        if filename:
            disposition += f'; filename="{filename}"'
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f"Content-Disposition: {disposition}\r\n".encode("utf-8"))
        chunks.append(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
        chunks.append(data)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks)


class TransientUploadError(RuntimeError):
    pass


if __name__ == "__main__":
    raise SystemExit(main())
