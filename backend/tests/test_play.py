"""Jogar contra o computador: levels, the computer's move, the judge, the rating that follows you and
saving finished games (analysed like any other, without touching your real rating)."""
from __future__ import annotations

import random
from datetime import date

import chess
import pytest

from app.models import KV
from app.services import game_jobs, play
from app.services.engine import StockfishService

from .conftest import needs_engine

AFTER_NF3 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"  # 1.e4 e5 2.Nf3, Black to move
BACK_RANK = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"  # Rd8# is mate in one
SCHOLAR = ["e2e4", "e7e5", "f1c4", "b8c6", "d1h5", "g8f6", "h5f7"]


@pytest.fixture(scope="module")
def eng():
    svc = StockfishService(threads=1, hash_mb=32, role="play")
    yield svc
    svc.close()


@pytest.fixture()
def no_analysis(monkeypatch):
    queued = []
    monkeypatch.setattr(game_jobs, "enqueue_analysis", lambda ids, depth=None: queued.extend(ids) or {})
    return queued


def test_strength_grows_with_the_level():
    low, high = play.strength(400), play.strength(2500)
    assert low["depth"] == 2 and low["blunder"] > 0.15 and low["multipv"] > 1
    assert high["depth"] == 16 and high["blunder"] == 0 and high["multipv"] == 1
    temps = [play.strength(e)["temperature"] for e, _ in play.LEVELS]
    assert temps == sorted(temps, reverse=True), "higher levels tolerate smaller losses"
    assert play.strength(1400)["blunder"] == 0, "no random blunders from ~1350 up"


def test_levels_names_and_the_automatic_level():
    assert play.level_name(400) == "Iniciante" and play.level_name(1010) == "Clube" and play.level_name(2600) == "Grande mestre"
    assert play.suggested_level(1012) == 1000 and play.suggested_level(1030) == 1050
    assert play.suggested_level(100) == 400 and play.suggested_level(4000) == 2500


@needs_engine
def test_the_computer_plays_legal_moves_at_every_level(eng):
    board = chess.Board(AFTER_NF3)
    for elo in (400, 800, 1200, 1600, 2000, 2500):
        for seed in range(3):
            r = play.engine_move(eng, board, elo, random.Random(seed))
            assert chess.Move.from_uci(r["move"]) in board.legal_moves, (elo, r)


@needs_engine
def test_the_top_level_finds_mate_and_low_levels_sometimes_do_not_play_the_best_move(eng):
    board = chess.Board(BACK_RANK)
    assert play.engine_move(eng, board, 2500, random.Random(1))["move"] == "d1d8"
    start = chess.Board()
    picks = {play.engine_move(eng, start, 400, random.Random(s))["move"] for s in range(12)}
    assert len(picks) >= 3, "a 400-level opponent is not a deterministic best-move machine"


@needs_engine
def test_judge_flags_a_hung_queen_and_names_the_punishment(eng):
    board = chess.Board(AFTER_NF3)
    j = play.judge(eng, board, chess.Move.from_uci("d8h4"))
    assert j["verdict"] == "blunder" and j["user_san"] == "Qh4" and j["reply_uci"] == "f3h4"
    assert j["win_pct_loss"] >= 30 and j["best_uci"] != "d8h4"
    ok = play.judge(eng, board, chess.Move.from_uci(j["best_uci"]))
    assert ok["verdict"] == "best" and ok["win_pct_loss"] == 0


@needs_engine
def test_judge_praises_a_brilliant_sacrifice(eng):
    j = play.judge(eng, chess.Board("5r1k/6pp/7N/3Q4/8/8/8/6K1 w - - 0 1"), chess.Move.from_uci("d5g8"))
    assert j["verdict"] == "best" and j["highlight"] == "brilliant"


def test_the_judge_gets_the_game_behind_the_position():
    from app.routers.play import _with_history

    before = "3r2k1/5ppp/8/8/8/4N3/5PPK/3R4 b - - 0 1"
    now = chess.Board(before)
    now.push_uci("d8d1")
    h = _with_history(chess.Board(now.fen()), before, ["d8d1"])
    assert [m.uci() for m in h.move_stack] == ["d8d1"]  # recaptures and repetitions are visible
    other = _with_history(chess.Board(now.fen()), before, ["g8f8"])  # moves that lead elsewhere: ignored
    assert other.move_stack == [] and other.fen() == now.fen()


def test_a_win_raises_your_level_and_a_helped_game_does_not_count(client, no_analysis):
    st = client.get("/api/play/state").json()
    assert st["rating"] == 800 and st["games"] == 0 and st["suggested_level"] == 800
    assert [lv["elo"] for lv in st["levels"]][0] == 400
    r = client.post("/api/play/finish", json={"start_fen": chess.STARTING_FEN, "moves": SCHOLAR, "user_color": "white",
                                               "level": 800, "result": "1-0", "reason": "xeque-mate"}).json()
    assert r["rated"] and r["score"] == 1.0 and r["rating_after"] > r["rating_before"] and r["next_level"] > 800
    assert no_analysis == [r["game_id"]], "the game goes to the analysis queue like any other"
    helped = client.post("/api/play/finish", json={"start_fen": chess.STARTING_FEN, "moves": ["e2e4", "e7e5"],
                                                    "user_color": "white", "level": 800, "result": "0-1",
                                                    "reason": "abandono", "helped": True}).json()
    assert not helped["rated"] and helped["rating_after"] == r["rating_after"]
    endgame = "8/8/8/4k3/8/8/8/3QK3 w - - 0 1"
    practice = client.post("/api/play/finish", json={"start_fen": endgame, "moves": ["d1d2", "e5e4"],
                                                      "user_color": "white", "level": 800, "result": "1-0",
                                                      "reason": "abandono", "practice": True}).json()
    assert not practice["rated"] and practice["rating_after"] == r["rating_after"]
    g = client.get(f"/api/games/{practice['game_id']}").json()
    assert g["start_fen"] == endgame and g["moves_uci"] == ["d1d2", "e5e4"], "a game from a position is saved from it"
    st = client.get("/api/play/state").json()
    assert st["games"] == 1 and st["wins"] == 1 and len(st["history"]) == 1


def test_a_finished_game_is_saved_for_review_without_your_rating(client, no_analysis):
    r = client.post("/api/play/finish", json={"start_fen": chess.STARTING_FEN, "moves": SCHOLAR, "user_color": "black",
                                               "level": 1200, "result": "1-0", "reason": "xeque-mate",
                                               "time_control": "600+5", "opening": "Italiana"}).json()
    g = client.get(f"/api/games/{r['game_id']}").json()
    assert g["black"] == "Você" and g["white"] == "AURA 1200 (Intermediário)" and g["user_color"] == "black"
    assert g["user_elo"] is None and g["opponent_elo"] == 1200, "only the computer's rating is recorded"
    assert g["moves_uci"] == SCHOLAR and g["time_class"] == "rapid" and r["score"] == 0.0
    listed = next(x for x in client.get("/api/games").json() if x["id"] == r["game_id"])
    assert listed["source"] == "aura"


def test_finish_refuses_illegal_games(client, no_analysis):
    r = client.post("/api/play/finish", json={"start_fen": chess.STARTING_FEN, "moves": ["e2e5"], "user_color": "white",
                                               "level": 800, "result": "0-1"})
    assert r.status_code == 422
    assert client.post("/api/play/finish", json={"start_fen": chess.STARTING_FEN, "moves": [], "user_color": "white",
                                                  "level": 300, "result": "0-1"}).status_code == 422


def test_starts_offer_openings_endgames_and_your_mistakes(client):
    s = client.get("/api/play/starts").json()
    assert len(s["openings"]) >= 10 and all(chess.Board(o["fen"]).is_valid() for o in s["openings"])
    assert any(o["name"] == "Siciliana" for o in s["openings"]) and len(s["endgames"]) >= 5
    assert s["mistakes"] == [] and s["repertoire"] == []


@needs_engine
def test_move_and_judge_endpoints(client):
    r = client.post("/api/play/move", json={"fen": AFTER_NF3, "level": 1600}).json()
    assert chess.Move.from_uci(r["move"]) in chess.Board(AFTER_NF3).legal_moves
    j = client.post("/api/play/judge", json={"fen": AFTER_NF3, "move": "d8h4"}).json()
    assert j["verdict"] == "blunder"
    assert client.post("/api/play/judge", json={"fen": AFTER_NF3, "move": "e2e4"}).status_code == 422
    mate = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1"
    assert client.post("/api/play/move", json={"fen": "3R2k1/5ppp/8/8/8/8/5PPP/6K1 b - - 1 1", "level": 800}).status_code == 409
    assert client.post("/api/play/move", json={"fen": mate, "level": 9000}).status_code == 422


def test_play_preferences(client):
    p = client.get("/api/prefs").json()
    assert p["play_alarm"] == "forte" and p["play_hints"] == 3 and p["play_auto_level"] is True
    assert p["play_punish"] is True
    assert client.put("/api/prefs", json={"play_alarm": "gritar"}).status_code == 422
    p = client.put("/api/prefs", json={"play_hints": 9, "play_level": 50, "play_clock": "10+5"}).json()
    assert p["play_hints"] == 5 and p["play_level"] == 400 and p["play_clock"] == "10+5"


# ------------------------------------------------------------------ closing the app in the middle of a game
OPEN = {"key": "1001", "start_fen": chess.STARTING_FEN, "moves": SCHOLAR[:4], "user_color": "white", "level": 800}


def test_a_game_left_open_when_the_app_closed_counts_as_a_loss(client, db, no_analysis):
    """Closing AURA in the middle of a game is resigning it: the next start records the loss."""
    client.post("/api/play/progress", json=OPEN)
    play.settle_open_game(db)  # what the next start does
    st = client.get("/api/play/state").json()
    assert st["games"] == 1 and st["losses"] == 1 and st["rating"] < 800
    left = st["abandoned"]
    assert left["plies"] == 4 and left["rated"] and left["rating_after"] < left["rating_before"]
    g = client.get(f"/api/games/{left['game_id']}").json()
    assert g["moves_uci"] == SCHOLAR[:4] and g["result"] == "0-1" and no_analysis == [left["game_id"]]
    play.settle_open_game(db)
    assert client.get("/api/play/state").json()["games"] == 1, "counted once"


def test_a_game_left_open_counts_for_the_day_it_was_played(client, db, no_analysis):
    """Closed late on the 30th, settled when the app opens again days later: the game is the 30th's."""
    client.post("/api/play/progress", json=OPEN)
    kv = db.get(KV, play.OPEN_KEY)
    kv.value = {**kv.value, "at": "2026-11-30T15:00:00+00:00"}
    db.commit()
    play.settle_open_game(db)
    g = client.get(f"/api/games/{play.abandoned(db)['game_id']}").json()
    assert g["date"] == "2026-11-30" and play.games_on(db, date(2026, 11, 30)) == 1

def test_a_finished_game_is_not_left_open(client, db, no_analysis):
    client.post("/api/play/progress", json=OPEN)
    client.post("/api/play/finish", json={**OPEN, "moves": SCHOLAR, "result": "1-0", "reason": "xeque-mate"})
    play.settle_open_game(db)
    st = client.get("/api/play/state").json()
    assert st["games"] == 1 and st["wins"] == 1 and st["abandoned"] is None


def test_the_last_move_arriving_after_the_finish_does_not_reopen_the_game(client, db, no_analysis):
    """The last move's progress and the finish travel at the same time and may arrive in any order."""
    client.post("/api/play/finish", json={**OPEN, "moves": SCHOLAR, "result": "1-0", "reason": "xeque-mate"})
    client.post("/api/play/progress", json={**OPEN, "moves": SCHOLAR})
    play.settle_open_game(db)
    assert client.get("/api/play/state").json()["losses"] == 0


def test_a_game_closed_before_two_moves_is_just_dropped(client, db, no_analysis):
    client.post("/api/play/progress", json={**OPEN, "moves": ["e2e4"]})
    play.settle_open_game(db)
    st = client.get("/api/play/state").json()
    assert st["games"] == 0 and st["abandoned"] is None and client.get("/api/games").json() == []


def test_a_practice_game_left_open_is_saved_but_does_not_move_your_level(client, db, no_analysis):
    endgame = "8/8/8/4k3/8/8/8/3QK3 w - - 0 1"
    client.post("/api/play/progress", json={**OPEN, "start_fen": endgame, "moves": ["d1d2", "e5e4"], "practice": True})
    play.settle_open_game(db)
    st = client.get("/api/play/state").json()
    assert st["games"] == 0 and st["abandoned"]["rated"] is False and st["abandoned"]["game_id"]


def test_the_note_about_the_abandoned_game_goes_when_a_new_game_starts(client, db, no_analysis):
    client.post("/api/play/progress", json=OPEN)
    play.settle_open_game(db)
    assert client.get("/api/play/state").json()["abandoned"]
    client.post("/api/play/progress", json={**OPEN, "key": "1002", "moves": []})
    assert client.get("/api/play/state").json()["abandoned"] is None
