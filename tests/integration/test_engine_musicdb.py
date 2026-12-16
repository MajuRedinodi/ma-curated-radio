"""The engine's use of MusicDB: asked once per batch, never a reason to stop."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.ma_curated_radio import engine as engine_mod
from custom_components.ma_curated_radio.engine import CuratedRadioEngine, _note
from custom_components.ma_curated_radio.facts import Fact, FactBook
from custom_components.ma_curated_radio.musicdb import DbAnswer


def _engine(url: str, answers: Any) -> tuple[CuratedRadioEngine, list[list[tuple[str, str]]], Any]:
    """An engine with only what the MusicDB step touches."""
    calls: list[list[tuple[str, str]]] = []

    async def fake_lookup(session: Any, address: str, pairs: list[tuple[str, str]]) -> Any:
        calls.append(list(pairs))
        return answers(pairs) if callable(answers) else answers

    eng = object.__new__(CuratedRadioEngine)
    eng._settings = SimpleNamespace(musicdb_url=url)
    eng._session = None
    eng._facts = FactBook()
    eng._musicdb_state = "ok" if url else "off"
    return eng, calls, fake_lookup


async def test_answers_are_filed_and_asked_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    eng, calls, fake = _engine("http://db:8770", lambda pairs: [DbAnswer(True, 1973, 16)] * len(pairs))
    monkeypatch.setattr(engine_mod, "async_musicdb_lookup", fake)
    pairs = [("Dolly Parton", "Jolene"), ("Dolly Parton", "Jolene (2001 Remaster)")]
    await eng._async_ask_musicdb(pairs)
    await eng._async_ask_musicdb(pairs)
    # The remaster folds onto the same record, and the second batch
    # finds it already answered.
    assert calls == [[("Dolly Parton", "Jolene")]]
    fact = eng._facts.get("Dolly Parton", "jolene")
    assert fact is not None and fact.best_year == 1973 and fact.hot100 == 16
    assert eng._musicdb_state == "ok"


async def test_a_down_server_is_asked_once_then_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    eng, calls, fake = _engine("http://db:8770", None)
    monkeypatch.setattr(engine_mod, "async_musicdb_lookup", fake)
    await eng._async_ask_musicdb([("Prince", "Kiss")])
    await eng._async_ask_musicdb([("Glen Campbell", "Southern Nights")])
    assert len(calls) == 1
    assert eng._musicdb_state == "down"
    # Nothing was written, so the next batch asks again.
    assert eng._facts.needs_musicdb("Prince", "kiss")


async def test_no_address_never_asks(monkeypatch: pytest.MonkeyPatch) -> None:
    eng, calls, fake = _engine("", [DbAnswer(True, 1973, 16)])
    monkeypatch.setattr(engine_mod, "async_musicdb_lookup", fake)
    await eng._async_ask_musicdb([("Dolly Parton", "Jolene")])
    assert calls == []
    assert len(eng._facts) == 0


def test_the_listing_marks_a_year_musicdb_supplied() -> None:
    assert _note(Fact(year=1974, db_year=1973, hot100=16)) == ("1973 (MusicDB)", "US Hot 100 16")
    assert _note(Fact(year=1973, db_year=1980)) == ("1973",)
