"""Your openings, built from your own games, with nothing to type: for each colour the openings you
play most, the line you usually follow in each, where your first mistake of the game falls, and
those positions to train.

* Only the games you imported (Chess.com, PGN) that were analysed: a game against the AURA starts
  wherever you chose, and one from another position is not an opening.
* An opening is named by the longest entry of NAMES its first moves start with (unnamed ones go by
  their first move). One played fewer than MIN_GAMES times is left out.
* "Your first mistake" is the first mistake or blunder of yours that the game's analysis placed in
  the opening phase. The same position gone wrong in several games is one position, and its most
  recent game stands for it.
* Training them is a session of those positions with the "Seus erros de partida" exercise, so they
  also climb the review ladder like any other position from your games.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict

import chess
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Game, GameMistake

MIN_GAMES = 3
WALK_PLIES = 30                    # the opening phase of the analysis ends before this
LINE_MIN, LINE_SHARE = 3, 0.25     # the line you play: followed while this many of your games still do

# The longest prefix (SAN from the initial position) that a game's moves start with names it.
NAMES: dict[str, str] = {
    "e4 e5": "Aberturas abertas",
    "e4 e5 Nf3 Nc6 Bc4": "Italiana",
    "e4 e5 Nf3 Nc6 Bc4 Bc5": "Italiana, Giuoco Piano",
    "e4 e5 Nf3 Nc6 Bc4 Nf6": "Italiana, Dois Cavalos",
    "e4 e5 Nf3 Nc6 Bb5": "Espanhola",
    "e4 e5 Nf3 Nc6 d4": "Escocesa",
    "e4 e5 Nf3 Nc6 Nc3": "Três Cavalos",
    "e4 e5 Nf3 Nc6 Nc3 Nf6": "Quatro Cavalos",
    "e4 e5 Nf3 Nc6 c3": "Ponziani",
    "e4 e5 Nf3 d6": "Philidor",
    "e4 e5 Nf3 Nf6": "Petrov",
    "e4 e5 Nf3 f6": "Damiano",
    "e4 e5 Nc3": "Vienense",
    "e4 e5 Bc4": "Abertura do Bispo",
    "e4 e5 f4": "Gambito do Rei",
    "e4 e5 d4": "Gambito do Centro",
    "e4 e5 Qh5": "Ataque Parham",
    "e4 c5": "Siciliana",
    "e4 e6": "Francesa",
    "e4 c6": "Caro-Kann",
    "e4 d5": "Escandinava",
    "e4 d5 exd5 Qxd5": "Escandinava",
    "e4 d5 exd5 Nf6": "Escandinava",
    "e4 d5 e5": "Escandinava",
    "e4 d6": "Pirc",
    "e4 g6": "Moderna",
    "e4 Nf6": "Alekhine",
    "e4 Nc6": "Nimzowitsch",
    "e4 b6": "Owen",
    "d4 d5": "Peão da Dama",
    "d4 d5 c4": "Gambito da Dama",
    "d4 d5 c4 dxc4": "Gambito da Dama Aceito",
    "d4 d5 c4 e6": "Gambito da Dama Recusado",
    "d4 d5 c4 c6": "Eslava",
    "d4 d5 c4 Nc6": "Chigorin",
    "d4 d5 c4 e5": "Contragambito Albin",
    "d4 d5 Bf4": "Londres",
    "d4 Nf6": "Defesas índias",
    "d4 Nf6 Bf4": "Londres",
    "d4 Nf6 c4 g6": "Índia do Rei",
    "d4 f5": "Holandesa",
    "d4 g6": "Moderna",
    "d4 c5": "Benoni",
    "c4": "Inglesa",
    "Nf3": "Réti",
    "f4": "Bird",
    "f4 e5": "Bird, Gambito From",
    "b3": "Larsen",
    "b4": "Polonesa",
    "g3": "Húngara",
}
_PREFIXES = sorted(((k.split(), v) for k, v in NAMES.items()), key=lambda kv: -len(kv[0]))

_TOKENS = re.compile(r"\{[^}]*\}|\([^()]*\)|;[^\n]*|\$\d+|\d+\.(?:\.\.)?|\S+")
_RESULTS = {"1-0", "0-1", "1/2-1/2", "*"}


def _first_moves(pgn: str, plies: int = WALK_PLIES) -> list[str] | None:
    """The game's first moves (SAN as python-chess writes it), or None for a game that does not
    start from the initial position. Faster than reading the whole PGN, comments and all."""
    head, _, body = pgn.partition("\n\n")
    fen = re.search(r'\[FEN "([^"]*)"\]', head)
    variant = re.search(r'\[Variant "([^"]*)"\]', head)
    if (fen and fen.group(1).strip() != chess.STARTING_FEN) or (variant and variant.group(1).lower() != "standard"):
        return None
    if not body and not head.lstrip().startswith("["):
        body = head  # bare movetext, no headers
    b, out = chess.Board(), []
    for tok in _TOKENS.findall(body):
        if tok[0] in "{(;$" or tok[0].isdigit() and tok not in ("0-0", "0-0-0"):
            if tok in _RESULTS:
                break
            continue
        if tok in _RESULTS:
            break
        try:
            mv = b.parse_san(tok.rstrip("!?"))
        except ValueError:
            break
        out.append(b.san(mv))
        b.push(mv)
        if len(out) >= plies:
            break
    return out


def _named(sans: list[str]) -> tuple[list[str], str | None]:
    bare = [s.rstrip("+#") for s in sans]
    for prefix, name in _PREFIXES:
        if bare[:len(prefix)] == prefix:
            return sans[:len(prefix)], name
    return sans[:1], None


def _first_errors(db: Session, game_ids: list[int]) -> dict[int, GameMistake]:
    """Each game's first mistake or blunder of yours, when it came in the opening phase."""
    out: dict[int, GameMistake] = {}
    if not game_ids:
        return out
    rows = db.execute(select(GameMistake).where(GameMistake.game_id.in_(game_ids),
                                                GameMistake.severity.in_(("mistake", "blunder")))
                      .order_by(GameMistake.game_id, GameMistake.ply)).scalars()
    for m in rows:
        if m.game_id not in out:
            out[m.game_id] = m
    return {gid: m for gid, m in out.items() if m.phase == "opening"}


def _line(walks: list[list[str]], prefix: list[str]) -> tuple[list[str], int]:
    """From the opening's name onwards, the move most of your games played next, while at least
    LINE_MIN of them, and LINE_SHARE of the opening's games, still follow it."""
    need = max(LINE_MIN, math.ceil(LINE_SHARE * len(walks)))
    line, follow = list(prefix), list(walks)
    while len(line) < WALK_PLIES:
        nxt = Counter(w[len(line)] for w in follow if len(w) > len(line))
        if not nxt:
            break
        mv, n = nxt.most_common(1)[0]
        if n < need:
            break
        line.append(mv)
        follow = [w for w in follow if len(w) >= len(line) and w[len(line) - 1] == mv]
    return line, len(follow)


def summary(db: Session) -> list[dict]:
    """Your openings, White's first, the most played first."""
    games = db.execute(select(Game).where(Game.user_color.in_(("white", "black")), Game.source != "aura",
                                          Game.analyzed.is_(True))).scalars().all()
    fams: dict[tuple[str, tuple[str, ...]], dict] = {}
    for g in games:
        sans = _first_moves(g.pgn)
        if not sans:
            continue
        prefix, name = _named(sans)
        f = fams.setdefault((g.user_color, tuple(prefix)), {"name": name, "games": []})
        f["games"].append((g, sans))
    out = []
    for (color, prefix), f in fams.items():
        if len(f["games"]) < MIN_GAMES:
            continue
        gs = [g for g, _ in f["games"]]
        walks = {g.id: sans for g, sans in f["games"]}
        scores = Counter("draw" if g.result == "1/2-1/2" else "win" if g.result == ("1-0" if color == "white" else "0-1")
                         else "loss" if g.result in ("1-0", "0-1") else "other" for g in gs)
        line, line_games = _line(list(walks.values()), list(prefix))
        firsts = _first_errors(db, [g.id for g in gs])
        moves = sorted(chess.Board(m.fen_before).fullmove_number for m in firsts.values())
        by_game = {g.id: g for g in gs}
        groups: dict[str, list[GameMistake]] = defaultdict(list)
        for m in firsts.values():
            groups[" ".join(m.fen_before.split()[:4])].append(m)
        positions = []
        for ms in groups.values():
            latest = max(ms, key=lambda m: (by_game[m.game_id].played_on or by_game[m.game_id].imported_at.date(), m.game_id))
            g = by_game[latest.game_id]
            positions.append({
                "mistake_id": latest.id, "game_id": g.id, "date": g.played_on.isoformat() if g.played_on else None,
                "move_number": chess.Board(latest.fen_before).fullmove_number, "fen": latest.fen_before,
                "before_san": walks[g.id][:latest.ply] if latest.ply <= len(walks[g.id]) else None,
                "played_san": latest.move_san, "best_san": latest.best_san, "severity": latest.severity,
                "times": len(ms)})
        positions.sort(key=lambda p: (-p["times"], p["move_number"], -p["mistake_id"]))
        out.append({
            "id": f"{color}:{' '.join(prefix)}", "color": color, "name": f["name"], "moves_san": list(prefix),
            "games": len(gs), "wins": scores["win"], "draws": scores["draw"], "losses": scores["loss"],
            "line_san": line, "line_games": line_games,
            "first_error": {"games": len(moves), "earliest_move": moves[0] if moves else None,
                            "median_move": statistics.median_low(moves) if moves else None},
            "positions": positions})
    out.sort(key=lambda f: (f["color"] != "white", -f["games"], f["name"] or "", f["id"]))
    return out


def training(db: Session, family_id: str | None = None) -> list[dict]:
    """The positions to train, in order: one opening's (by its id) or all of them, opening by opening."""
    return [{"mistake_id": p["mistake_id"], "opening": f["name"], "times": p["times"]}
            for f in summary(db) if family_id in (None, f["id"]) for p in f["positions"]]
