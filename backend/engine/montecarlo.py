"""Calcul d'équité par Monte Carlo (pôle A).

Le même code sert aux deux variantes (voir `engine/variants.py`), via trois
paramètres dont les valeurs par défaut sont celles du Hold'em :

- `n_hole`      : cartes privées de chaque adversaire (2 au Hold'em, 5 en Échange) ;
- `final_board` : cartes communes comptant dans la main de tout le monde
                  (5 au Hold'em, 0 en Échange) ; celles qui manquent sont tirées ;
- `dead`        : cartes connues qui ne comptent dans la main de personne et sont
                  simplement retirées du paquet. C'est le flop d'échange de la
                  variante Échange, où la main d'un joueur est ses 5 cartes seules.
"""
import math
import random

from engine.cards import parse, remaining_deck
from engine.evaluator import evaluate_parsed


def _setup(hand, board, dead, n_opponents, n_hole, final_board):
    """Prépare le tirage : héros, board connu, paquet restant, cartes à tirer."""
    n_board = final_board - len(board)
    if n_board < 0:
        raise ValueError("board plus grand que ce que la variante autorise")
    hero = [parse(c) for c in hand]
    known_board = [parse(c) for c in board]
    deck = [parse(c) for c in remaining_deck(list(hand) + list(board) + list(dead))]
    n_draw = n_hole * n_opponents + n_board
    if n_draw > len(deck):
        raise ValueError("pas assez de cartes dans le paquet pour autant d'adversaires")
    return hero, known_board, deck, n_board, n_draw


def equity(hand: list[str], board: list[str], n_opponents: int,
           n_sims: int = 10000, seed: int | None = None,
           n_hole: int = 2, final_board: int = 5, dead: list[str] = ()) -> dict:
    """Probabilités win / tie / lose du héros contre n adversaires à mains aléatoires.

    `share` = part moyenne du pot gagnée (gère les partages à plusieurs).
    `share_ci` = demi-largeur de l'intervalle de confiance à 95 % sur `share`.
    """
    rng = random.Random(seed)
    hero, known_board, deck, n_board, n_draw = _setup(
        hand, board, dead, n_opponents, n_hole, final_board)

    win = tie = 0
    share = 0.0
    share_sq = 0.0
    for _ in range(n_sims):
        drawn = rng.sample(deck, n_draw)
        full_board = known_board + drawn[:n_board]
        hero_score = evaluate_parsed(hero + full_board)

        best_opp = -1
        n_best = 0
        for i in range(n_opponents):
            j = n_board + n_hole * i
            s = evaluate_parsed(drawn[j:j + n_hole] + full_board)
            if s > best_opp:
                best_opp, n_best = s, 1
            elif s == best_opp:
                n_best += 1

        if hero_score > best_opp:
            win += 1
            share += 1
            share_sq += 1
        elif hero_score == best_opp:
            tie += 1
            x = 1 / (n_best + 1)
            share += x
            share_sq += x * x

    mean = share / n_sims
    var = max(share_sq / n_sims - mean * mean, 0.0)
    return {
        "win": win / n_sims,
        "tie": tie / n_sims,
        "lose": (n_sims - win - tie) / n_sims,
        "share": mean,
        "share_ci": 1.96 * math.sqrt(var / n_sims),
    }


def equity_curve(hand: list[str], board: list[str], n_opponents: int,
                 n_sims: int = 5000, seed: int | None = None,
                 n_hole: int = 2, final_board: int = 5, dead: list[str] = ()) -> list[float]:
    """Équité (part du pot) contre m adversaires, pour m = 1..n, en une seule passe.

    À chaque tirage on compare le héros aux m premiers adversaires tirés :
    les m premières mains d'un tirage de n mains forment un tirage de m mains.
    Renvoie une liste `curve` avec curve[m - 1] = équité contre m adversaires.
    """
    rng = random.Random(seed)
    hero, known_board, deck, n_board, n_draw = _setup(
        hand, board, dead, n_opponents, n_hole, final_board)
    totals = [0.0] * n_opponents

    for _ in range(n_sims):
        drawn = rng.sample(deck, n_draw)
        full_board = known_board + drawn[:n_board]
        hero_score = evaluate_parsed(hero + full_board)
        best, n_best = -1, 0
        for i in range(n_opponents):
            j = n_board + n_hole * i
            s = evaluate_parsed(drawn[j:j + n_hole] + full_board)
            if s > best:
                best, n_best = s, 1
            elif s == best:
                n_best += 1
            if hero_score > best:
                totals[i] += 1
            elif hero_score == best:
                totals[i] += 1 / (n_best + 1)
            else:  # battu par l'un des i+1 premiers : battu aussi pour tout m > i
                break
    return [t / n_sims for t in totals]
