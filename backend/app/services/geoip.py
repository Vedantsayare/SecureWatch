"""Optional country lookup. Without a database file every lookup returns None."""

import logging
from functools import lru_cache
from pathlib import Path

import geoip2.database
import geoip2.errors

from app.core.config import get_settings

log = logging.getLogger("securewatch.geoip")


@lru_cache
def _reader() -> geoip2.database.Reader | None:
    path = get_settings().geoip_db_path
    if not path:
        return None
    if not Path(path).is_file():
        log.warning("GEOIP_DB_PATH does not exist; country lookup is off")
        return None
    return geoip2.database.Reader(path)


@lru_cache(maxsize=20_000)
def country(ip: str) -> str | None:
    reader = _reader()
    if reader is None:
        return None
    try:
        code: str | None = reader.country(ip).country.iso_code
    except (geoip2.errors.AddressNotFoundError, ValueError):
        return None
    return code
