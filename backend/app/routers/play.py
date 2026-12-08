"""Jogar contra o computador: levels, the computer's move, a judge for your moves, where a game
can start (openings, your repertoire, endgames, the positions before your mistakes) and saving a
finished game (analysed like any other; your rating against the computer follows the result)."""
from __future__ import annotations

from typing import Literal

import chess
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..services import endgames, play
from ..services import openings as openings_svc
from ..services.engine import get_engine
from .core import _board, _engine_call

router = APIRouter(prefix="/api/play")


@router.get("/state")
def play_state(db: Session = Depends(get_db)):
    return {**play.state(db), "levels": [{"elo": e, "name": n} for e, n in play.LEVELS],
            "min": play.MIN_ELO, "max": play.MAX_ELO, "abandoned": play.abandoned(db)}


@router.get("/starts")
def play_starts(db: Session = Depends(get_db)):
    reps = []
    for r in openings_svc.list_repertoires(db):
        for line in r["lines"]:
            b = chess.Board(line["start_fen"])
            try:
                for u in line["moves_uci"]:
                    b.push(chess.Move.from_uci(u))
            except (ValueError, AssertionError):
                continue
            if b.is_valid() and not b.is_game_over():
                reps.append({"id": f"rep-{line['id']}", "name": f"{r['name']}: {line['name']}", "fen": b.fen(),
                             "color": r["color"]})
    return {"openings": play.openings_list(), "repertoire": reps,
            "endgames": [{"id": p["id"], "name": p["title"], "module": p["module"], "fen": p["fen"], "goal": p["goal"]}
                         for p in endgames.POSITIONS],
            "mistakes": play.mistake_starts(db)}


class MoveIn(BaseModel):
    fen: str
    level: int = Field(..., ge=play.MIN_ELO, le=play.MAX_ELO)


@router.post("/move")
def play_move(body: MoveIn):
    b = _board(body.fen)
    if b.is_game_over():
        raise HTTPException(409, "A partida já terminou.")
    return _engine_call(lambda: play.engine_move(get_engine("play"), b, body.level))


class JudgeIn(BaseModel):
    fen: str
    move: str = Field(..., min_length=4, max_length=5)
    start_fen: str | None = None  # with `moves`: the game so far, so the judge sees repetitions and recaptures
    moves: list[str] = Field(default_factory=list, max_length=1000)


def _with_history(b: chess.Board, start_fen: str | None, moves: list[str]) -> chess.Board:
    """The position `b` with the game's moves behind it, when they lead there; else `b` alone."""
    if not start_fen or not moves:
        return b
    try:
        h = chess.Board(start_fen)
        for u in moves:
            mv = chess.Move.from_uci(u)
            if mv not in h.legal_moves:
                return b
            h.push(mv)
    except ValueError:
        return b
    return h if h.board_fen() == b.board_fen() and h.turn == b.turn else b


@router.post("/judge")
def play_judge(body: JudgeIn):
    b = _with_history(_board(body.fen), body.start_fen, body.moves)
    try:
        mv = chess.Move.from_uci(body.move)
    except ValueError:
        raise HTTPException(422, "Lance ilegível.")
    if mv not in b.legal_moves:
        raise HTTPException(422, "Lance ilegal nesta posição.")
    return _engine_call(lambda: play.judge(get_engine("play"), b, mv))


class GameIn(BaseModel):
    start_fen: str
    moves: list[str] = Field(default_factory=list, max_length=1200)
    user_color: Literal["white", "black"]
    level: int = Field(..., ge=play.MIN_ELO, le=play.MAX_ELO)
    helped: bool = False
    practice: bool = False  # started from an endgame, one of your mistakes or a pasted FEN
    time_control: str | None = Field(None, max_length=20)
    opening: str | None = Field(None, max_length=80)
    key: str | None = Field(None, max_length=40)  # the game's id on the board


class ProgressIn(GameIn):
    key: str = Field(..., min_length=1, max_length=40)


@router.post("/progress")
def play_progress(body: ProgressIn, db: Session = Depends(get_db)):
    """The game on the board, after every move: if the app closes before it ends, the next start
    counts it as lost by abandonment."""
    _board(body.start_fen)
    play.save_progress(db, body.model_dump())
    return {"ok": True}


class FinishIn(GameIn):
    result: Literal["1-0", "0-1", "1/2-1/2"]
    reason: str = Field("", max_length=40)


@router.post("/finish")
def play_finish(body: FinishIn, db: Session = Depends(get_db)):
    _board(body.start_fen)
    try:
        return play.finish(db, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc))
