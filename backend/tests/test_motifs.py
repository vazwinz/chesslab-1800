"""One sentence for why a move fails, from the line that punishes it. Moves are wrapped in [[ ]]
so the screen can show them in the owner's notation."""
from __future__ import annotations

from app.services import motifs


def test_mate():
    fen = "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2"  # 1. f3 e5, White to move
    assert motifs.describe(fen, ["g2g4", "d8h4"]) == "Depois de [[g4]], ele dá mate em 1."


def test_hanging_piece():
    fen = "4k3/8/2p5/8/8/2N5/8/4K3 w - - 0 1"
    assert motifs.describe(fen, ["c3d5", "c6d5"]) == "Depois de [[Nd5]], ele captura o cavalo em d5."


def test_fork():
    fen = "4k3/8/8/8/3n4/8/7P/R3K3 w - - 0 1"
    assert motifs.describe(fen, ["h2h3", "d4c2"]) == "Depois de [[h3]], [[Nc2+]] ataca o rei e a torre ao mesmo tempo."


def test_pin():
    fen = "4kb2/8/8/8/8/8/3N3P/4K3 w - - 0 1"
    assert motifs.describe(fen, ["h2h3", "f8b4"]) == "Depois de [[Bb4]], seu cavalo fica cravado."


def test_quiet_line_has_no_motif():
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert motifs.describe(fen, ["e2e4", "e7e5"]) is None


def test_a_broken_line_has_no_motif():
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert motifs.describe(fen, []) is None
    assert motifs.describe(fen, ["e2e5"]) is None


# ------------------------------------------------------------------ why the best move is the best
def test_best_move_that_mates():
    fen = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
    assert motifs.why_best(fen, ["d1d8"], None) == "[[Rd8#]] dá mate."


def test_best_move_that_wins_material():
    fen = "4k3/8/8/3n4/8/2N5/8/4K3 w - - 0 1"  # the knight on d5 has no defender
    assert motifs.why_best(fen, ["c3d5"], None) == "[[Nxd5]] ganha o cavalo em d5."


def test_best_move_that_saves_an_attacked_piece():
    fen = "4k3/8/8/8/8/2n5/8/3QK3 w - - 0 1"
    assert motifs.why_best(fen, ["d1d4"], "c3d1") == "[[Qd4]] tira a dama do ataque do cavalo."


def test_best_move_that_stops_a_threat():
    fen = "r3k3/8/8/8/8/8/5PPP/6K1 w - - 0 1"  # Black threatens Ra1#
    assert motifs.why_best(fen, ["h2h3"], "a8a1") == "[[h3]] tira a ameaça de [[Ra1#]]."


def test_a_quiet_best_move_has_no_sentence():
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert motifs.why_best(fen, ["e2e4", "e7e5"], None) is None


def test_best_move_that_forks():
    fen = "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1"
    assert motifs.why_best(fen, ["b5c7"], None) == "[[Nc7+]] ataca o rei e a torre ao mesmo tempo."


def test_best_move_that_attacks_a_bigger_piece():
    fen = "4k3/8/8/3q4/8/1P6/2P5/4K3 w - - 0 1"  # c4 hits the queen and b3 defends it
    assert motifs.why_best(fen, ["c2c4"], None) == "[[c4]] ataca a dama."


def test_an_attack_that_just_loses_the_piece_is_no_reason():
    fen = "4k3/8/8/3q4/8/8/2P5/4K3 w - - 0 1"  # nothing defends c4: the queen takes it
    assert motifs.why_best(fen, ["c2c4"], None) is None


# ------------------------------------------------------------------ with the scores, when no motif fits
QUIET = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def test_a_wrong_move_that_still_keeps_you_better_is_not_called_lost():
    s = motifs.explain_wrong(QUIET, ["e2e4", "e7e5"], best_cp=400, user_cp=320, best_san="d4")
    assert s == "Com [[e4]] você continua melhor, mas com menos vantagem que com [[d4]]."


def test_a_wrong_move_by_what_it_does_to_the_score():
    def say(best, user):
        return motifs.explain_wrong(QUIET, ["e2e4", "e7e5"], best_cp=best, user_cp=user, best_san="d4")

    assert say(200, 0) == "Depois de [[e4]], a vantagem some e o jogo fica igual."
    assert say(200, -300) == "Depois de [[e4]], ele responde [[e5]] e a vantagem passa para ele."
    assert say(0, -300) == "Depois de [[e4]], ele responde [[e5]] e fica melhor."
    assert say(-300, -600) == "Depois de [[e4]], ele responde [[e5]] e você fica ainda pior."
    assert say(50, -100) == "Depois de [[e4]], você fica um pouco pior."
    assert say(120, -20) == "Depois de [[e4]], o jogo fica igual."
    assert say(0, -9995) == "Depois de [[e4]], ele tem mate forçado."
    assert say(9990, 400) == "Com [[e4]] você continua melhor, mas [[d4]] levava a mate."


def test_a_motif_comes_before_the_score():
    fen = "4k3/8/2p5/8/8/2N5/8/4K3 w - - 0 1"
    s = motifs.explain_wrong(fen, ["c3d5", "c6d5"], best_cp=0, user_cp=-300, best_san="Kd2")
    assert s == "Depois de [[Nd5]], ele captura o cavalo em d5."


def test_the_best_move_by_the_score_when_no_motif_fits():
    def say(best):
        return motifs.explain_best(QUIET, ["e2e4", "e7e5"], None, best_cp=best)

    assert say(9990) == "[[e4]] leva a mate."
    assert say(500) == "Com [[e4]] você fica bem melhor."
    assert say(200) == "Com [[e4]] você fica melhor."
    assert say(0) == "[[e4]] mantém o jogo equilibrado."
    assert say(-400) == "[[e4]] é a defesa que mais resiste."
    assert motifs.explain_best("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", ["d1d8"], None, best_cp=9999) == "[[Rd8#]] dá mate."
