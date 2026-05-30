from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


BOX_API_BASE = "https://api.box.com/2.0"
BOX_OAUTH_TOKEN_URL = "https://api.box.com/oauth2/token"
DEFAULT_LIMIT = 3
DEFAULT_DOWNLOAD_TOP_N = 1
MAX_RESULT_CHARS = 6500
TOKEN_REFRESH_SKEW_SECONDS = 60

_BOX_TOKEN_CACHE: dict[str, Any] = {}


class RetrievalError(RuntimeError):
    pass


@dataclass(frozen=True)
class RetrievalResult:
    query: str
    answer_context: str
    found: bool
    elapsed_ms: int
    search_ms: int
    download_ms: int
    files: list[dict[str, Any]]


def retrieve(query: str) -> RetrievalResult:
    started = time.perf_counter()
    clean_query = " ".join((query or "").split())
    if not clean_query:
        raise RetrievalError("Missing query.")

    token = box_access_token()
    folder_id = os.environ.get("BOX_FOLDER_ID")
    limit = int(os.environ.get("BOX_SEARCH_LIMIT", DEFAULT_LIMIT))
    download_top_n = int(os.environ.get("BOX_DOWNLOAD_TOP_N", DEFAULT_DOWNLOAD_TOP_N))

    search_query = _search_query_for(clean_query)
    effective_download_top_n = download_top_n if search_query == clean_query else max(download_top_n, 3)

    search_started = time.perf_counter()
    entries = _box_search(token, search_query, folder_id, limit)
    search_ms = _elapsed_ms(search_started)

    files: list[dict[str, Any]] = []
    content_parts: list[str] = []
    download_started = time.perf_counter()

    for entry in entries[:effective_download_top_n]:
        file_id = entry.get("id")
        if not file_id:
            continue
        text = _download_file_text(token, str(file_id))
        text = _single_line(text)
        if not text:
            continue

        name = str(entry.get("name") or "untitled")
        shared_link = entry.get("shared_link") or {}
        web_url = str(entry.get("web_url") or shared_link.get("url") or "")
        files.append(
            {
                "id": file_id,
                "name": name,
                "url": web_url,
                "size": entry.get("size"),
                "modified_at": entry.get("modified_at"),
            }
        )
        source = f"Source file: {name}."
        if web_url:
            source += f" Box URL: {web_url}."
        content_parts.append(f"{source} Content: {text}")

    download_ms = _elapsed_ms(download_started)
    elapsed_ms = _elapsed_ms(started)

    if not content_parts:
        return RetrievalResult(
            query=clean_query,
            answer_context="No matching Vapi corpus content was found.",
            found=False,
            elapsed_ms=elapsed_ms,
            search_ms=search_ms,
            download_ms=download_ms,
            files=[],
        )

    answer_context = " ".join(content_parts)
    answer_context = answer_context[:MAX_RESULT_CHARS]
    return RetrievalResult(
        query=clean_query,
        answer_context=answer_context,
        found=True,
        elapsed_ms=elapsed_ms,
        search_ms=search_ms,
        download_ms=download_ms,
        files=files,
    )


def result_for_vapi(query: str) -> str:
    try:
        result = retrieve(query)
    except Exception as exc:
        return _single_line(
            "I could not retrieve the Vapi corpus right now. "
            f"Retrieval error: {type(exc).__name__}: {exc}"
        )

    if not result.found:
        return (
            "No matching Vapi corpus content was found. Tell the caller you do not "
            "have that in the indexed corpus and suggest the Vapi docs or Vapi Discord."
        )

    timing = (
        f"Retrieval timing: total {result.elapsed_ms} ms, "
        f"search {result.search_ms} ms, download {result.download_ms} ms."
    )
    return _single_line(result.answer_context)


def _box_search(
    token: str,
    query: str,
    folder_id: str | None,
    limit: int,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "query": query,
        "type": "file",
        "file_extensions": "txt",
        "content_types": "name,description,file_content",
        "sort": "relevance",
        "limit": min(max(limit, 1), 10),
        "fields": "id,type,name,size,modified_at,web_url,shared_link,path_collection",
    }
    if folder_id:
        params["ancestor_folder_ids"] = folder_id

    url = f"{BOX_API_BASE}/search?{urllib.parse.urlencode(params)}"
    data = _request_json(url, token)
    return list(data.get("entries") or [])


def _search_query_for(query: str) -> str:
    normalized = _single_line(query).lower()
    asks_setup = bool(re.search(r"\b(set up|setup|create|build|start|get started|new)\b", normalized))
    asks_voice_agent = bool(re.search(r"\b(voice agent|voice assistant|assistant)\b", normalized))
    asks_vapi = "vapi" in normalized

    if asks_setup and asks_voice_agent and asks_vapi:
        return "create your first voice assistant phone"

    return query


def box_access_token() -> str:
    client_id = os.environ.get("BOX_CLIENT_ID") or _required_env("BOX_ACCESS_TOKEN")
    client_secret = os.environ.get("BOX_CLIENT_SECRET") or _required_env("BOX_SECRET")
    subject_type = os.environ.get("BOX_SUBJECT_TYPE", "enterprise")
    subject_id = _box_subject_id(subject_type)
    now = time.time()

    if (
        _BOX_TOKEN_CACHE.get("client_id") == client_id
        and _BOX_TOKEN_CACHE.get("subject_type") == subject_type
        and _BOX_TOKEN_CACHE.get("subject_id") == subject_id
        and float(_BOX_TOKEN_CACHE.get("expires_at") or 0) > now + TOKEN_REFRESH_SKEW_SECONDS
    ):
        return str(_BOX_TOKEN_CACHE["access_token"])

    body = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
            "box_subject_type": subject_type,
            "box_subject_id": subject_id,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        BOX_OAUTH_TOKEN_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RetrievalError(f"Box token request failed: HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise RetrievalError(f"Box token request failed: {exc.reason}") from exc

    access_token = data.get("access_token")
    if not access_token:
        raise RetrievalError("Box token response did not include access_token.")

    _BOX_TOKEN_CACHE.clear()
    _BOX_TOKEN_CACHE.update(
        {
            "client_id": client_id,
            "subject_type": subject_type,
            "subject_id": subject_id,
            "access_token": str(access_token),
            "expires_at": now + max(int(data.get("expires_in") or 0), TOKEN_REFRESH_SKEW_SECONDS),
        }
    )
    return str(access_token)


def _box_subject_id(subject_type: str) -> str:
    if subject_type == "user":
        return os.environ.get("BOX_USER_ID") or _required_env("BOX_SUBJECT_ID")
    if subject_type == "enterprise":
        return os.environ.get("BOX_SUBJECT_ID") or _required_env("BOX_ENTERPRISE_ID")
    raise RetrievalError("BOX_SUBJECT_TYPE must be 'enterprise' or 'user'.")


def _download_file_text(token: str, file_id: str) -> str:
    url = f"{BOX_API_BASE}/files/{urllib.parse.quote(file_id)}/content"
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            body = response.read(MAX_RESULT_CHARS + 2048)
            return body.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RetrievalError(f"Box download failed for file {file_id}: HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise RetrievalError(f"Box download failed for file {file_id}: {exc.reason}") from exc


def _request_json(url: str, token: str) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RetrievalError(f"Box request failed: HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise RetrievalError(f"Box request failed: {exc.reason}") from exc


def _required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RetrievalError(f"Set {name} before running retrieval.")
    return value


def _single_line(value: str) -> str:
    value = re.sub(r"\s+", " ", value or "")
    return value.strip()


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
