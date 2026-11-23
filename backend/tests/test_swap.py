"""Variante « Échange 5 cartes » : moteur d'échange et équité à 5 cartes."""
import pytest

from engine import best_swap, equity, equity_curve, evaluate, swap_options
from engine.variants import VARIANTS

MC5 = {"n_hole": 5, "final_board": 0}


def test_nombre_d_echanges_possibles():
    opts = swap_options(["As", "2d", "7h", "9c", "Kd"], ["Ah", "Ac", "3s"])
    assert len(opts) == 56                      # 1 + C(5,1)C(3,1) + C(5,2)C(3,2) + C(5,3)C(3,3)
    assert opts[0]["give"] == [] and opts[0]["take"] == []   # garder : toujours en premier


def test_echange_conserve_les_cartes():
    hand, flop = ["As", "2d", "7h", "9c", "Kd"], ["Ah", "Ac", "3s"]
    avant = sorted(hand + flop)
    for o in swap_options(hand, flop):
        assert len(o["hand"]) == 5 and len(o["flop"]) == 3
        assert sorted(o["hand"] + o["flop"]) == avant   # aucune carte créée ni perdue


def test_meilleur_echange_prend_les_as():
    s = best_swap(["As", "2d", "7h", "9c", "Kd"], ["Ah", "Ac", "3s"])
    assert sorted(s["taken"]) == ["Ac", "Ah"]
    assert s["hand_name_before"] == "Carte haute" and s["hand_name"] == "Brelan"
    assert s["gain_score"] > 0
    assert sorted(s["hand"] + s["flop"]) == sorted(["As", "2d", "7h", "9c", "Kd", "Ah", "Ac", "3s"])


def test_meilleur_echange_garde_une_main_imbattable():
    s = best_swap(["As", "Ad", "Ah", "Ac", "Ks"], ["2c", "3c", "4c"])
    assert s["give"] == [] and s["take"] == [] and s["gain_score"] == 0
    assert s["hand_name"] == "Carré"


def test_meilleur_echange_est_bien_le_maximum():
    hand, flop = ["Ts", "Js", "2d", "Qs", "7c"], ["Ks", "As", "9h"]
    s = best_swap(hand, flop)
    meilleur = max(evaluate(o["hand"]) for o in swap_options(hand, flop))
    assert evaluate(s["hand"]) == meilleur
    assert s["hand_name"] == "Quinte flush"      # on complète la quinte flush royale


def test_pas_d_echange_sans_flop():
    assert best_swap(["As", "Ad", "Ah", "Kc", "Kd"], []) is None
    assert best_swap(["As", "Ad"], ["2c", "3c", "4c"]) is None


def test_equite_a_cinq_cartes():
    fort = equity(["As", "Ad", "Ah", "Ac", "Ks"], [], 2, 2000, seed=1, dead=["2c", "3c", "4c"], **MC5)
    faible = equity(["2s", "3d", "5h", "7c", "9d"], [], 2, 2000, seed=1, dead=["2c", "3c", "4c"], **MC5)
    assert fort["share"] > 0.95 > faible["share"]
    assert abs(fort["win"] + fort["tie"] + fort["lose"] - 1) < 1e-9


def test_equite_decroit_avec_le_nombre_d_adversaires():
    curve = equity_curve(["As", "Ad", "Ks", "Kd", "Qs"], [], 4, 2000, seed=2,
                         dead=["2c", "3c", "4c"], **MC5)
    assert len(curve) == 4
    assert all(curve[i] >= curve[i + 1] - 1e-9 for i in range(3))


def test_le_flop_n_est_pas_distribue_aux_adversaires():
    """Les cartes passées dans `dead` sortent du paquet : personne ne peut les recevoir."""
    flop = ["Ah", "Ac", "Ad"]
    eq = equity(["Ks", "Kd", "Kh", "Kc", "Qs"], [], 3, 1500, seed=3, dead=flop, **MC5)
    assert eq["share"] > 0.99   # aucun adversaire ne peut avoir de carré d'as


def test_trop_d_adversaires_pour_le_paquet():
    with pytest.raises(ValueError):
        equity(["As", "Ad", "Ah", "Kc", "Kd"], [], 10, 10, **MC5)


def test_table_des_variantes():
    v = VARIANTS["swap"]
    assert v.n_hole == 5 and v.final_board == 0 and v.max_swap == 3 and v.swap_flop == 3
    assert v.max_opponents == 8
    # le paquet doit suffire pour une table pleine, dans les deux variantes
    for w in VARIANTS.values():
        assert w.n_hole * w.max_players + max(w.swap_flop, w.final_board) <= 52
