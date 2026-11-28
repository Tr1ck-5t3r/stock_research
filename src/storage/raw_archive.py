"""Write immutable, provenance-labelled CSV snapshots of provider responses."""

from datetime import datetime, timezone
import re

import pandas as pd

from src.config import RAW_ARCHIVE_DIR


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def archive_frame(source: str, name: str, series_type: str, frame: pd.DataFrame,
                  start_date, end_date) -> str | None:
    if frame.empty:
        return None
    retrieved = datetime.now(timezone.utc)
    directory = RAW_ARCHIVE_DIR / slug(source)
    directory.mkdir(parents=True, exist_ok=True)
    start = pd.Timestamp(start_date).strftime("%Y-%m-%d")
    end = pd.Timestamp(end_date).strftime("%Y-%m-%d")
    stamp = retrieved.strftime("%Y%m%dT%H%M%SZ")
    base = f"{slug(name)}_{series_type.lower()}_{start}_{end}_retrieved_{stamp}"
    path = directory / f"{base}.csv"
    suffix = 1
    while path.exists():
        path = directory / f"{base}_{suffix:02d}.csv"
        suffix += 1
    snapshot = frame.copy()
    snapshot["source"] = source
    snapshot["source_url"] = frame.get("source_url", "")
    snapshot["retrieved_at_utc"] = retrieved.isoformat(timespec="seconds")
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    snapshot.to_csv(temporary_path, index=False, encoding="utf-8", date_format="%Y-%m-%d")
    temporary_path.replace(path)
    return str(path.relative_to(RAW_ARCHIVE_DIR.parent.parent)).replace("\\", "/")
