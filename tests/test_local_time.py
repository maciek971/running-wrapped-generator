"""Start hours: the wall clock the runner saw, with or without FIT local_timestamp."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

import generate
from geo import World
from lib_fit import Run, _FIT_EPOCH, _local_offset
from lib_strava import _read_one
from lib_tz import fill_offsets

WROCLAW, LANZAROTE, MADRID, NEW_YORK = (51.11, 17.04), (29.0, -13.6), (40.4, -3.7), (40.75, -73.98)
WARSAW = ZoneInfo('Europe/Warsaw')


@pytest.fixture(scope='module')
def world():
    return World()


def run(when, start=WROCLAW, offset=None):
    return Run(id='x', name=None, start_time=datetime.fromisoformat(when).replace(tzinfo=timezone.utc),
               local_offset_h=offset, distance_km=5, duration_s=1800, avg_hr=None, max_hr=None,
               ascent_m=0, start=start)


def wall_clock(r):
    return (r.start_time + timedelta(hours=r.local_offset_h)).strftime('%H:%M')


@pytest.mark.parametrize(('utc', 'start', 'expected'), [
    ('2014-06-23T03:44', WROCLAW, '05:44'),    # summer time
    ('2020-07-20T04:45', WROCLAW, '06:45'),
    ('2020-01-20T05:45', WROCLAW, '06:45'),    # winter time
    ('2020-03-29T00:59', WROCLAW, '01:59'),    # the switch itself, to the minute
    ('2020-03-29T01:00', WROCLAW, '03:00'),
    ('2018-04-24T06:11', LANZAROTE, '07:11'),  # one country, two zones
    ('2018-04-24T06:11', MADRID, '08:11'),
    ('2020-07-20T04:45', (48.85, 2.35), '06:45'),  # France has no ISO code in the border file
    ('2020-07-20T10:00', NEW_YORK, '06:00'),   # nothing here is specific to Poland
])
def test_missing_offset_comes_from_place_and_date(world, utc, start, expected):
    r = run(utc, start)
    fill_offsets([r], world, WARSAW)
    assert wall_clock(r) == expected


def test_recorded_offset_is_never_overridden(world):
    r = run('2026-07-14T07:09', WROCLAW, offset=0)
    fill_offsets([r], world, WARSAW)
    assert r.local_offset_h == 0


def test_run_without_gps_uses_the_default_zone(world):
    r = run('2020-07-20T04:45', start=None)
    fill_offsets([r], world, ZoneInfo('Europe/Lisbon'))
    assert wall_clock(r) == '05:45'


def test_fit_offset_is_unknown_without_local_timestamp():
    ts = datetime(2026, 3, 14, 7, 0, tzinfo=timezone.utc)
    local = int(ts.timestamp()) - _FIT_EPOCH
    assert _local_offset({'activity_mesgs': [{'timestamp': ts}]}) is None
    assert _local_offset({}) is None
    assert _local_offset({'activity_mesgs': [{'timestamp': ts, 'local_timestamp': local}]}) == 0
    assert _local_offset({'activity_mesgs': [{'timestamp': ts, 'local_timestamp': local + 7200}]}) == 2


def test_strava_offset_is_unknown_when_absent():
    r = _read_one({'id': 1, 'distance_km': 5, 'start_time': '2020-07-20T04:45:00Z'}, track_step=3)
    assert r.local_offset_h is None


def test_hours_by_year_counts_local_start_hours_per_season():
    rows = generate.hours_by_year([run('2014-06-23T03:44', offset=2), run('2014-06-24T03:10', offset=2),
                                   run('2015-06-23T04:44', offset=2)])
    assert [r['year'] for r in rows] == [2014, 2015]
    assert rows[0]['hours'][5] == 2 and sum(rows[0]['hours']) == 2
    assert rows[1]['hours'][6] == 1
