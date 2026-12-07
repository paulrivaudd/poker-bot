"""Variante « Poker 5 cartes » : stratégie des adversaires simulés et conseil de tirage."""
import pytest

from engine import discard_options, draw_equity, opponent_keep
from engine.cards import parse
from engine.variants import VARIANTS


def keep(cards):
    p = [parse(c) for c in cards]
    return sorted(cards[i] for i in opponent_keep(p))


def test_nombre_d_ecarts_possibles():
    opts = discard_options()
    assert len(opts) == 32 and opts[0] == ()          # 2^5 ; « servi » toujours en premier
    assert len(discard_options(3)) == 1 + 5 + 10 + 10


@pytest.mark.parametrize("main, gardees", [
    (["9s", "Ts", "Js", "Qd", "Kc"], ["9s", "Js", "Kc", "Qd", "Ts"]),   # quinte : servi
    (["Ks", "Kd", "7h", "7c", "2d"], ["7c", "7h", "Kd", "Ks"]),         # double paire
    (["5s", "5d", "5h", "Ac", "2d"], ["5d", "5h", "5s"]),               # brelan
    (["Qs", "Qd", "7h", "4c", "2d"], ["Qd", "Qs"]),                     # paire
    (["As", "9s", "6s", "2s", "Kd"], ["2s", "6s", "9s", "As"]),         # 4 a la couleur
    (["5s", "6d", "7h", "8c", "Kd"], ["5s", "6d", "7h", "8c"]),         # 4 consecutives
    (["2s", "5d", "7h", "9c", "Kd"], ["Kd"]),                           # rien : la plus haute
])
def test_strategie_des_adversaires(main, gardees):
    assert keep(main) == sorted(gardees)


def test_paire_d_as_jette_les_trois_autres():
    d = draw_equity(["As", "Ad", "7h", "9c", "2d"], 1, 2000, seed=1)
    assert sorted(d["discarded"]) == ["2d", "7h", "9c"] and sorted(d["kept"]) == ["Ad", "As"]
    assert d["gain"] > 0 and d["hand_name"] == "Paire"


def test_tirage_couleur_multiway_jette_la_carte_isolee():
    # à 3 adversaires on tire à la couleur ; en heads-up, garder A-K vaut mieux
    d = draw_equity(["As", "9s", "6s", "2s", "Kd"], 3, 2000, seed=2)
    assert d["discarded"] == ["Kd"]
    d = draw_equity(["As", "9s", "6s", "2s", "Kd"], 1, 2000, seed=2)
    assert sorted(d["kept"]) == ["As", "Kd"]


def test_main_faite_reste_servie():
    d = draw_equity(["9h", "Th", "Jh", "Qh", "Kh"], 2, 500, seed=3)
    assert d["discard"] == [] and d["share"] > 0.99 and d["gain"] == 0


def test_main_figee_sans_tirage():
    d = draw_equity(["As", "Ad", "7h", "9c", "2d"], 2, 500, can_draw=False, seed=4)
    assert d["discard"] == [] and d["share"] == d["equity_before"]
    assert len(d["options"]) == 1


def test_probabilites_coherentes_et_courbe_decroissante():
    d = draw_equity(["Js", "Jd", "8h", "4c", "2d"], 4, 1500, seed=5)
    assert abs(d["win"] + d["tie"] + d["lose"] - 1) < 1e-9
    c = d["curve"]
    assert len(c) == 4 and c[-1] == d["share"]
    assert all(c[i] >= c[i + 1] - 1e-9 for i in range(3))
    assert [o["equity"] for o in d["options"]] == sorted((o["equity"] for o in d["options"]), reverse=True)


def test_cartes_mortes_sortent_du_paquet():
    # Les 3 autres as sont morts : impossible de toucher un brelan d'as
    d = draw_equity(["As", "Kd", "7h", "5c", "2d"], 1, 800, can_draw=True,
                    dead=["Ad", "Ah", "Ac"], seed=6)
    assert "As" not in d["kept"] or len(d["kept"]) <= 2


def test_trop_d_adversaires_pour_le_paquet():
    with pytest.raises(ValueError):
        draw_equity(["As", "Ad", "Ah", "Kc", "Kd"], 9, 10)
    with pytest.raises(ValueError):
        draw_equity(["As", "Ad"], 1, 10)


def test_table_des_variantes():
    v = VARIANTS["draw"]
    assert v.n_hole == 5 and v.final_board == 0 and v.max_draw == 5
    assert v.board_sizes == (0,) and v.max_opponents == 6
    assert v.streets == ("deal", "draw") and v.draw_streets == ("draw",)
    # analyse : 5 cartes par adversaire + 5 remplaçantes + 5 en main + 10 mortes au plus
    assert 5 * v.max_opponents + 5 + 5 + 10 <= 52
