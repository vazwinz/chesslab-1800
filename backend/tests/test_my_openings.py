"""Your openings, built from your own games: the openings you play most with each colour, the line
you usually follow, where your first mistake falls, and training only those positions."""
from __future__ import annotations

from datetime import date
from itertools import count

import chess

from app.models import Game, GameMistake
from app.services import my_openings

_ids = count(1)
SCANDI = "e4 d5 exd5 Qxd5 Nc3 Qa5 d4 Nf6 Nf3 c6"
CARO = "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Nf6"


def _pgn(sans: str, result: str = "*", fen: str | None = None) -> str:
    b = chess.Board(fen) if fen else chess.Board()
    out = []
    for s in sans.split():
        mv = b.parse_san(s)
        out.append((f"{b.fullmove_number}. " if b.turn else "") + s)
        b.push(mv)
    head = '[Event "Live Chess"]\n[Result "%s"]\n' % result
    if fen:
        head += f'[SetUp "1"]\n[FEN "{fen}"]\n'
    return f"{head}\n{' '.join(out)} {result}\n"


def _game(db, sans: str, color: str, result: str = "1-0", source: str = "chess.com", played: date = date(2026, 11, 20),
          fen: str | None = None) -> Game:
    g = Game(fingerprint=f"g{next(_ids)}", pgn=_pgn(sans, result, fen), white="me" if color == "white" else "them",
             black="them" if color == "white" else "me", result=result, user_color=color, source=source,
             played_on=played, analyzed=True, metrics={})
    db.add(g)
    db.commit()
    return g


def _mistake(db, g: Game, ply: int, severity: str = "mistake", phase: str = "opening", best: str | None = None) -> GameMistake:
    """Your move at `ply` (0 = White's first) in game `g`, judged a mistake."""
    b = chess.Board()
    moves = [m for m in g.pgn.split("\n")[-2].split() if not m[0].isdigit() and m != "*"]
    for s in moves[:ply]:
        b.push_san(s)
    fen, played = b.fen(), b.parse_san(moves[ply])
    alt = next(m for m in b.legal_moves if m != played) if best is None else b.parse_san(best)
    m = GameMistake(game_id=g.id, ply=ply, fen_before=fen, move_uci=played.uci(), move_san=b.san(played),
                    best_uci=alt.uci(), best_san=b.san(alt), eval_before_cp=0, eval_after_cp=-150, cp_loss=150,
                    win_pct_loss=15.0, severity=severity, phase=phase, category="tactical_blindness")
    db.add(m)
    db.commit()
    return m


def _family(db, color: str, name: str) -> dict:
    fams = [f for f in my_openings.summary(db) if f["color"] == color and f["name"] == name]
    assert len(fams) == 1, [(f["color"], f["name"]) for f in my_openings.summary(db)]
    return fams[0]


# ------------------------------------------------------------------ the openings you play
def test_your_openings_are_named_and_grouped_by_colour(db):
    for r in ("0-1", "0-1", "1-0", "1/2-1/2"):
        _game(db, SCANDI, "black", r)
    for _ in range(3):
        _game(db, CARO, "white", "1-0")
    _game(db, "a3 e5 b4", "white")                            # an opening played fewer than 3 times
    _game(db, SCANDI, "black", "0-1", source="aura")          # against the AURA: you chose where it starts
    _game(db, "Ke2 Ke7", "black", fen="4k3/8/8/8/8/8/8/4K3 w - - 0 1")  # not from the initial position
    fams = my_openings.summary(db)
    assert [(f["color"], f["name"], f["games"]) for f in fams] == [("white", "Caro-Kann", 3), ("black", "Escandinava", 4)]
    scandi = fams[1]
    assert scandi["moves_san"] == ["e4", "d5", "exd5", "Qxd5"]
    assert (scandi["wins"], scandi["draws"], scandi["losses"]) == (2, 1, 1)
    assert scandi["id"] == "black:e4 d5 exd5 Qxd5"


def test_the_longest_name_that_fits_wins(db):
    for _ in range(3):
        _game(db, "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5", "white")
    for _ in range(3):
        _game(db, "e4 e5 Nf3 Nc6 Bc4 Bc5 c3", "white")
    names = {f["name"]: f["moves_san"] for f in my_openings.summary(db)}
    assert names == {"Italiana, Dois Cavalos": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6"],
                     "Italiana, Giuoco Piano": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"]}


def test_the_line_you_play_most_is_followed_while_most_of_your_games_do(db):
    for tail in ("Nc3 Qa5 d4 Nf6", "Nc3 Qa5 d4 c6", "Nc3 Qa5 Nf3 Nf6", "Nc3 Qd8 d4 Nf6", "Nc3 Qd6 d4 a6", "d4 Nf6 Nf3 Bg4"):
        _game(db, f"e4 d5 exd5 Qxd5 {tail}", "black")
    f = _family(db, "black", "Escandinava")
    assert f["line_san"] == ["e4", "d5", "exd5", "Qxd5", "Nc3", "Qa5"] and f["line_games"] == 3


# ------------------------------------------------------------------ where your first mistake falls
def test_where_your_first_mistake_falls_in_each_opening(db):
    a, b, c, d = (_game(db, SCANDI, "black") for _ in range(4))
    _mistake(db, a, 7)                              # 4...Nf6? your first: move 4
    _mistake(db, a, 9)                              # 5...c6? later in the same game: not the first
    _mistake(db, b, 5)                              # 3...Qa5? move 3
    _mistake(db, c, 9, severity="inaccuracy")       # an inaccuracy is not a mistake
    _mistake(db, d, 9, phase="middlegame")          # past the opening
    f = _family(db, "black", "Escandinava")
    assert f["first_error"] == {"games": 2, "earliest_move": 3, "median_move": 3}
    assert [p["move_number"] for p in f["positions"]] == [3, 4]


def test_a_mistake_trained_away_is_not_a_first_mistake_any_more(db):
    games = [_game(db, SCANDI, "black") for _ in range(3)]
    _mistake(db, games[0], 7, severity="retired")
    f = _family(db, "black", "Escandinava")
    assert f["first_error"]["games"] == 0 and f["positions"] == []


def test_the_same_position_gone_wrong_in_several_games_is_one_position_first_in_line(db):
    old, new, other = (_game(db, CARO, "white", played=date(2026, 11, d)) for d in (10, 20, 15))
    _mistake(db, other, 4)                          # 3.Nc3? once
    _mistake(db, old, 6, best="Bd3")                # 4.Nxe4? twice, in two games
    m_new = _mistake(db, new, 6, best="Bd3")
    f = _family(db, "white", "Caro-Kann")
    assert [(p["move_number"], p["times"]) for p in f["positions"]] == [(4, 2), (3, 1)]
    top = f["positions"][0]
    assert top["mistake_id"] == m_new.id and top["game_id"] == new.id, "the most recent game stands for it"
    assert top["played_san"] == "Nxe4" and top["best_san"] == "Bd3" and top["fen"] == m_new.fen_before


# ------------------------------------------------------------------ training only those moves
def test_training_an_opening_serves_its_positions_once_each(client, db):
    games = [_game(db, SCANDI, "black") for _ in range(3)]
    first = _mistake(db, games[0], 5)
    second = _mistake(db, games[1], 7)
    sid = client.post("/api/sessions", json={"kind": "own_openings", "theme": "black:e4 d5 exd5 Qxd5"}).json()["id"]
    ex1 = client.post(f"/api/sessions/{sid}/next").json()
    ex2 = client.post(f"/api/sessions/{sid}/next").json()
    assert (ex1["game_mistake_id"], ex2["game_mistake_id"]) == (first.id, second.id)
    assert ex1["kind"] == "game_position" and ex1["fen"] == first.fen_before and ex1["solver_color"] == "black"
    assert ex1["context"]["opening"] == "Escandinava" and ex1["context"]["move_number"] == 3
    end = client.post(f"/api/sessions/{sid}/next")
    assert end.status_code == 409 and "revisão" in end.json()["detail"]


def test_training_all_your_openings_goes_through_every_one(client, db):
    s = [_game(db, SCANDI, "black") for _ in range(3)]
    c = [_game(db, CARO, "white") for _ in range(3)]
    ms = {_mistake(db, s[0], 5).id, _mistake(db, c[0], 4).id}
    sid = client.post("/api/sessions", json={"kind": "own_openings"}).json()["id"]
    served = {client.post(f"/api/sessions/{sid}/next").json()["game_mistake_id"] for _ in range(2)}
    assert served == ms and client.post(f"/api/sessions/{sid}/next").status_code == 409


def test_the_openings_endpoint(client, db):
    for _ in range(3):
        _game(db, CARO, "white")
    body = client.get("/api/openings/from-games").json()
    assert [f["name"] for f in body] == ["Caro-Kann"]
