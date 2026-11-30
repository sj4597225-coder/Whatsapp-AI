import os
import re
import secrets
from pathlib import Path
from typing import Optional

from fastapi import Depends, Header, HTTPException, Query, status

from backend.app.core.config import get_settings

SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]")


def verify_app_token(
    x_app_token: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> None:
    """
    Protects backend endpoints when APP_ACCESS_TOKEN is configured.
    In local single-user mode (empty APP_ACCESS_TOKEN), allows localhost access.
    """
    settings = get_settings()
    expected = settings.APP_ACCESS_TOKEN.strip()
    if not expected:
        return

    provided = x_app_token or token or ""
    if not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing application access token.",
        )


def verify_ws_token(token: Optional[str]) -> bool:
    settings = get_settings()
    expected = settings.APP_ACCESS_TOKEN.strip()
    if not expected:
        return True
    return secrets.compare_digest(token or "", expected)


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "file")
    cleaned = SAFE_FILENAME_RE.sub("_", base)
    return cleaned[:180] or "file"


def safe_resolve_media_path(base_dir: Path, relative_path: str) -> Path:
    resolved_base = base_dir.resolve()
    target = (resolved_base / relative_path).resolve()
    if not str(target).startswith(str(resolved_base)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid media path.",
        )
    return target
