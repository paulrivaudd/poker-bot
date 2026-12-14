"""Joueurs ordinateur : ils décident avec le moteur du projet (Monte Carlo + module décision).

`bot_action(game)` renvoie un dict d'arguments à passer tel quel à `Game.act` :
`game.act(**bot_action(game))`. Pendant un tour de tirage (Poker 5 cartes),
c'est `{"action": "draw", "discard": [...]}` ; sinon une action d'enchères
classique.
"""

import random
from typing import TYPE_CHECKING

from decision import analyze
from engine import draw_equity, equity_curve

if TYPE_CHECKING:
    from game.table import Game


def draws_left(game: "Game") -> bool:
    """Poker 5 cartes : reste-t-il un tirage à venir pour ce joueur dans cette main ?"""
    v = game.v
    if not v.draw_streets or game.street not in v.streets:
        return False
    if game.phase == "draw":
        return True
    later = v.streets[v.streets.index(game.street) + 1 :]
    return any(s in v.draw_streets for s in later)


def bot_action(game: "Game", n_sims: int = 400, rng: random.Random | None = None) -> dict:
    rng = rng or random.Random()
    i = game.current
    legal = game.legal()
    assert i is not None and legal is not None, "aucun joueur n'a la parole"
    p = game.players[i]
    v = game.v

    n_opp = sum(1 for j, q in enumerate(game.players) if q.in_hand and j != i)
    n_opp = max(1, n_opp)

    # ------------------------------------------------ tour de tirage (Poker 5 cartes)
    if legal["phase"] == "draw":
        d = draw_equity(
            p.hole, n_opp, n_sims, True, p.discards, legal["draw"]["max"], seed=rng.randrange(1 << 30)
        )
        return {"action": "draw", "discard": d["discard"]}

    # ------------------------------------------------ tour d'enchères
    if v.draw_streets:
        # 5 cartes : équité en jouant le meilleur tirage s'il en reste un, main figée sinon
        curve = draw_equity(
            p.hole, n_opp, n_sims, draws_left(game), p.discards, v.max_draw, seed=rng.randrange(1 << 30)
        )["curve"]
    else:
        curve = equity_curve(p.hole, game.board, n_opp, n_sims)
    noise = rng.uniform(-0.05, 0.05)  # un peu d'imprévisibilité
    # Le modèle suppose des mains adverses aléatoires. Or celui qui relance (ou paie une relance)
    # a en moyenne une main plus forte : on rabote l'équité à chaque relance vue sur la rue.
    discount = 0.8**game.n_raises
    curve = [min(1.0, max(0.0, e * discount + noise)) for e in curve]
    eq = curve[-1]

    to_call = legal["call_amount"]
    pot = game.pot
    # adversaires qui parlent encore après le bot sur ce tour
    n = len(game.players)
    behind = sum(1 for k in range(1, n) if (q := game.players[(i + k) % n]).can_act and not q.acted)
    eff = min(
        p.stack, max((q.stack + q.bet for j, q in enumerate(game.players) if q.in_hand and j != i), default=0)
    )
    d = analyze(
        eq,
        pot,
        to_call,
        fold_equity=0.35,
        n_opponents=n_opp,
        players_behind=min(behind, n_opp),
        effective_stack=eff,
        implied_fraction=0.4,
        hand=p.hole if v.key == "holdem" else None,
        board=game.board[: v.final_board],
        equity_curve=curve,
    )
    reco = d["recommendation"]

    # bluff occasionnel
    if reco in ("check", "fold") and legal["raise"] and rng.random() < 0.06:
        reco = "raise"

    # pas de guerre de relances sans une vraie main
    if reco == "raise" and game.n_raises >= 2 and eq < 0.6:
        reco = "call" if d["ev"].get("call", d["ev"].get("check", 0)) > 0 else "fold"

    if reco == "raise" and legal["raise"]:
        r = legal["raise"]
        frac = rng.choice([0.5, 0.66, 1.0]) if eq < 0.8 else rng.choice([1.0, 1.5])
        target = game.current_bet + int(frac * (pot + to_call))
        target = max(r["min"], min(r["max"], target))
        return {"action": "raise", "amount": target}
    if reco == "raise" or reco == "call":
        return {"action": "call"} if legal["call"] else {"action": "check"}
    if reco == "check" or not legal["fold"]:
        return {"action": "check"}
    return {"action": "fold"}
