"""Acquire a source file (local path or URL) and record it in the manifest.

Responsible scraping: identifying User-Agent, one request at a time with a
minimum delay per host, a download size cap, no retries on 403/406/429.
"""
from __future__ import annotations

import csv
import hashlib
import mimetypes
import re
import shutil
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

import requests

from ... import config
from ...storage.db import utc_now

_last_request: dict[str, float] = {}

MANIFEST_FIELDS = ["source_id", "local_path", "url", "collected_at", "sha256", "bytes", "media_type",
                   "language", "license_status", "role"]


def is_url(target: str) -> bool:
    return urlsplit(str(target)).scheme.lower() in {"http", "https"}


def media_type_of(name: str, raw: bytes) -> str:
    if raw.startswith(b"%PDF-"):
        return "pdf"
    if raw.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"II*\x00", b"MM\x00*")):
        return "image"
    if raw.startswith(b"PK\x03\x04") and name.lower().endswith((".xlsx", ".xlsm")):
        return "xlsx"
    head = raw[:2048].removeprefix(b"\xef\xbb\xbf").lstrip().lower()    # Windows editors add a BOM
    if head.startswith((b"{", b"[")):
        return "json"
    if head.startswith((b"<!doctype html", b"<html")) or b"<table" in raw[:200000].lower():
        return "html"
    guess = mimetypes.guess_type(name)[0] or ""
    if name.lower().endswith(".csv") or guess == "text/csv":
        return "csv"
    if name.lower().endswith((".xlsx", ".xlsm")):
        return "xlsx"
    return "unknown"


def http_get(url: str, **kwargs) -> requests.Response:
    settings = config.settings()["http"]
    host = urlsplit(url).netloc
    wait = settings["min_seconds_between_requests"] - (time.monotonic() - _last_request.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    headers = {"User-Agent": config.state_profile()["identity"]["user_agent"], **kwargs.pop("headers", {})}
    try:
        response = requests.get(url, headers=headers, timeout=settings["timeout_seconds"], **kwargs)
    finally:
        _last_request[host] = time.monotonic()
    if response.status_code in (403, 406, 429):
        raise PermissionError(f"HTTP {response.status_code} from {host}: access refused or rate limited; "
                              "not retrying (download manually and pass the local file)")
    response.raise_for_status()
    limit = settings["max_download_mb"] * 1024 * 1024
    if len(response.content) > limit:
        raise ValueError(f"Download exceeds {settings['max_download_mb']} MB limit")
    return response


def _safe_name(url: str) -> str:
    name = unquote(Path(urlsplit(url).path).name) or "download"
    name = re.sub(r"[^\w.\-]+", "_", name)[:120]
    return name if name.strip("._") else "download"


def acquire(target: str, source_id: str, *, filename: str | None = None, role: str = "corpus") -> dict:
    """Return {'raw','sha256','local_path','uri','media_type','retrieved_at'}; stores the file."""
    raw_dir = config.path("raw_data") / source_id
    if is_url(target):
        response = http_get(target)
        raw, uri, retrieved = response.content, target, utc_now()
        name = filename or _safe_name(target)
    else:
        path = Path(target)
        if not path.is_file():
            raise FileNotFoundError(f"Input file not found: {target}")
        raw, uri, retrieved = path.read_bytes(), None, None
        name = filename or path.name
    sha = hashlib.sha256(raw).hexdigest()
    media_type = media_type_of(name, raw)

    # Store inside data/raw/<source>/ unless the file already lives there.
    local = None if is_url(target) else Path(target).resolve()
    if local is None or config.path("raw_data") not in local.parents:
        raw_dir.mkdir(parents=True, exist_ok=True)
        destination = raw_dir / name
        if destination.exists() and hashlib.sha256(destination.read_bytes()).hexdigest() != sha:
            destination = raw_dir / f"{destination.stem}_{sha[:8]}{destination.suffix}"
        if local is None:
            destination.write_bytes(raw)
        elif not destination.exists():
            shutil.copyfile(local, destination)
        local = destination.resolve()

    rel = local.relative_to(config.ROOT).as_posix() if config.ROOT in local.parents else str(local)
    entry = record_manifest(source_id, rel, uri or "", retrieved, sha, len(raw), media_type, role)
    return {"raw": raw, "sha256": sha, "local_path": rel, "uri": uri or entry["url"] or rel,
            "media_type": media_type, "retrieved_at": retrieved or entry["collected_at"] or None}


def read_manifest() -> list[dict]:
    path = config.path("manifest")
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:     # Excel saves 'CSV UTF-8' with a BOM
        return list(csv.DictReader(handle))


def record_manifest(source_id, local_path, url, collected_at, sha, size, media_type, role="corpus") -> dict:
    """Append a manifest row once per file hash; return the (existing or new) row."""
    rows = read_manifest()
    for row in rows:
        if row["sha256"] == sha and row["local_path"] == local_path:
            return row
    meta = config.sources().get(source_id, {})
    row = {"source_id": source_id, "local_path": local_path, "url": url, "collected_at": collected_at or "",
           "sha256": sha, "bytes": size, "media_type": media_type, "language": meta.get("language", ""),
           "license_status": meta.get("license_status", "unknown"), "role": role}
    path = config.path("manifest")
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)
    return row
