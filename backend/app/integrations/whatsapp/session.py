from pathlib import Path
import logging

logger = logging.getLogger("pulsewa.session")


class SessionManager:
    """Manages the persistent WhatsApp multi-device SQLite session file."""

    def __init__(self, session_db_path: str):
        self.session_path = Path(session_db_path)
        self.session_path.parent.mkdir(parents=True, exist_ok=True)

    def has_saved_session(self) -> bool:
        return self.session_path.exists() and self.session_path.stat().st_size > 0

    def clear_session(self) -> None:
        for suffix in ("", "-wal", "-shm"):
            target = Path(f"{self.session_path}{suffix}")
            if target.exists():
                try:
                    target.unlink()
                    logger.info("Removed session file: %s", target)
                except OSError as exc:
                    logger.warning("Failed to remove %s: %s", target, exc)
