"""Validation des entrées de l'API (pôle C)."""

from collections.abc import Sequence

from engine.cards import is_valid_card
from engine.variants import Variant
from engine.variants import get as get_variant


class ValidationError(ValueError):
    pass


def _variant(data: dict) -> Variant:
    """Variante demandée (défaut : DEFAULT_VARIANT)."""
    key = data.get("variant")
    try:
        return get_variant(key)
    except KeyError:
        raise ValidationError(f"Variante inconnue : {key!r}") from None


def _enumerate(sizes: Sequence[int]) -> str:
    return ", ".join(str(s) for s in sizes[:-1]) + f" ou {sizes[-1]}"


def parse_analyze_request(data: object) -> dict:
    if not isinstance(data, dict):
        raise ValidationError("Corps JSON attendu")

    v = _variant(data)

    hand = data.get("hand")
    board = data.get("board", [])
    if not isinstance(hand, list) or len(hand) != v.n_hole:
        raise ValidationError(f"La main doit contenir {v.n_hole} cartes")
    if not isinstance(board, list) or len(board) not in v.board_sizes:
        if v.board_sizes == (0,):
            raise ValidationError(f"Pas de cartes communes en « {v.name} »")
        raise ValidationError(f"Le board doit contenir {_enumerate(v.board_sizes)} cartes")
    # Poker 5 cartes : cartes connues hors jeu (celles qu'on a jetées au tirage), facultatif
    dead = data.get("dead", []) if v.draw_streets else []
    if not isinstance(dead, list) or len(dead) > 10:
        raise ValidationError("dead doit être une liste d'au plus 10 cartes")

    known = hand + board + dead
    for c in known:
        if not is_valid_card(c):
            raise ValidationError(f"Carte invalide : {c!r}")
    if len(set(known)) != len(known):
        raise ValidationError("Carte en double")

    try:
        n_opponents = int(data.get("n_opponents", 1))
        pot = float(data.get("pot", 0))
        to_call = float(data.get("to_call", 0))
        n_sims = int(data.get("n_sims", 10000))
        fold_equity = float(data.get("fold_equity", 0.3))
        raise_size = data.get("raise_size")
        raise_size = None if raise_size in (None, "") else float(raise_size)
        players_behind = int(data.get("players_behind", 0))
        effective_stack = data.get("effective_stack")
        effective_stack = None if effective_stack in (None, "") else float(effective_stack)
        implied_fraction = float(data.get("implied_fraction", 0.5))
    except (TypeError, ValueError):
        raise ValidationError("Paramètres numériques invalides") from None
    # Poker 5 cartes : `False` = le tirage est passé, la main est figée
    can_draw = bool(data.get("can_draw", True))

    if not 1 <= n_opponents <= v.max_opponents:
        raise ValidationError(f"n_opponents doit être entre 1 et {v.max_opponents}")
    if pot < 0 or to_call < 0:
        raise ValidationError("pot et to_call doivent être positifs")
    if not 1 <= n_sims <= 200_000:
        raise ValidationError("n_sims doit être entre 1 et 200000")

    if not 0 <= fold_equity <= 1:
        raise ValidationError("fold_equity doit être entre 0 et 1")
    if raise_size is not None and raise_size <= to_call:
        raise ValidationError("raise_size doit être supérieur à to_call")
    if not 0 <= players_behind <= n_opponents:
        raise ValidationError("players_behind doit être entre 0 et n_opponents")
    if effective_stack is not None and effective_stack < 0:
        raise ValidationError("effective_stack doit être positif")
    if not 0 <= implied_fraction <= 1:
        raise ValidationError("implied_fraction doit être entre 0 et 1")

    return {
        "variant": v.key,
        "hand": hand,
        "board": board,
        "n_opponents": n_opponents,
        "can_draw": can_draw,
        "dead": dead,
        "pot": pot,
        "to_call": to_call,
        "n_sims": n_sims,
        "raise_size": raise_size,
        "fold_equity": fold_equity,
        "players_behind": players_behind,
        "effective_stack": effective_stack,
        "implied_fraction": implied_fraction,
    }


MAX_NAME = 16


def parse_new_game_request(data: object) -> dict:
    """Paramètres de POST /api/game/new : variante, sièges, tapis et blindes."""
    if not isinstance(data, dict):
        raise ValidationError("Corps JSON attendu")
    v = _variant(data)

    players = data.get("players")
    if not isinstance(players, list) or not 2 <= len(players) <= v.max_players:
        raise ValidationError(f"Il faut entre 2 et {v.max_players} joueurs pour « {v.name} »")
    if not all(isinstance(p, dict) for p in players):
        raise ValidationError("Chaque joueur doit être un objet {name, bot}")
    seats = [
        (str(p.get("name") or f"Joueur {i + 1}")[:MAX_NAME], bool(p.get("bot")))
        for i, p in enumerate(players)
    ]

    try:
        stack = int(data.get("stack", 1000))
        sb = int(data.get("small_blind", 5))
        bb = int(data.get("big_blind", 2 * sb))
    except (TypeError, ValueError):
        raise ValidationError("Paramètres numériques invalides") from None
    if not (stack > 0 and 0 < sb <= bb < stack):
        raise ValidationError("Il faut 0 < petite blinde ≤ grosse blinde < tapis")

    return {"variant": v.key, "seats": seats, "stack": stack, "small_blind": sb, "big_blind": bb}
