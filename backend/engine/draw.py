"""Tirage de la variante « Poker 5 cartes » (pôle A).

Chaque joueur a 5 cartes privées, et il n'y a pas de carte commune. Au tour de
tirage, chacun jette de 0 à 5 cartes de sa main et en reçoit autant, face
cachée, de la pioche. Au showdown, la main d'un joueur est exactement ses 5
cartes.

Contrairement à l'ancien échange avec un flop visible, on ne sait pas ce qu'on
va recevoir : le meilleur écart n'est pas celui qui maximise la main
*actuelle*, mais celui qui maximise l'équité *espérée* après tirage. On la
mesure par Monte Carlo, pour les 2^5 = 32 écarts possibles à la fois.

Modèle (une simulation) :
- on mélange le paquet restant (sans notre main ni les cartes mortes) ;
- les premières cartes servent de remplaçantes au héros : pour un écart de k
  cartes, il reçoit les k premières. Tous les écarts voient donc le même
  tirage (nombres aléatoires communs), ce qui rend leur comparaison bien moins
  bruitée que s'ils étaient simulés séparément ;
- chaque adversaire reçoit 5 cartes au hasard puis **tire lui aussi** selon une
  stratégie standard (`opponent_keep`) : il garde ses mains faites, ses paires,
  ses tirages couleur et quinte, sinon sa plus haute carte. Si la pioche est
  vide, on remélange les cartes qu'ils ont jetées, comme à une vraie table.

Hypothèses : on ne tient pas compte de ce que les mises ou le nombre de cartes
tirées par les adversaires révèlent de leur main.
"""

import math
import random
from collections.abc import Sequence
from itertools import combinations

from engine.cards import parse, remaining_deck
from engine.evaluator import STRAIGHT, evaluate_parsed, hand_name

MAX_DRAW = 5
_CAT = 16**5


def discard_options(max_draw: int = MAX_DRAW, n: int = 5) -> list[tuple[int, ...]]:
    """Tous les écarts possibles (indices des cartes jetées), du plus petit au plus grand.

    L'option d'indice 0 est toujours `()` : ne rien jeter (« servi »).
    """
    return [c for k in range(min(max_draw, n) + 1) for c in combinations(range(n), k)]


def opponent_keep(cards: list[tuple[int, int]]) -> list[int]:
    """Indices des cartes que garde un joueur « standard » (stratégie des adversaires simulés).

    Quinte ou mieux : tout. Brelan, double paire, paire : les cartes appariées.
    Sinon 4 cartes à la couleur, puis 4 cartes consécutives, sinon la plus haute carte.
    """
    if evaluate_parsed(cards) // _CAT >= STRAIGHT:
        return [0, 1, 2, 3, 4]
    counts = [0] * 13
    for r, _ in cards:
        counts[r] += 1
    paired = [i for i, (r, _) in enumerate(cards) if counts[r] >= 2]
    if paired:
        return paired
    by_suit: dict[int, list[int]] = {}
    for i, (_, s) in enumerate(cards):
        by_suit.setdefault(s, []).append(i)
    for idx in by_suit.values():
        if len(idx) == 4:
            return idx
    ranks = sorted(range(5), key=lambda i: cards[i][0])  # 5 rangs distincts ici
    for lo in (0, 1):
        window = ranks[lo : lo + 4]
        if cards[window[3]][0] - cards[window[0]][0] == 3:
            return window
    return [ranks[-1]]


class _Stock:
    """Pioche d'une simulation : le paquet mélangé, puis les cartes jetées remélangées."""

    def __init__(self, cards, start, rng):
        self.cards, self.pos, self.rng, self.muck = cards, start, rng, []

    def take(self, k):
        if self.pos + k > len(self.cards):
            rest = self.cards[self.pos :]
            self.rng.shuffle(self.muck)
            self.cards, self.pos, self.muck = rest + self.muck, 0, []
        out = self.cards[self.pos : self.pos + k]
        self.pos += k
        return out


def draw_equity(
    hand: list[str],
    n_opponents: int,
    n_sims: int = 2000,
    can_draw: bool = True,
    dead: Sequence[str] = (),
    max_draw: int = MAX_DRAW,
    seed: int | None = None,
) -> dict:
    """Équité de chaque écart possible et meilleur écart.

    `can_draw=False` : la main est figée (tirage passé), seule l'option « garder » est évaluée.
    `dead` : cartes connues hors jeu (par exemple celles qu'on a déjà jetées).

    Renvoie un dict :
    - `discard`, `discarded`, `kept` : l'écart conseillé (indices, cartes jetées, cartes gardées) ;
    - `share`, `share_ci`, `win`, `tie`, `lose` : équité avec cet écart (comme `equity`) ;
    - `curve` : équité de cet écart contre m adversaires, m = 1..n ;
    - `equity_before` : équité si l'on garde ses 5 cartes ; `gain` = `share - equity_before` ;
    - `hand_name` : main actuelle ; `options` : les 5 meilleurs écarts `{discard, discarded, equity}`.
    """
    if len(hand) != 5:
        raise ValueError("Il faut 5 cartes en main")
    rng = random.Random(seed)
    hero = [parse(c) for c in hand]
    deck = [parse(c) for c in remaining_deck(list(hand) + list(dead))]
    options = discard_options(max_draw) if can_draw else [()]
    reserve = max(len(o) for o in options)
    if 5 * n_opponents + reserve > len(deck):
        raise ValueError("pas assez de cartes dans le paquet pour autant d'adversaires")
    kept = [[hero[i] for i in range(5) if i not in o] for o in options]
    n_opt, n = len(options), n_opponents

    totals = [[0.0] * n for _ in range(n_opt)]  # part du pot contre m adversaires
    wins, ties, sq = [0] * n_opt, [0] * n_opt, [0.0] * n_opt
    best = [0] * n  # meilleure main parmi les m+1 premiers adversaires
    n_best = [0] * n

    for _ in range(n_sims):
        rng.shuffle(deck)
        repl = deck[:reserve]
        stock = _Stock(deck, reserve + 5 * n, rng)
        b, nb = -1, 0
        for i in range(n):
            opp = deck[reserve + 5 * i : reserve + 5 * i + 5]
            keep = opponent_keep(opp)
            if len(keep) < 5:
                stock.muck += [c for j, c in enumerate(opp) if j not in keep]
                opp = [opp[j] for j in keep] + stock.take(5 - len(keep))
            s = evaluate_parsed(opp)
            if s > b:
                b, nb = s, 1
            elif s == b:
                nb += 1
            best[i], n_best[i] = b, nb

        for j in range(n_opt):
            k = 5 - len(kept[j])
            s = evaluate_parsed(kept[j] + repl[:k])
            t = totals[j]
            for m in range(n):
                if s > best[m]:
                    t[m] += 1
                elif s == best[m]:
                    t[m] += 1 / (n_best[m] + 1)
                else:  # battu par l'un des m+1 premiers : battu aussi au-delà
                    break
            if s > best[n - 1]:
                wins[j] += 1
                sq[j] += 1
            elif s == best[n - 1]:
                ties[j] += 1
                sq[j] += 1 / (n_best[n - 1] + 1) ** 2

    share = [totals[j][n - 1] / n_sims for j in range(n_opt)]
    # meilleur écart ; à égalité, le premier, donc celui qui jette le moins de cartes
    jb = max(range(n_opt), key=lambda j: share[j])
    mean = share[jb]
    var = max(sq[jb] / n_sims - mean * mean, 0.0)
    ranked = sorted(range(n_opt), key=lambda j: -share[j])[:5]
    return {
        "discard": list(options[jb]),
        "discarded": [hand[i] for i in options[jb]],
        "kept": [hand[i] for i in range(5) if i not in options[jb]],
        "share": mean,
        "share_ci": 1.96 * math.sqrt(var / n_sims),
        "win": wins[jb] / n_sims,
        "tie": ties[jb] / n_sims,
        "lose": (n_sims - wins[jb] - ties[jb]) / n_sims,
        "curve": [x / n_sims for x in totals[jb]],
        "equity_before": share[0],
        "gain": mean - share[0],
        "hand_name": hand_name(list(hand)),
        "options": [
            {"discard": list(options[j]), "discarded": [hand[i] for i in options[j]], "equity": share[j]}
            for j in ranked
        ],
    }


def best_draw(
    hand: list[str],
    n_opponents: int = 1,
    n_sims: int = 600,
    max_draw: int = MAX_DRAW,
    dead: Sequence[str] = (),
    seed: int | None = None,
) -> list[int]:
    """Indices des cartes à jeter (raccourci pour les bots)."""
    return draw_equity(hand, n_opponents, n_sims, True, dead, max_draw, seed)["discard"]
