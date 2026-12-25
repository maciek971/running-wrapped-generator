#!/usr/bin/env python3
"""Local start time for runs whose file does not record it.

Older Garmin files (and some Strava exports) carry only UTC. The wall-clock offset is
then worked out from where and when the run started: GPS -> country (geo.World) -> time
zone (the tz database's own zone.tab) -> that zone's offset on that date, summer time
included. An offset the watch did record is always kept.
"""
from __future__ import annotations

import re
import zoneinfo
from datetime import timezone
from functools import lru_cache
from importlib import resources
from pathlib import Path
from zoneinfo import ZoneInfo

from geo import World, haversine_km
from lib_fit import Run

_COORD = re.compile(r"([+-])(\d{2})(\d{2})(\d{2})?([+-])(\d{3})(\d{2})(\d{2})?$")


def _degrees(sign, deg, minutes, seconds) -> float:
    value = int(deg) + int(minutes) / 60 + int(seconds or 0) / 3600
    return -value if sign == "-" else value


@lru_cache(maxsize=1)
def _zones() -> tuple[tuple[str, tuple[float, float], str], ...]:
    """(ISO country, (lat, lon) of the zone's main city, zone name) from zone.tab.
    Empty when the system has no tz database files; callers then use the default zone."""
    candidates = [Path(p) / "zone.tab" for p in zoneinfo.TZPATH]
    try:
        candidates.append(resources.files("tzdata") / "zoneinfo" / "zone.tab")
    except ModuleNotFoundError:
        pass
    table = next((c for c in candidates if c.is_file()), None)
    if table is None:
        return ()
    rows = []
    for line in table.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        iso, coord, name = line.split("\t")[:3]
        g = _COORD.match(coord).groups()
        rows.append((iso, (_degrees(*g[:4]), _degrees(*g[4:])), name))
    return tuple(rows)


def zone_at(start, world: World, default: ZoneInfo) -> ZoneInfo:
    """Time zone at a GPS point: the nearest zone of the country it lies in. The border
    file has no ISO code for a few countries (France, Norway); there, the nearest zone of all."""
    if not start or not _zones():
        return default
    _, iso = world.locate(*start) or ("", "")
    rows = [z for z in _zones() if z[0] == iso] or _zones()
    return ZoneInfo(min(rows, key=lambda z: haversine_km(start, z[1]))[2])


def fill_offsets(runs: list[Run], world: World, default: ZoneInfo) -> None:
    """Set local_offset_h on runs that came without one. `default` serves runs without GPS."""
    for r in runs:
        if r.local_offset_h is None:
            local = r.start_time.replace(tzinfo=timezone.utc).astimezone(zone_at(r.start, world, default))
            r.local_offset_h = local.utcoffset().total_seconds() / 3600
