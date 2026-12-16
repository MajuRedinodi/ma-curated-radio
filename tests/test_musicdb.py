"""What counts as a trustworthy MusicDB answer, and what a failure looks like."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp
import pytest
from musicdb import (
    FACTS_PATH,
    NO_MATCH,
    RECORDS_PER_CALL,
    DbAnswer,
    async_lookup,
    read_answer,
)

# Shaped like the service's real answer for Dolly Parton's "Jolene",
# trimmed to the fields the station reads.
JOLENE = {
    "song_id": "5186236c",
    "match_kind": "exact",
    "possible_song_groups": 1,
    "year_best": 1973,
    "hot100_peak": 16,
}


# --- Reading one answer --------------------------------------------------


def test_a_matched_song_gives_its_year_and_peak() -> None:
    assert read_answer(JOLENE) == DbAnswer(matched=True, year=1973, hot100=16)


def test_an_unmatched_song_is_no_match() -> None:
    assert read_answer({**JOLENE, "song_id": None, "match_kind": "none"}) == NO_MATCH


def test_one_of_several_possible_songs_is_not_trusted() -> None:
    """Two same-titled songs are exactly where a decade-wrong year comes from."""
    assert read_answer({**JOLENE, "possible_song_groups": 2}) == NO_MATCH


def test_a_match_with_no_year_or_chart_says_unknown_not_no() -> None:
    answer = read_answer({**JOLENE, "year_best": None, "hot100_peak": None})
    assert answer == DbAnswer(matched=True, year=None, hot100=None)


@pytest.mark.parametrize("year", [1066, 2400, "abc", True])
def test_nonsense_years_are_dropped(year: Any) -> None:
    assert read_answer({**JOLENE, "year_best": year}).year is None


@pytest.mark.parametrize("peak", [0, 101, -3, "x"])
def test_nonsense_peaks_are_dropped(peak: Any) -> None:
    assert read_answer({**JOLENE, "hot100_peak": peak}).hot100 is None


@pytest.mark.parametrize("raw", [None, [], "Jolene", 7])
def test_a_malformed_record_is_no_match(raw: Any) -> None:
    assert read_answer(raw) == NO_MATCH


# --- Asking the service ----------------------------------------------------


class _Response:
    def __init__(self, status: int, payload: Any) -> None:
        self.status = status
        self._payload = payload

    async def json(self, content_type: Any = None) -> Any:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    async def __aenter__(self) -> _Response:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None


class _Session:
    """Answers every record with Jolene, or fails the way it is told to."""

    def __init__(self, *, status: int = 200, fail: Exception | None = None, short: bool = False) -> None:
        self.status, self.fail, self.short = status, fail, short
        self.calls: list[tuple[str, int]] = []

    def post(self, url: str, json: dict[str, Any], timeout: Any) -> _Response:
        self.calls.append((url, len(json["records"])))
        if self.fail is not None:
            raise self.fail
        results = [JOLENE] * (len(json["records"]) - (1 if self.short else 0))
        return _Response(self.status, {"results": results})


def _ask(session: _Session, pairs: list[tuple[str, str]], url: str = "http://db:8770/") -> Any:
    # A private loop rather than asyncio.run, which clears the thread's
    # event loop on the way out and breaks every Home Assistant fixture
    # that runs after it in the same session.
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(async_lookup(session, url, pairs))  # type: ignore[arg-type]
    finally:
        loop.close()


def test_one_answer_per_record_in_order() -> None:
    session = _Session()
    got = _ask(session, [("Dolly Parton", "Jolene"), ("Dolly Parton", "Jolene")])
    assert got == [DbAnswer(True, 1973, 16)] * 2
    assert session.calls == [("http://db:8770" + FACTS_PATH, 2)]


def test_a_long_batch_is_split_at_the_service_ceiling() -> None:
    session = _Session()
    got = _ask(session, [("A", str(i)) for i in range(RECORDS_PER_CALL + 3)])
    assert len(got) == RECORDS_PER_CALL + 3
    assert [n for _, n in session.calls] == [RECORDS_PER_CALL, 3]


@pytest.mark.parametrize(
    "session",
    [
        _Session(status=503),
        _Session(fail=aiohttp.ClientConnectionError("refused")),
        _Session(fail=TimeoutError()),
        _Session(short=True),
    ],
    ids=["http-503", "refused", "timeout", "wrong-length"],
)
def test_any_failure_is_none_so_the_batch_falls_back(session: _Session) -> None:
    assert _ask(session, [("Dolly Parton", "Jolene")]) is None


def test_no_address_means_nothing_is_asked() -> None:
    session = _Session()
    assert _ask(session, [("Dolly Parton", "Jolene")], url="") is None
    assert session.calls == []
