"""One Portuguese sentence for why a move fails, from the line that punishes it (your move, the
opponent's best reply, and what follows). Moves are wrapped in [[ ]] so the screen shows them in
the owner's notation (figurines or letters).

First match wins: a mate in the line; the reply takes a piece you left without enough defence; the
reply attacks two valuable pieces at once (a fork); the reply pins one of your pieces to the king
or the queen. Anything else returns None; explain_wrong then says what the move does to the score.
why_best and explain_best do the same for the best move."""
from __future__ import annotations

import chess

from .engine import MATE_CP
from .judgement import VALUE, see

CLEAR = 150               # centipawns: from here on one side is clearly better
MATE_SOON = MATE_CP - 1000  # a score this high is a forced mate (python-chess: MATE_CP minus the plies)

NAME = {chess.PAWN: "peão", chess.KNIGHT: "cavalo", chess.BISHOP: "bispo", chess.ROOK: "torre",
        chess.QUEEN: "dama", chess.KING: "rei"}
FEMININE = {chess.ROOK, chess.QUEEN}


def _the(piece_type: int) -> str:
    return ("a " if piece_type in FEMININE else "o ") + NAME[piece_type]


def _your(piece_type: int) -> str:
    return ("sua " if piece_type in FEMININE else "seu ") + NAME[piece_type]


def _line(fen: str, ucis: list[str]) -> list[tuple[chess.Board, chess.Move]] | None:
    """(the position before each move, the move), or None when the line is not legal."""
    board, out = chess.Board(fen), []
    for u in ucis:
        try:
            mv = chess.Move.from_uci(u)
        except ValueError:
            return None
        if mv not in board.legal_moves:
            return None
        out.append((board.copy(stack=False), mv))
        board.push(mv)
    return out


def _mate(steps: list[tuple[chess.Board, chess.Move]]) -> int | None:
    """The opponent's mate in the line, in moves of theirs (the moves at odd places are theirs)."""
    for i, (b, mv) in enumerate(steps):
        if i % 2 == 1:
            after = b.copy(stack=False)
            after.push(mv)
            if after.is_checkmate():
                return (i + 1) // 2
    return None


def describe(fen: str, refutation: list[str]) -> str | None:
    steps = _line(fen, refutation or [])
    if not steps or len(steps) < 2:
        return None
    (start, mine), (before_reply, reply) = steps[0], steps[1]
    me = start.turn
    my_san = start.san(mine)
    reply_san = before_reply.san(reply)
    n = _mate(steps)
    if n is not None:
        return f"Depois de [[{my_san}]], ele dá mate em {n}."
    victim = before_reply.piece_at(reply.to_square)
    if victim is not None and victim.color == me and see(before_reply, reply) > 0:
        return f"Depois de [[{my_san}]], ele captura {_the(victim.piece_type)} em {chess.square_name(reply.to_square)}."
    after = before_reply.copy(stack=False)
    after.push(reply)
    attacker = after.piece_at(reply.to_square)
    targets = [after.piece_at(sq) for sq in after.attacks(reply.to_square)]
    targets = [p for p in targets if p is not None and p.color == me
               and (p.piece_type == chess.KING or VALUE[p.piece_type] >= 3)]
    if attacker is not None and len(targets) >= 2:
        a, b = sorted(targets, key=lambda p: (p.piece_type != chess.KING, -VALUE[p.piece_type]))[:2]
        return (f"Depois de [[{my_san}]], [[{reply_san}]] ataca {_the(a.piece_type)} e {_the(b.piece_type)} "
                "ao mesmo tempo.")
    for sq in chess.SQUARES:
        p = after.piece_at(sq)
        if p is None or p.color != me or p.piece_type == chess.KING:
            continue
        if after.is_pinned(me, sq) and not before_reply.is_pinned(me, sq):
            return f"Depois de [[{reply_san}]], {_your(p.piece_type)} fica cravad{'a' if p.piece_type in FEMININE else 'o'}."
    return None


def _safe(board: chess.Board, sq: int) -> bool:
    """The piece on `sq` cannot simply be taken: nothing attacks it, or it is defended and its
    cheapest attacker is worth at least as much (a king never takes a defended piece)."""
    piece = board.piece_at(sq)
    attackers = board.attackers(not piece.color, sq)
    if not attackers:
        return True
    if not board.attackers(piece.color, sq):
        return False
    return min(VALUE[board.piece_at(a).piece_type] for a in attackers) >= VALUE[piece.piece_type]


def _targets(board: chess.Board, sq: int) -> list[chess.Piece]:
    """The enemy pieces the piece on `sq` really threatens: the king, anything worth more than it, or
    an undefended piece (a pawn does not count). The king first, then the most valuable."""
    mover = board.piece_at(sq)
    out = []
    for t in board.attacks(sq):
        p = board.piece_at(t)
        if p is None or p.color == mover.color:
            continue
        if (p.piece_type == chess.KING or VALUE[p.piece_type] > VALUE[mover.piece_type]
                or (VALUE[p.piece_type] >= 3 and not board.attackers(p.color, t))):
            out.append(p)
    return sorted(out, key=lambda p: (p.piece_type != chess.KING, -VALUE[p.piece_type]))


def why_best(fen: str, best_line: list[str], threat: str | None) -> str | None:
    """One sentence for why the best move is the best, from its line and the opponent's threat in the
    position (Error DNA's threat_move, when it was worth something). First match wins: it mates; it
    takes the piece the threat was aimed at out of the attack; it wins material; it attacks two pieces
    at once; it stops the threat; it attacks a piece worth more than the one that moved (or one with
    no defender). The last two only when the piece that moved cannot simply be taken."""
    steps = _line(fen, (best_line or [])[:8])
    if not steps:
        steps = _line(fen, (best_line or [])[:1])
    if not steps:
        return None
    start, best = steps[0]
    san = start.san(best)
    for i, (b, mv) in enumerate(steps):
        if i % 2 == 0:
            after = b.copy(stack=False)
            after.push(mv)
            if after.is_checkmate():
                n = i // 2 + 1
                return f"[[{san}]] dá mate." if n == 1 else f"[[{san}]] leva a mate em {n}."
    t = None
    if threat:
        try:
            t = chess.Move.from_uci(threat)
        except ValueError:
            t = None
    if t is not None and t.to_square == best.from_square:
        moved, attacker = start.piece_at(best.from_square), start.piece_at(t.from_square)
        if moved is not None and attacker is not None and attacker.color != start.turn:
            return f"[[{san}]] tira {_the(moved.piece_type)} do ataque d{'a' if attacker.piece_type in FEMININE else 'o'} {NAME[attacker.piece_type]}."
    victim = start.piece_at(best.to_square)
    if victim is not None and victim.color != start.turn and see(start, best) > 0:
        return f"[[{san}]] ganha {_the(victim.piece_type)} em {chess.square_name(best.to_square)}."
    moved = start.copy(stack=False)
    moved.push(best)
    targets = _targets(moved, best.to_square) if _safe(moved, best.to_square) else []
    if len(targets) >= 2:
        a, b = targets[:2]
        return f"[[{san}]] ataca {_the(a.piece_type)} e {_the(b.piece_type)} ao mesmo tempo."
    if t is not None:
        idle = start.copy(stack=False)
        idle.push(chess.Move.null())
        if t in idle.legal_moves:
            threat_san = idle.san(t)
            after = start.copy(stack=False)
            after.push(best)
            if t not in after.legal_moves:
                if after.is_check():
                    return f"[[{san}]] dá xeque e não deixa ele jogar [[{threat_san}]]."
                return f"[[{san}]] tira a ameaça de [[{threat_san}]]."
            done = after.copy(stack=False)
            done.push(t)
            if not done.is_checkmate() and see(after, t) <= 0:
                was = idle.copy(stack=False)
                was.push(t)
                if was.is_checkmate() or see(idle, t) > 0:  # the threat was real before your move
                    return f"[[{san}]] tira a ameaça de [[{threat_san}]]."
    if targets and targets[0].piece_type != chess.KING:  # a check alone is no reason
        return f"[[{san}]] ataca {_the(targets[0].piece_type)}."
    return None


# ------------------------------------------------------------------ with the scores, when no motif fits
def explain_wrong(fen: str, line: list[str], best_cp: int | None, user_cp: int | None, best_san: str) -> str | None:
    """Why a move is wrong, from its line (the move and the opponent's best answer): the motif when
    there is one, else what it does to the score. Scores are the mover's (centipawns): the best move's
    and this move's. A move that still keeps you clearly better is never called lost."""
    s = describe(fen, line)
    if s is not None:
        return s
    steps = _line(fen, line or [])
    if not steps or best_cp is None or user_cp is None:
        return None
    start, mine = steps[0]
    me = f"[[{start.san(mine)}]]"
    reply = f"[[{steps[1][0].san(steps[1][1])}]]" if len(steps) > 1 else None
    if user_cp <= -MATE_SOON:
        return f"Depois de {me}, ele tem mate forçado."
    if user_cp >= CLEAR:
        if best_cp >= MATE_SOON:
            return f"Com {me} você continua melhor, mas [[{best_san}]] levava a mate."
        return f"Com {me} você continua melhor, mas com menos vantagem que com [[{best_san}]]."
    if user_cp > -CLEAR:
        if best_cp >= CLEAR:
            return f"Depois de {me}, a vantagem some e o jogo fica igual."
        return f"Depois de {me}, você fica um pouco pior." if user_cp < -50 else f"Depois de {me}, o jogo fica igual."
    if best_cp >= CLEAR:
        return f"Depois de {me}, ele responde {reply} e a vantagem passa para ele." if reply \
            else f"Depois de {me}, a vantagem passa para ele."
    if best_cp > -CLEAR:
        return f"Depois de {me}, ele responde {reply} e fica melhor." if reply else f"Depois de {me}, ele fica melhor."
    return f"Depois de {me}, ele responde {reply} e você fica ainda pior." if reply \
        else f"Depois de {me}, você fica ainda pior."


def explain_best(fen: str, best_line: list[str], threat: str | None, best_cp: int | None) -> str | None:
    """Why the best move is the best: its motif (why_best) when there is one, else what it keeps on
    the board, from its score (the mover's, centipawns)."""
    s = why_best(fen, best_line, threat)
    if s is not None or best_cp is None:
        return s
    steps = _line(fen, (best_line or [])[:1])
    if not steps:
        return None
    start, best = steps[0]
    m = f"[[{start.san(best)}]]"
    if best_cp >= MATE_SOON:
        return f"{m} leva a mate."
    if best_cp >= 400:
        return f"Com {m} você fica bem melhor."
    if best_cp >= CLEAR:
        return f"Com {m} você fica melhor."
    if best_cp > -CLEAR:
        return f"{m} mantém o jogo equilibrado."
    return f"{m} é a defesa que mais resiste."
