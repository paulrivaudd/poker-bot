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


# ---------- variante Echange 5 cartes ----------
def swap_table(n=3, **kw):
    g = Game([(f"P{i}", False) for i in range(n)], seed=4, variant="swap", **kw)
    g.start_hand()
    return g


def _best(g):
    """Meilleur echange pour le joueur courant."""
    from engine import best_swap
    p = g.players[g.current]
    s = best_swap(p.hole, g.board, g.legal()["swap"]["max"])
    return s["give"], s["take"]


def play_swap_hand(g, action="check"):
    """Deroule une main : tout le monde checke/suit et joue son meilleur echange."""
    steps = 0
    while not g.hand_over:
        L = g.legal()
        if L["phase"] == "swap":
            give, take = _best(g)
            g.act("swap", give=give, take=take)
        else:
            g.act(action if (action != "check" or L["check"]) else "call")
        steps += 1
        assert steps < 200, "la main ne se termine pas"
    return g


def test_swap_donne_cinq_cartes_et_un_flop():
    g = swap_table()
    assert all(len(p.hole) == 5 for p in g.players)
    assert len(g.board) == 3 and g.street == "deal" and g.phase == "bet"
    cartes = [c for p in g.players for c in p.hole] + g.board
    assert len(cartes) == len(set(cartes)) == 18


def test_swap_rues_et_phases_dans_l_ordre():
    g = swap_table()
    vus = []
    while not g.hand_over:
        vus.append((g.street, g.phase))
        L = g.legal()
        if L["phase"] == "swap":
            g.act("swap", give=[], take=[])   # tout le monde garde ses cartes
        else:
            g.act("check" if L["check"] else "call")
    ordre = [x for i, x in enumerate(vus) if i == 0 or vus[i - 1] != x]
    assert ordre == [("deal", "bet"), ("swap1", "swap"), ("swap1", "bet"),
                     ("swap2", "swap"), ("swap2", "bet")]
    assert g.street == "showdown"


def test_swap_echange_les_cartes_et_laisse_le_flop_a_trois():
    g = swap_table()
    avant = sorted([c for p in g.players for c in p.hole] + g.board)
    while g.phase != "swap":
        g.act("check" if g.legal()["check"] else "call")
    p = g.players[g.current]
    main_avant, flop_avant = list(p.hole), list(g.board)
    g.act("swap", give=[0, 1], take=[0, 1])
    assert p.hole[0] == flop_avant[0] and p.hole[1] == flop_avant[1]
    assert g.board[0] == main_avant[0] and g.board[1] == main_avant[1]
    assert len(g.board) == 3 and len(p.hole) == 5
    assert sorted([c for q in g.players for c in q.hole] + g.board) == avant


def test_swap_echanges_illegaux():
    g = swap_table()
    while g.phase != "swap":
        g.act("check" if g.legal()["check"] else "call")
    for kw in [{"give": [0, 1], "take": [0]},        # pas le meme nombre
               {"give": [0, 1, 2, 3], "take": [0, 1, 2]},   # plus de 3 cartes
               {"give": [0], "take": [7]},           # carte du flop inconnue
               {"give": [9], "take": [0]},           # carte de la main inconnue
               {"give": ["x"], "take": [0]}]:        # indices invalides
        with pytest.raises(IllegalAction):
            g.act("swap", **kw)
    with pytest.raises(IllegalAction):               # on ne mise pas pendant un echange
        g.act("raise", 100)


def test_swap_pas_d_echange_pendant_les_encheres():
    g = swap_table()
    assert g.phase == "bet"
    with pytest.raises(IllegalAction):
        g.act("swap", give=[0], take=[0])


def test_swap_main_complete_jusqu_au_showdown():
    g = swap_table()
    play_swap_hand(g)
    assert g.hand_over and g.street == "showdown"
    assert all(r["hand_name"] for r in g.results)
    assert sum(p.stack for p in g.players) == 3000
    assert all(len(p.hole) == 5 for p in g.players)


def test_swap_main_evaluee_sur_les_cinq_cartes_seules():
    """Le flop d'echange ne compte dans la main de personne."""
    g = swap_table(n=2)
    assert g.hand_cards(g.players[0]) == g.players[0].hole
    assert VARIANTS["swap"].final_board == 0


def test_swap_joueurs_a_tapis_echangent_quand_meme():
    g = Game([("A", False), ("B", False)], stack=20, seed=2, variant="swap")
    g.start_hand()
    g.act("allin")
    g.act("call")
    assert not g.hand_over and g.phase == "swap"   # plus de mise possible, mais on echange
    n = 0
    while not g.hand_over:
        assert g.legal()["phase"] == "swap"
        g.act("swap", give=[], take=[])
        n += 1
    assert n == 4                                   # 2 joueurs x 2 tours d'echange
    assert sum(p.stack for p in g.players) == 40


def test_swap_fold_donne_le_pot():
    g = swap_table(n=2)
    gagnant = 1 - g.current
    g.act("fold")
    assert g.hand_over and g.players[gagnant].stack > 1000


def test_swap_limite_a_neuf_joueurs():
    Game([(f"P{i}", False) for i in range(9)], variant="swap").start_hand()
    with pytest.raises(ValueError):
        Game([(f"P{i}", False) for i in range(10)], variant="swap")
    with pytest.raises(ValueError):
        Game([("A", False), ("B", False)], variant="inconnue")


def test_swap_bots_conservent_les_jetons():
    rng = random.Random(0)
    for seed in range(8):
        g = Game([(f"P{i}", True) for i in range(rng.randint(2, 5))], stack=200,
                 seed=seed, variant="swap")
        total = sum(p.stack for p in g.players)
        for _ in range(10):
            if g.game_over:
                break
            g.start_hand()
            steps = 0
            while not g.hand_over:
                g.act(**bot_action(g, n_sims=20, rng=rng))
                steps += 1
                assert steps < 300
            cartes = [c for p in g.players for c in p.hole] + g.board
            assert len(cartes) == len(set(cartes))
            assert sum(p.stack for p in g.players) == total


def test_swap_bot_echange_pour_ameliorer_sa_main():
    from engine import evaluate
    g = swap_table(n=2)
    while g.phase != "swap":                        # on amene la main au tour d'echange
        g.act("check" if g.legal()["check"] else "call")
    p = g.players[g.current]
    p.hole = ["As", "2d", "7h", "9c", "Kd"]
    g.board = ["Ah", "Ac", "3s"]
    avant = evaluate(p.hole)
    a = bot_action(g, n_sims=20)
    assert a["action"] == "swap"
    g.act(**a)
    assert evaluate(p.hole) > avant                 # le bot a bien pris les as
    assert sorted(p.hole) == sorted(["As", "Ah", "Ac", "9c", "Kd"])


def test_vue_annonce_la_variante():
    v = swap_table().view(viewer=0)
    assert v["variant"] == "swap" and v["n_hole"] == 5 and v["max_swap"] == 3
    assert v["phase"] == "bet" and len(v["players"][0]["hole"]) == 5
    assert v["players"][1]["hole"] is None and v["players"][1]["n_cards"] == 5
    assert heads_up().view(viewer=0)["variant"] == "holdem"
