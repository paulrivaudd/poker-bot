"""Variantes de poker proposées par l'application (pôle A).

Les deux variantes partagent **tout** le reste du projet : le même évaluateur
de mains, le même Monte Carlo, le même module décision, le même moteur
d'enchères, la même API et le même front-end. Seule cette table change.

- `holdem` — Texas Hold'em No-Limit. 2 cartes privées par joueur et un board
  commun de 5 cartes qui se dévoile en trois rues (flop, turn, river). La main
  d'un joueur est la meilleure combinaison de 5 cartes parmi ses 2 cartes et
  les 5 du board.

- `draw` — « Poker 5 cartes » (five-card draw). Chaque joueur reçoit 5 cartes
  privées, et il n'y a **aucune carte commune**. Au tour de tirage, chacun à
  son tour jette de 0 à 5 cartes de sa main et en reçoit autant de la pioche,
  face cachée : les autres voient combien il en prend, pas lesquelles. Au
  showdown, la main d'un joueur est exactement ses 5 cartes. Déroulement :
  donne → enchères → tirage → enchères → showdown, soit 2 tours d'enchères.
  Pour jouer avec plusieurs tirages, il suffit d'ajouter des rues `draw2`, ...
  à `streets` et `draw_streets`.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Variant:
    key: str
    name: str
    n_hole: int  # cartes privées par joueur
    final_board: int  # cartes communes comptant dans la main de chacun
    board_sizes: tuple[int, ...]  # tailles de `board` acceptées par /api/analyze
    streets: tuple[str, ...]  # rues successives d'une main
    draw_streets: tuple[str, ...]  # rues qui commencent par un tour de tirage
    max_players: int  # limité par le paquet (voir contrats.md)
    max_draw: int = 0  # cartes qu'on peut jeter et remplacer en une fois

    @property
    def max_opponents(self) -> int:
        return self.max_players - 1


VARIANTS: dict[str, Variant] = {
    "holdem": Variant(
        key="holdem",
        name="Texas Hold'em",
        n_hole=2,
        final_board=5,
        board_sizes=(0, 3, 4, 5),
        streets=("preflop", "flop", "turn", "river"),
        draw_streets=(),
        max_players=10,
        max_draw=0,
    ),
    "draw": Variant(
        key="draw",
        name="Poker 5 cartes",
        n_hole=5,
        final_board=0,
        board_sizes=(0,),
        streets=("deal", "draw"),
        draw_streets=("draw",),
        max_players=7,
        max_draw=5,
    ),
}
DEFAULT_VARIANT = "holdem"


def get(key: str | None) -> Variant:
    """Variante demandée. Lève `KeyError` si elle est inconnue."""
    return VARIANTS[key or DEFAULT_VARIANT]
