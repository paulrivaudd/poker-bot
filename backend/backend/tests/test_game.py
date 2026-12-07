import random

import pytest

from engine.variants import VARIANTS
from game import Game, IllegalAction, bot_action


def heads_up(**kw):
    g = Game([("Alice", False), ("Bob", False)], seed=0, **kw)
    g.start_hand()
    return g


def test_heads_up_bouton_petite_blinde_et_parle_en_premier():
    g = heads_up()
    btn = g.players[g.button]
    assert btn.bet == 5 and g.current == g.button
    assert g.legal()["call_amount"] == 5


def test_fold_donne_le_pot():
    g = heads_up()
    other = 1 - g.button
    g.act("fold")
    assert g.hand_over and g.players[other].stack == 1005
    assert g.players[g.button].stack == 995


def test_option_grosse_blinde():
    g = heads_up()
    g.act("call")
    assert not g.hand_over and g.street == "preflop"  # la BB a encore la parole
    g.act("check")
    assert g.street == "flop" and len(g.board) == 3


def test_relance_minimum():
    g = heads_up()
    with pytest.raises(IllegalAction):
        g.act("raise", 15)  # min = 10 + 10
    g.act("raise", 30)
    assert g.legal()["raise"]["min"] == 50


def test_partie_complete_jusqu_au_showdown():
    g = heads_up()
    g.act("call"); g.act("check")
    for _ in range(3):
        g.act("check"); g.act("check")
    assert g.hand_over and len(g.board) == 5
    assert all(r["hand_name"] for r in g.results)
    assert sum(p.stack for p in g.players) == 2000


def test_pots_annexes():
    g = Game([("A", False), ("B", False), ("C", False)], seed=3)
    g.players[0].stack, g.players[1].stack, g.players[2].stack = 50, 200, 200
    g.button = 2  # bouton -> A (0) ; SB = B ; BB = C
    g.start_hand()
    g.players[0].hole = ["As", "Ah"]
    g.players[1].hole = ["Ks", "Kh"]
    g.players[2].hole = ["2c", "7d"]
    g.deck = ["3d", "8c", "9h", "Jd", "4c", "Qs", "5h", "6s"]  # pop() par la fin
    g.act("allin")            # A : 50
    g.act("allin")            # B : 200
    g.act("call")             # C : suit 200
    assert g.hand_over
    stacks = [p.stack for p in g.players]
    assert stacks[0] == 150                 # pot principal 3 x 50
    assert stacks[1] == 300                 # pot annexe 2 x 150
    assert stacks[2] == 0
    assert sum(stacks) == 450


def test_partage_jeton_impair():
    g = Game([("A", False), ("B", False), ("C", False)], seed=1)
    g.start_hand()
    for p in g.players:
        p.hole = []
    g.players[0].hole, g.players[1].hole, g.players[2].hole = ["2c", "3d"], ["2d", "3c"], ["4h", "5s"]
    g.deck = ["7h", "Ac", "8h", "Kd", "9h", "Qh", "Jh", "Tc"]
    while not g.hand_over:
        p = g.players[g.current]
        g.act("fold" if p.name == "C" and g.legal()["fold"] else ("call" if g.legal()["call"] else "check"))
    assert sum(p.stack for p in g.players) == 3000


def test_conservation_des_jetons_avec_bots():
    rng = random.Random(0)
    for seed in range(40):
        g = Game([(f"P{i}", True) for i in range(rng.randint(2, 6))], stack=200, seed=seed)
        total = sum(p.stack for p in g.players)
        for _ in range(20):
            if g.game_over:
                break
            g.start_hand()
            while not g.hand_over:
                g.act(**bot_action(g, n_sims=20, rng=rng))
            assert sum(p.stack for p in g.players) == total


def test_vue_cache_les_cartes_adverses():
    g = heads_up()
    v = g.view(viewer=0)
    assert v["players"][0]["hole"] and v["players"][1]["hole"] is None
    assert g.view()["players"][0]["hole"] is None


# ---------- variante Poker 5 cartes (tirage dans la pioche) ----------
def draw_table(n=3, **kw):
    g = Game([(f"P{i}", False) for i in range(n)], seed=4, variant="draw", **kw)
    g.start_hand()
    return g


def to_draw(g):
    """Amene la main jusqu'au tour de tirage (tout le monde checke ou suit)."""
    while g.phase != "draw":
        g.act("check" if g.legal()["check"] else "call")


def all_cards(g):
    return [c for p in g.players for c in p.hole] + g.deck + g.muck


def test_draw_donne_cinq_cartes_sans_board():
    g = draw_table()
    assert all(len(p.hole) == 5 for p in g.players)
    assert g.board == [] and g.street == "deal" and g.phase == "bet"
    cartes = [c for p in g.players for c in p.hole]
    assert len(cartes) == len(set(cartes)) == 15


def test_draw_rues_et_phases_dans_l_ordre():
    g = draw_table()
    vus = []
    while not g.hand_over:
        vus.append((g.street, g.phase))
        L = g.legal()
        if L["phase"] == "draw":
            g.act("draw", discard=[])   # tout le monde est servi
        else:
            g.act("check" if L["check"] else "call")
    ordre = [x for i, x in enumerate(vus) if i == 0 or vus[i - 1] != x]
    assert ordre == [("deal", "bet"), ("draw", "draw"), ("draw", "bet")]
    assert g.street == "showdown"


def test_draw_remplace_les_cartes_jetees_par_la_pioche():
    g = draw_table()
    to_draw(g)
    p = g.players[g.current]
    avant = list(p.hole)
    sommet = g.deck[-3:]
    g.act("draw", discard=[0, 2, 4])
    assert p.hole[1] == avant[1] and p.hole[3] == avant[3]          # cartes gardees
    assert sorted([p.hole[0], p.hole[2], p.hole[4]]) == sorted(sommet)   # tirees de la pioche
    assert p.drew == 3 and sorted(p.discards) == sorted([avant[0], avant[2], avant[4]])
    assert len(set(all_cards(g))) == len(all_cards(g)) == 52       # rien de cree ni de perdu
    assert g.board == []


def test_draw_on_peut_jeter_ses_cinq_cartes():
    g = draw_table()
    to_draw(g)
    p = g.players[g.current]
    avant = set(p.hole)
    g.act("draw", discard=[0, 1, 2, 3, 4])
    assert not avant & set(p.hole) and p.drew == 5


def test_draw_pioche_vide_on_remelange_les_cartes_jetees():
    g = Game([(f"P{i}", False) for i in range(7)], seed=1, variant="draw")
    g.start_hand()
    to_draw(g)
    jetees = []
    while g.phase == "draw":                       # 7 joueurs x 5 cartes > 17 cartes en pioche
        p = g.players[g.current]
        jete = list(p.hole)
        g.act("draw", discard=[0, 1, 2, 3, 4])
        assert not set(jete) & set(p.hole)         # on ne recupere jamais ses propres cartes
        jetees.append(jete)
        cartes = all_cards(g)
        assert len(cartes) == len(set(cartes)) == 52
    assert all(len(p.hole) == 5 for p in g.players)


def test_draw_tirages_illegaux():
    g = draw_table()
    to_draw(g)
    for d in ([0, 1, 2, 3, 4, 5], [9], ["x"]):
        with pytest.raises(IllegalAction):
            g.act("draw", discard=d)
    with pytest.raises(IllegalAction):               # on ne mise pas pendant un tirage
        g.act("raise", 100)


def test_draw_pas_de_tirage_pendant_les_encheres():
    g = draw_table()
    assert g.phase == "bet"
    with pytest.raises(IllegalAction):
        g.act("draw", discard=[0])


def test_draw_main_complete_jusqu_au_showdown():
    g = draw_table()
    steps = 0
    while not g.hand_over:
        L = g.legal()
        if L["phase"] == "draw":
            g.act("draw", discard=[0, 1])
        else:
            g.act("check" if L["check"] else "call")
        steps += 1
        assert steps < 200
    assert g.street == "showdown" and all(r["hand_name"] for r in g.results)
    assert sum(p.stack for p in g.players) == 3000
    assert all(len(p.hole) == 5 for p in g.players)
    assert g.hand_cards(g.players[0]) == g.players[0].hole
    assert VARIANTS["draw"].final_board == 0


def test_draw_joueurs_a_tapis_tirent_quand_meme():
    g = Game([("A", False), ("B", False)], stack=20, seed=2, variant="draw")
    g.start_hand()
    g.act("allin")
    g.act("call")
    assert not g.hand_over and g.phase == "draw"   # plus de mise possible, mais on tire
    n = 0
    while not g.hand_over:
        assert g.legal()["phase"] == "draw"
        g.act("stand")
        n += 1
    assert n == 2                                   # 2 joueurs x 1 tirage
    assert sum(p.stack for p in g.players) == 40


def test_draw_fold_donne_le_pot():
    g = draw_table(n=2)
    gagnant = 1 - g.current
    g.act("fold")
    assert g.hand_over and g.players[gagnant].stack > 1000


def test_draw_limite_a_sept_joueurs():
    Game([(f"P{i}", False) for i in range(7)], variant="draw").start_hand()
    with pytest.raises(ValueError):
        Game([(f"P{i}", False) for i in range(8)], variant="draw")
    with pytest.raises(ValueError):
        Game([("A", False), ("B", False)], variant="inconnue")


def test_draw_bots_conservent_les_jetons():
    rng = random.Random(0)
    for seed in range(8):
        g = Game([(f"P{i}", True) for i in range(rng.randint(2, 7))], stack=200,
                 seed=seed, variant="draw")
        total = sum(p.stack for p in g.players)
        for _ in range(8):
            if g.game_over:
                break
            g.start_hand()
            steps = 0
            while not g.hand_over:
                g.act(**bot_action(g, n_sims=20, rng=rng))
                steps += 1
                assert steps < 300
            cartes = all_cards(g)
            assert len(cartes) == len(set(cartes)) == 52
            assert sum(p.stack for p in g.players) == total


def test_draw_bot_garde_son_brelan():
    g = draw_table(n=2)
    to_draw(g)
    p = g.players[g.current]
    p.hole = ["As", "Ad", "Ah", "7c", "2d"]
    a = bot_action(g, n_sims=200, rng=random.Random(1))
    assert a["action"] == "draw" and set(a["discard"]) <= {3, 4} and a["discard"]


def test_draw_vue_annonce_la_variante():
    g = draw_table()
    v = g.view(viewer=0)
    assert v["variant"] == "draw" and v["n_hole"] == 5 and v["max_draw"] == 5
    assert v["phase"] == "bet" and len(v["players"][0]["hole"]) == 5 and v["board"] == []
    assert v["players"][1]["hole"] is None and v["players"][1]["n_cards"] == 5
    to_draw(g)
    i = g.current
    g.act("draw", discard=[0, 1])
    assert g.view()["players"][i]["drew"] == 2     # le nombre de cartes prises est public
    assert heads_up().view(viewer=0)["variant"] == "holdem"
