"""The background queue of game work: a quick pass then a deep one, resumed at start, and the
Chess.com import that runs on its own."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.models import Game
from app.services import game_jobs, prefs


@pytest.fixture(autouse=True)
def quiet_queue(monkeypatch):
    """No worker thread: the tests read what was queued."""
    monkeypatch.setattr(game_jobs, "_ensure_worker", lambda: None)
    game_jobs._queue.clear()
    monkeypatch.setattr(game_jobs, "_state", {"status": "idle"})
    yield
    game_jobs._queue.clear()


def _game(db, fp: str, analyzed: bool, metrics: dict) -> int:
    g = Game(fingerprint=fp, pgn="1. e4 e5 *", white="TestUser", black="Opponent", result="*",
             user_color="white", source="pgn", analyzed=analyzed, metrics=metrics)
    db.add(g)
    db.commit()
    return g.id


def test_two_pass_queues_quick_then_deep():
    game_jobs.enqueue_analysis([3, 4], two_pass=True)
    assert list(game_jobs._queue) == [("analyze", 3, 12), ("analyze", 4, 12),
                                      ("analyze", 3, None), ("analyze", 4, None)]


def test_the_same_game_can_wait_for_both_passes_but_not_twice():
    game_jobs.enqueue_analysis([3], two_pass=True)
    game_jobs.enqueue_analysis([3], two_pass=True)
    assert list(game_jobs._queue) == [("analyze", 3, 12), ("analyze", 3, None)]


def test_resume_queues_unanalysed_and_deep_pending(db):
    a = _game(db, "a", False, {})
    b = _game(db, "b", True, {"deep": "pending", "criteria": 2})
    c = _game(db, "c", True, {"deep": "done", "criteria": 2})
    assert game_jobs.resume(db) is not None
    q = list(game_jobs._queue)
    assert ("analyze", a, 12) in q and ("analyze", a, None) in q
    assert ("analyze", b, None) in q and ("analyze", b, 12) not in q
    assert not any(t[1] == c for t in q)


def test_resume_with_nothing_to_do_returns_none(db):
    _game(db, "c", True, {"deep": "done", "criteria": 2})
    assert game_jobs.resume(db) is None and not game_jobs._queue


@pytest.fixture()
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(game_jobs, "enqueue_chesscom", lambda u, m, a: seen.append((u, m, a)) or {})
    return seen


def test_auto_import_needs_a_username_and_the_switch(db, calls):
    t = datetime(2026, 11, 20, 10, 0)
    assert game_jobs.maybe_auto_import(db, now=t) is False  # no username saved
    prefs.update_prefs(db, {"chesscom_username": "TestUser", "chesscom_auto_import": False})
    assert game_jobs.maybe_auto_import(db, now=t) is False  # switched off
    prefs.update_prefs(db, {"chesscom_auto_import": True})
    assert game_jobs.maybe_auto_import(db, now=t) is True
    assert calls == [("TestUser", 1, True)]


def test_auto_import_at_most_once_an_hour(db, calls):
    prefs.update_prefs(db, {"chesscom_username": "TestUser"})
    t = datetime(2026, 11, 20, 10, 0)
    assert game_jobs.maybe_auto_import(db, now=t) is True
    assert game_jobs.maybe_auto_import(db, now=t + timedelta(minutes=30)) is False
    assert game_jobs.maybe_auto_import(db, now=t + timedelta(minutes=61)) is True
    assert len(calls) == 2


def test_auto_import_takes_last_month_too_on_the_first_two_days(db, calls):
    prefs.update_prefs(db, {"chesscom_username": "TestUser"})
    game_jobs.maybe_auto_import(db, now=datetime(2026, 12, 2, 10, 0))
    game_jobs.maybe_auto_import(db, now=datetime(2026, 12, 3, 12, 0))
    assert [m for _, m, _ in calls] == [2, 1]


def test_a_new_username_is_tried_at_once(db, calls):
    """After a rename the new name should not wait out the hour the old one used."""
    t = datetime(2026, 12, 7, 23, 0)
    prefs.update_prefs(db, {"chesscom_username": "OldName"})
    assert game_jobs.maybe_auto_import(db, now=t) is True
    prefs.update_prefs(db, {"chesscom_username": "NewName"})
    assert game_jobs.maybe_auto_import(db, now=t + timedelta(minutes=5)) is True
    assert game_jobs.maybe_auto_import(db, now=t + timedelta(minutes=10)) is False
    assert [u for u, _, _ in calls] == ["OldName", "NewName"]


# ------------------------------------------------------------------ a renamed account
def test_a_renamed_account_does_not_bring_its_games_back(db):
    """Chess.com shows a renamed account's old games under the new name: they are the games
    already here, not new ones."""
    from app.services.games import import_pgn

    from .conftest import PGN_FIXTURE

    pgn = PGN_FIXTURE.read_text()
    first = import_pgn(db, pgn, player_names=["TestUser"])
    again = import_pgn(db, pgn.replace("TestUser", "NewName"), player_names=["TestUser", "NewName"])
    assert first["imported"] == 4 and again["imported"] == 0 and again["duplicates"] == 4


def test_the_same_chesscom_link_is_the_same_game(db):
    from app.services.games import import_pgn

    g = ('[Event "Live Chess"]\n[Site "Chess.com"]\n[Date "2026.11.20"]\n[White "{me}"]\n[Black "Ana"]\n'
         '[Result "1-0"]\n[Link "https://www.chess.com/game/live/123"]\n\n1. e4 e5 1-0\n\n')
    import_pgn(db, g.format(me="OldName"), player_names=["OldName"])
    again = import_pgn(db, g.format(me="NewName"), player_names=["OldName", "NewName"])
    assert again["imported"] == 0 and again["duplicates"] == 1


def test_two_short_games_on_the_same_day_are_both_kept(db):
    """Without a game link only a real game (12 plies or more) is matched across names: two
    opponents who both resigned after 1. e4 e5 on the same day are two games."""
    from app.services.games import import_pgn

    g = ('[Event "x"]\n[Site "test"]\n[Date "2026.10.05"]\n[White "TestUser"]\n[Black "{opp}"]\n'
         '[Result "1-0"]\n\n1. e4 e5 1-0\n\n')
    assert import_pgn(db, g.format(opp="Ana") + g.format(opp="Bia"), player_names=["TestUser"])["imported"] == 2
