"""Validation des entrées (pôle C) : tout ce qui entre passe par api/validation.py."""
import pytest

from api.validation import ValidationError, parse_analyze_request, parse_new_game_request

DUO = [{"name": "Moi"}, {"name": "Bot", "bot": True}]


def test_new_game_valeurs_par_defaut():
    r = parse_new_game_request({"players": DUO})
    assert r == {"variant": "holdem", "seats": [("Moi", False), ("Bot", True)],
                 "stack": 1000, "small_blind": 5, "big_blind": 10}


def test_new_game_noms_tronques_et_par_defaut():
    r = parse_new_game_request({"players": [{"name": "x" * 40}, {}], "variant": "draw"})
    assert r["variant"] == "draw"
    assert r["seats"] == [("x" * 16, False), ("Joueur 2", False)]


@pytest.mark.parametrize("data", [
    None,                                                       # pas un objet JSON
    {"players": DUO, "variant": "omaha"},                       # variante inconnue
    {"players": "Moi"},                                         # players pas une liste
    {"players": [{"name": "Seul"}]},                            # un seul joueur
    {"players": [{}] * 8, "variant": "draw"},                   # 8 > max_players en 5 cartes
    {"players": ["Moi", "Bot"]},                                # joueurs qui ne sont pas des objets
    {"players": DUO, "stack": "beaucoup"},                      # tapis non numérique
    {"players": DUO, "small_blind": None},                      # blinde non numérique
    {"players": DUO, "stack": 0},                               # tapis nul
    {"players": DUO, "small_blind": 20, "big_blind": 10},       # petite > grosse
    {"players": DUO, "stack": 100, "big_blind": 100},           # grosse blinde = tapis
])
def test_new_game_refuse(data):
    with pytest.raises(ValidationError):
        parse_new_game_request(data)


def test_analyze_variante_inconnue():
    with pytest.raises(ValidationError, match="Variante inconnue"):
        parse_analyze_request({"variant": "omaha", "hand": ["As", "Ks"]})
