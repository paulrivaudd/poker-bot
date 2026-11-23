"""Échange main / flop de la variante « Échange 5 cartes » (pôle A).

À son tour, un joueur donne k cartes de sa main (0 <= k <= 3) contre k cartes
du flop commun. Comme sa main vaut exactement ses 5 cartes et qu'il ne reste
aucune carte à venir, l'équité face à des mains adverses aléatoires est une
fonction *croissante* du score de la main : l'échange qui maximise l'équité est
donc celui qui maximise `evaluate`. Il suffit d'énumérer les échanges possibles,
et il n'y en a que

    somme sur k = 0..3 de C(5,k) * C(3,k) = 1 + 15 + 30 + 10 = 56,

donc on les énumère tous. À égalité de score on garde le plus petit échange
(ne rien échanger si cela n'apporte rien).

Hypothèse : on optimise la main de *ce* tour (choix glouton). On néglige le
fait qu'échanger modifie le flop, et donc les échanges possibles au tour
suivant, pour nous comme pour les adversaires. Au dernier tour d'échange, le
choix est exactement optimal.
"""
from itertools import combinations

from engine.evaluator import evaluate, hand_name

MAX_SWAP = 3


def swap_options(hand: list[str], flop: list[str], max_swap: int = MAX_SWAP) -> list[dict]:
    """Tous les échanges possibles, du plus petit au plus grand nombre de cartes.

    Chaque option : `{"give", "take", "hand", "flop", "score"}`, où `give` indexe
    la main et `take` le flop, et `hand`/`flop` sont l'état après échange.
    """
    out = []
    for k in range(min(max_swap, len(hand), len(flop)) + 1):
        for give in combinations(range(len(hand)), k):
            for take in combinations(range(len(flop)), k):
                new_hand, new_flop = list(hand), list(flop)
                for g, t in zip(give, take):
                    new_hand[g], new_flop[t] = new_flop[t], new_hand[g]
                out.append({"give": list(give), "take": list(take),
                            "hand": new_hand, "flop": new_flop,
                            "score": evaluate(new_hand)})
    return out


def best_swap(hand: list[str], flop: list[str], max_swap: int = MAX_SWAP) -> dict | None:
    """Meilleur échange possible, ou `None` si la situation ne s'y prête pas.

    `give`/`take` vides = garder sa main telle quelle.
    `gain_score > 0` = la main s'améliore vraiment.
    """
    if not hand or not flop or len(hand) != 5 or max_swap <= 0:
        return None
    options = swap_options(hand, flop, max_swap)
    best = max(options, key=lambda o: o["score"])  # à égalité : le premier, donc le plus petit k
    before = options[0]["score"]                   # k = 0 : la main actuelle
    return {
        "give": best["give"], "take": best["take"],
        "given": [hand[i] for i in best["give"]],
        "taken": [flop[j] for j in best["take"]],
        "hand": best["hand"], "flop": best["flop"],
        "hand_name": hand_name(best["hand"]),
        "hand_name_before": hand_name(list(hand)),
        "gain_score": best["score"] - before,
    }
