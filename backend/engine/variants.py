"""Variantes de poker proposées par l'application (pôle A).

Les deux variantes partagent **tout** le reste du projet : le même évaluateur
de mains, le même Monte Carlo, le même module décision, le même moteur
d'enchères, la même API et le même front-end. Seule cette table change.

- `holdem` — Texas Hold'em No-Limit. 2 cartes privées par joueur et un board
  commun de 5 cartes qui se dévoile en trois rues (flop, turn, river). La main
  d'un joueur est la meilleure combinaison de 5 cartes parmi ses 2 cartes et
  les 5 du board.

- `swap` — « Échange 5 cartes ». Chaque joueur reçoit 5 cartes privées et un
  flop commun de 3 cartes est posé face visible au centre. À chaque tour
  d'échange, et à son tour, un joueur donne de 0 à 3 cartes de sa main contre
  autant de cartes du flop : le flop reste donc toujours à 3 cartes, et ce
  qu'un joueur jette devient visible et disponible pour les suivants. Au
  showdown, la main d'un joueur est exactement ses 5 cartes (le flop ne compte
  pour personne). Déroulement : donne → enchères → échange → enchères →
  échange → enchères → showdown, soit 3 tours d'enchères.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Variant:
    key: str
    name: str
    n_hole: int                     # cartes privées par joueur
    final_board: int                # cartes communes comptant dans la main de chacun
    board_sizes: tuple[int, ...]    # tailles de `board` acceptées par /api/analyze
    streets: tuple[str, ...]        # rues successives d'une main
    swap_streets: tuple[str, ...]   # rues ouvrant une phase d'échange
    max_players: int                # limité par le paquet : n_hole * joueurs + swap_flop <= 52
    max_swap: int = 0               # cartes échangeables en une fois
    swap_flop: int = 0              # cartes communes posées à la donne, pour les seuls échanges

    @property
    def max_opponents(self) -> int:
        return self.max_players - 1


VARIANTS: dict[str, Variant] = {
    "holdem": Variant(
        key="holdem", name="Texas Hold'em", n_hole=2, final_board=5,
        board_sizes=(0, 3, 4, 5),
        streets=("preflop", "flop", "turn", "river"), swap_streets=(),
        max_players=10, max_swap=0,
    ),
    "swap": Variant(
        key="swap", name="Échange 5 cartes", n_hole=5, final_board=0,
        board_sizes=(0, 3),
        streets=("deal", "swap1", "swap2"), swap_streets=("swap1", "swap2"),
        max_players=9, max_swap=3, swap_flop=3,
    ),
}
DEFAULT_VARIANT = "holdem"


def get(key: str | None) -> Variant:
    """Variante demandée. Lève `KeyError` si elle est inconnue."""
    return VARIANTS[key or DEFAULT_VARIANT]
