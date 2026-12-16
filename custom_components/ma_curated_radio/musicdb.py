"""What a private music database knows about a record, when one is set up.

Optional, and off unless an address is given. A public install never sees
it. Where it is set, it answers in one request for a whole batch, which is
the point: years and US chart runs that otherwise cost a Wikipedia search
per record arrive in a tenth of a second.

The service is a small read-only HTTP front end on the database's own
host (see the ``musicdb-api`` project). This file knows its contract and
nothing about the database behind it, so the database can be rebuilt
freely without touching the station.

Nothing here raises. An unreachable service, a bad answer or a timeout all
come back as None, and the engine treats None as "ask the usual sources",
so the station never stops because a side database is down.

Like facts.py, it reads answers into plain values here rather than in the
engine, so what counts as a trustworthy answer can be tested on its own.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import Any, Final, NamedTuple

import aiohttp

_LOGGER = logging.getLogger(__name__)

FACTS_PATH: Final = "/v1/facts"

# The service's own ceiling for one request.
RECORDS_PER_CALL: Final = 50

# Measured on 15 December 2026: a warm batch of fifty answers in under a
# tenth of a second and a cold one in about 0.7. Three seconds is generous
# for that and still short enough that a down server costs a batch almost
# nothing, since one failure stops the asking for the rest of the batch.
TIMEOUT: Final = aiohttp.ClientTimeout(total=3)

# Years outside this range are parsing accidents, not records.
EARLIEST_YEAR: Final = 1890
LATEST_YEAR: Final = 2100

# The Hot 100 has a hundred places.
LOWEST_PEAK: Final = 100


class DbAnswer(NamedTuple):
    """What the database could vouch for about one record.

    ``matched`` False means it does not know the record at all, which is
    worth remembering as an answer: asking again tomorrow will get the same.
    A matched record may still have no year or no chart run, and None
    there means unknown, never "did not chart".
    """

    matched: bool
    year: int | None = None
    hot100: int | None = None


NO_MATCH: Final = DbAnswer(matched=False)


def _int(value: Any) -> int | None:
    """A whole number, or None for anything that is not one."""
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def read_answer(facts: Mapping[str, Any] | None) -> DbAnswer:
    """Turn one record of the service's answer into what the station uses.

    Conservative on purpose. A match the database itself calls one of
    several possible songs is treated as no match, because a year taken
    from the wrong one of two same-titled songs is the decade-sized error
    this whole source exists to prevent, and it would look perfectly
    plausible downstream.
    """
    if not isinstance(facts, Mapping):
        return NO_MATCH
    if not facts.get("song_id") or str(facts.get("match_kind") or "none") == "none":
        return NO_MATCH
    groups = _int(facts.get("possible_song_groups"))
    if groups is not None and groups > 1:
        return NO_MATCH
    year = _int(facts.get("year_best"))
    if year is not None and not EARLIEST_YEAR <= year <= LATEST_YEAR:
        year = None
    peak = _int(facts.get("hot100_peak"))
    if peak is not None and not 1 <= peak <= LOWEST_PEAK:
        peak = None
    return DbAnswer(matched=True, year=year, hot100=peak)


async def async_lookup(
    session: aiohttp.ClientSession,
    url: str,
    pairs: Sequence[tuple[str, str]],
) -> list[DbAnswer] | None:
    """Ask the database about records given as (artist, title).

    One answer per pair, in the same order. None means the service could
    not be asked or answered nonsense, which is different from every record
    coming back unmatched, and the caller treats it as the server being
    down for the rest of its batch.
    """
    if not url or not pairs:
        return [] if url else None
    answers: list[DbAnswer] = []
    for start in range(0, len(pairs), RECORDS_PER_CALL):
        chunk = pairs[start : start + RECORDS_PER_CALL]
        got = await _call(session, url, chunk)
        if got is None:
            return None
        answers.extend(got)
    return answers


async def _call(
    session: aiohttp.ClientSession,
    url: str,
    chunk: Sequence[tuple[str, str]],
) -> list[DbAnswer] | None:
    """One request for at most RECORDS_PER_CALL records."""
    body = {"records": [{"artist": a, "title": t} for a, t in chunk]}
    try:
        async with session.post(
            url.rstrip("/") + FACTS_PATH, json=body, timeout=TIMEOUT
        ) as response:
            if response.status != HTTPStatus.OK:
                _LOGGER.debug("MusicDB returned HTTP %s", response.status)
                return None
            payload = await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        _LOGGER.debug("MusicDB could not be asked: %s", err)
        return None
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list) or len(results) != len(chunk):
        _LOGGER.debug("MusicDB answered in a shape this version does not read")
        return None
    return [read_answer(item) for item in results]
