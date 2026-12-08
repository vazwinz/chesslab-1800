"""Background work on your games: download from Chess.com, then Stockfish analysis one game at
a time, with progress, ETA and cancel. Runs on its own Stockfish process ("background"), so
training and the analysis board stay responsive. One worker thread drains a queue of tasks;
asking again while it runs just adds to the queue."""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone

from sqlalchemy import select

from ..db import SessionLocal
from ..models import Game

log = logging.getLogger(__name__)

_lock = threading.Lock()
_cancel = threading.Event()
_queue: deque = deque()
_worker: threading.Thread | None = None
_state: dict = {"status": "idle"}
QUICK_DEPTH = 12  # the first pass: a game is reviewable in seconds; the deep pass (settings depth) follows


def state() -> dict:
    with _lock:
        s = dict(_state)
        s["queued"] = sum(1 for t in _queue if t[0] == "analyze")
        return s


def _set(**kw) -> None:
    with _lock:
        _state.update(kw)


def pending_ids(db) -> list[int]:
    """Games with a known colour that were never analysed, newest first."""
    return list(db.execute(select(Game.id).where(Game.analyzed.is_(False), Game.user_color.is_not(None))
                           .order_by(Game.played_on.desc().nulls_last(), Game.id.desc())).scalars())


def is_stale(g: Game) -> bool:
    """Analysed with older judging criteria (before judgement.CRITERIA): worth analysing again."""
    from .judgement import CRITERIA

    return bool(g.analyzed) and int((g.metrics or {}).get("criteria") or 1) < CRITERIA


def stale_ids(db) -> list[int]:
    """Analysed games whose analysis used older criteria, newest first."""
    gs = db.execute(select(Game).where(Game.analyzed.is_(True), Game.user_color.is_not(None))
                    .order_by(Game.played_on.desc().nulls_last(), Game.id.desc())).scalars()
    return [g.id for g in gs if is_stale(g)]


def _ensure_worker() -> None:
    global _worker
    if _worker is None or not _worker.is_alive():
        _cancel.clear()
        _worker = threading.Thread(target=_run, name="aura-games", daemon=True)
        _worker.start()


def _tasks(ids: list[int], depth: int | None, two_pass: bool) -> list[tuple]:
    if two_pass:  # every game reviewable within seconds, then the deep pass refines them all
        return [("analyze", gid, QUICK_DEPTH) for gid in ids] + [("analyze", gid, None) for gid in ids]
    return [("analyze", gid, depth) for gid in ids]


def _append(tasks: list[tuple]) -> None:
    """Queue analysis tasks not already waiting or running (the same game may wait for both passes).
    Call with _lock held."""
    have = {(t[1], t[2]) for t in _queue if t[0] == "analyze"}
    if _state.get("status") == "running" and _state.get("game_id") is not None:
        have.add((_state["game_id"], _state.get("depth")))
    for t in tasks:
        if (t[1], t[2]) not in have:
            _queue.append(t)
            have.add((t[1], t[2]))


def enqueue_analysis(ids: list[int], depth: int | None = None, two_pass: bool = False) -> dict:
    with _lock:
        _append(_tasks(ids, depth, two_pass))
        if _state.get("status") != "running":
            _state.clear()
            _state.update({"status": "running", "phase": "analysis", "done": 0, "total": 0, "errors": [],
                           "started": time.time(), "imported": 0})
        _state["total"] = _state.get("done", 0) + sum(1 for t in _queue if t[0] == "analyze")
    _ensure_worker()
    return state()


def deep_pending_ids(db) -> list[int]:
    """Games that had only the quick pass, newest first."""
    gs = db.execute(select(Game).where(Game.analyzed.is_(True), Game.user_color.is_not(None))
                    .order_by(Game.played_on.desc().nulls_last(), Game.id.desc())).scalars()
    return [g.id for g in gs if (g.metrics or {}).get("deep") == "pending"]


def resume(db) -> dict | None:
    """At start: whatever an update or closing the app interrupted (games never analysed get both
    passes, quick-only games the deep one). Old-criteria games wait for the owner to ask."""
    todo, deep = pending_ids(db), deep_pending_ids(db)
    if not todo and not deep:
        return None
    if todo:
        enqueue_analysis(todo, two_pass=True)
    return enqueue_analysis(deep) if deep else state()


def enqueue_chesscom(username: str, months: int, analyze: bool) -> dict:
    with _lock:
        _queue.appendleft(("chesscom", username, months, analyze))
        if _state.get("status") != "running":
            _state.clear()
            _state.update({"status": "running", "phase": "download", "done": 0, "total": 0, "errors": [],
                           "started": time.time(), "imported": 0, "username": username})
    _ensure_worker()
    return state()


AUTO_IMPORT_KEY = "last_auto_import"
AUTO_IMPORT_EVERY = 3600  # seconds between two automatic Chess.com imports


def maybe_auto_import(db, now: datetime | None = None) -> bool:
    """Fetch the owner's new Chess.com games (this month, and last month on the first two days)
    with both analysis passes, at most once an hour. False when there is no username, the switch
    is off, or the last automatic import was less than an hour ago. Never raises."""
    from . import chesscom, prefs
    from ..models import KV

    try:
        p = prefs.get_prefs(db)
        user = (p.get("chesscom_username") or "").strip()
        if not user or not p.get("chesscom_auto_import", True) or not chesscom.USERNAME_RE.match(user):
            return False
        now = now or datetime.now()
        kv = db.get(KV, AUTO_IMPORT_KEY)
        prev = (kv.value or {}) if kv else {}
        last = prev.get("at")
        same_user = str(prev.get("username") or user).lower() == user.lower()  # a new name is tried at once
        if last and same_user and (now - datetime.fromisoformat(last)).total_seconds() < AUTO_IMPORT_EVERY:
            return False
        if kv is None:
            db.add(KV(key=AUTO_IMPORT_KEY, value={"at": now.isoformat(), "username": user}))
        else:
            kv.value = {"at": now.isoformat(), "username": user}
        db.commit()
        enqueue_chesscom(user, 2 if now.day <= 2 else 1, True)
        return True
    except Exception:
        log.exception("automatic Chess.com import failed")
        return False


def cancel() -> dict:
    _cancel.set()
    with _lock:
        _queue.clear()
    return state()


def _run() -> None:
    from ..cognitive import loop
    from .engine import EngineUnavailable, get_engine
    from .games import analyze_game

    t_games, n_games = 0.0, 0
    while True:
        with _lock:
            task = _queue.popleft() if _queue else None
        if task is None or _cancel.is_set():
            _set(status="cancelled" if _cancel.is_set() else "done", phase="done", game_id=None, current=None,
                 finished=time.time())
            return
        try:
            if task[0] == "chesscom":
                _chesscom(task[1], task[2], task[3])
                continue
            _, gid, depth = task
            with SessionLocal() as db:
                g = db.get(Game, gid)
                if g is None or g.user_color is None:
                    _set(done=state()["done"] + 1)
                    continue
                _set(phase="analysis", game_id=gid, depth=depth, current=f"{g.white} × {g.black}" + (f" ({g.played_on})"
                                                                                         if g.played_on else ""))
                t0 = time.time()
                analyze_game(db, g, get_engine("background"), depth, should_stop=_cancel.is_set)
                loop.advance(db)
                db.commit()
            t_games += time.time() - t0
            n_games += 1
            st = state()
            remaining = max(0, st["total"] - st["done"] - 1)
            _set(done=st["done"] + 1, eta_s=round(remaining * t_games / n_games), sec_per_game=round(t_games / n_games, 1))
        except InterruptedError:
            continue
        except EngineUnavailable as exc:
            _set(status="failed", phase="done", error=str(exc), game_id=None, current=None)
            with _lock:
                _queue.clear()
            return
        except Exception as exc:  # one bad game (or month) must not stop the others
            log.exception("game job task failed: %s", task)
            st = state()
            if task[0] == "chesscom":
                msg = str(exc) if exc.__class__.__name__ == "ChessComError" else \
                    f"não consegui baixar do Chess.com ({type(exc).__name__}); confira a internet e o usuário"
                _set(errors=(st.get("errors") or [])[-9:] + [f"Chess.com: {msg}"])
            else:
                _set(done=st["done"] + 1, errors=(st.get("errors") or [])[-9:] + [f"partida {task[1]}: {exc}"])


CHESSCOM_KEY = "chesscom_import"  # how the last Chess.com import ended, for Home


def _month_label(url: str) -> str:
    return f"{url.rsplit('/', 2)[-2]}/{url.rsplit('/', 1)[-1]}"


def _download_problem(exc: Exception) -> str:
    status = getattr(getattr(exc, "response", None), "status_code", None)
    return f"o Chess.com respondeu {status}" if status else f"sem conexão com o Chess.com ({type(exc).__name__})"


def _record_chesscom(username: str, ok: bool, error: str | None = None, imported: int = 0) -> None:
    """Keep how this Chess.com import ended and, while it keeps failing, since when."""
    from ..models import KV

    now = datetime.now(timezone.utc).isoformat()
    with SessionLocal() as db:
        kv = db.get(KV, CHESSCOM_KEY)
        prev = dict(kv.value) if kv is not None and isinstance(kv.value, dict) else {}
        if str(prev.get("username") or "").lower() != username.lower():
            prev = {}
        rec = {"username": username, "ok": ok, "error": None if ok else error, "at": now,
               "failing_since": None if ok else (prev.get("failing_since") if prev.get("ok") is False else None) or now,
               "last_ok_at": now if ok else prev.get("last_ok_at"), "imported": imported if ok else 0}
        if kv is None:
            db.add(KV(key=CHESSCOM_KEY, value=rec))
        else:
            kv.value = rec
        db.commit()


def chesscom_status(db) -> dict:
    """How the last import of the saved Chess.com username ended ("ok": None = not tried yet)."""
    from ..models import KV
    from . import prefs

    user = (prefs.get_prefs(db).get("chesscom_username") or "").strip()
    kv = db.get(KV, CHESSCOM_KEY)
    rec = dict(kv.value) if kv is not None and isinstance(kv.value, dict) else {}
    keys = ("ok", "error", "at", "failing_since", "last_ok_at", "imported")
    if not user or str(rec.get("username") or "").lower() != user.lower():
        return {"username": user or None, **{k: None for k in keys}}
    return {"username": user, **{k: rec.get(k) for k in keys}}


def _chesscom(username: str, months: int, analyze: bool) -> None:
    from . import chesscom, prefs
    from .games import import_pgn

    _set(phase="download", current=f"Chess.com: {username}")
    try:
        urls = chesscom.archives(username)[-max(1, months):]
    except Exception as exc:
        _record_chesscom(username, False, str(exc) if isinstance(exc, chesscom.ChessComError)
                         else f"não consegui falar com o Chess.com ({_download_problem(exc)})")
        raise
    new_ids: list[int] = []
    failed: list[str] = []
    imported = 0
    for i, url in enumerate(reversed(urls)):  # newest month first
        if _cancel.is_set():
            return
        _set(phase="download", current=f"Chess.com: {_month_label(url)}", months_done=i, months_total=len(urls))
        try:
            pgn = chesscom.month_pgn(url)
        except Exception as exc:  # one month that fails must not cost the others
            log.warning("Chess.com month %s failed: %s", url, exc)
            failed.append(f"não consegui baixar {_month_label(url)} ({_download_problem(exc)})")
            st = state()
            _set(errors=(st.get("errors") or [])[-9:] + [f"Chess.com: {failed[-1]}"], months_done=i + 1)
            continue
        with SessionLocal() as db:
            names = list({username, *prefs.player_names(db)})
            res = import_pgn(db, pgn, None, names, source="chess.com")
            if res["imported"] and username.lower() not in [n.lower() for n in prefs.player_names(db)]:
                prefs.update_prefs(db, {"player_names": ", ".join([*prefs.player_names(db), username])})
        new_ids += res["game_ids"]
        imported += res["imported"]
        st = state()
        _set(imported=st.get("imported", 0) + res["imported"], months_done=i + 1,
             duplicates=st.get("duplicates", 0) + res["duplicates"])
    every_month_failed = bool(urls) and len(failed) == len(urls)
    _record_chesscom(username, not every_month_failed, failed[0] if every_month_failed else None, imported)
    if analyze and new_ids:
        with SessionLocal() as db:
            ids = [gid for gid in pending_ids(db) if gid in set(new_ids)]
        with _lock:
            _append(_tasks(ids, None, two_pass=True))
            _state["total"] = _state.get("done", 0) + sum(1 for t in _queue if t[0] == "analyze")
