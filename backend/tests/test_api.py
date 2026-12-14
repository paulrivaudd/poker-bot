import pytest

from app import create_app


@pytest.fixture
def client():
    return create_app().test_client()


def test_health(client):
    assert client.get("/api/health").get_json() == {"status": "ok"}


def test_index(client):
    assert client.get("/").status_code == 200


def test_analyze_ok(client):
    r = client.post(
        "/api/analyze",
        json={
            "hand": ["As", "Kd"],
            "board": ["7h", "8c", "2s"],
            "n_opponents": 1,
            "pot": 100,
            "to_call": 20,
            "n_sims": 1000,
        },
    )
    assert r.status_code == 200
    data = r.get_json()
    for key in (
        "equity",
        "equity_ci",
        "win",
        "tie",
        "lose",
        "pot_odds",
        "ev",
        "raise_size",
        "recommendation",
        "hand_name",
    ):
        assert key in data
    assert data["hand_name"] == "Carte haute"


def test_preflop_no_hand_name(client):
    r = client.post("/api/analyze", json={"hand": ["As", "Kd"], "n_sims": 100})
    assert r.get_json()["hand_name"] is None


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {"hand": ["As"]},
        {"hand": ["As", "Xx"]},
        {"hand": ["As", "As"]},
        {"hand": ["As", "Kd"], "board": ["7h"]},
        {"hand": ["As", "Kd"], "board": ["As", "8c", "2s"]},
        {"hand": ["As", "Kd"], "n_opponents": 0},
        {"hand": ["As", "Kd"], "pot": -5},
        {"hand": ["As", "Kd"], "pot": "abc"},
        {"hand": ["As", "Kd"], "fold_equity": 1.5},
        {"hand": ["As", "Kd"], "to_call": 50, "raise_size": 40},
    ],
)
def test_analyze_errors(client, payload):
    r = client.post("/api/analyze", json=payload)
    assert r.status_code == 400 and "error" in r.get_json()


def test_custom_raise(client):
    r = client.post(
        "/api/analyze",
        json={
            "hand": ["As", "Ah"],
            "pot": 100,
            "to_call": 20,
            "raise_size": 60,
            "fold_equity": 0.2,
            "n_sims": 500,
        },
    ).get_json()
    assert r["raise_size"] == 60 and "raise" in r["ev"]


# ---------- mode JEU ----------
DUO_API = [{"name": "Moi"}, {"name": "Bot", "bot": True}]


def _new(client, players=None):
    players = players or [{"name": "Moi"}, {"name": "Bot", "bot": True}]
    return client.post("/api/game/new", json={"players": players, "stack": 500})


def test_game_new_et_vue(client):
    r = _new(client)
    assert r.status_code == 200
    d = r.get_json()
    assert d["pot"] == 15 and len(d["players"]) == 2
    assert all(p["hole"] is None for p in d["players"])  # pas de viewer : rien de visible
    v = client.get(f"/api/game/{d['id']}?viewer=0").get_json()
    assert len(v["players"][0]["hole"]) == 2 and v["players"][1]["hole"] is None


def test_game_main_complete_contre_bot(client):
    gid = _new(client).get_json()["id"]
    for _ in range(100):
        d = client.get(f"/api/game/{gid}").get_json()
        if d["hand_over"]:
            break
        if d["players"][d["current"]]["bot"]:
            assert client.post(f"/api/game/{gid}/bot").status_code == 200
        else:
            act = "check" if d["legal"]["check"] else "call"
            assert client.post(f"/api/game/{gid}/action", json={"action": act}).status_code == 200
    d = client.get(f"/api/game/{gid}").get_json()
    assert d["hand_over"] and sum(p["stack"] for p in d["players"]) == 1000
    nxt = client.post(f"/api/game/{gid}/next")
    if d["game_over"]:  # un joueur a tout perdu : plus de main suivante
        assert nxt.status_code == 400
    else:
        assert nxt.get_json()["hand_no"] == 2


def test_game_erreurs(client):
    assert client.post("/api/game/new", json={"players": [{"name": "Seul"}]}).status_code == 400
    assert client.get("/api/game/inconnu").status_code == 404
    gid = _new(client, [{"name": "A"}, {"name": "B"}]).get_json()["id"]
    assert client.post(f"/api/game/{gid}/action", json={"action": "raise", "amount": 1}).status_code == 400
    assert client.post(f"/api/game/{gid}/bot").status_code == 400


def test_analyze_cotes_implicites_et_multiway(client):
    r = client.post(
        "/api/analyze",
        json={
            "hand": ["5c", "5d"],
            "board": [],
            "n_opponents": 3,
            "pot": 30,
            "to_call": 20,
            "n_sims": 2000,
            "players_behind": 2,
            "effective_stack": 1500,
            "fold_equity": 0.3,
        },
    )
    d = r.get_json()
    assert r.status_code == 200
    assert abs(d["p_set"] - 0.1176) < 1e-3 and d["ev_call_implied"] is not None
    assert d["expected_pot"] > 50 and abs(d["p_all_fold"] - 0.027) < 1e-3
    bad = client.post("/api/analyze", json={"hand": ["5c", "5d"], "n_opponents": 1, "players_behind": 3})
    assert bad.status_code == 400


# ---------- variante Poker 5 cartes ----------
HAND5 = ["As", "Ad", "7h", "9c", "Kd"]


def test_variants(client):
    d = client.get("/api/variants").get_json()
    assert set(d) == {"holdem", "draw"}
    assert d["draw"]["n_hole"] == 5 and d["draw"]["max_draw"] == 5
    assert d["draw"]["max_players"] == 7 and d["holdem"]["max_players"] == 10
    assert d["draw"]["draw_streets"] == ["draw"] and d["draw"]["board_sizes"] == [0]


def test_analyze_draw(client):
    r = client.post(
        "/api/analyze",
        json={"variant": "draw", "hand": HAND5, "n_opponents": 1, "pot": 100, "to_call": 20, "n_sims": 1500},
    )
    assert r.status_code == 200
    d = r.get_json()
    assert d["variant"] == "draw" and d["hand_name"] == "Paire"
    t = d["draw"]
    # on garde la paire d'as et on tire au moins 2 cartes (garder K ou 9 en plus : quasi égal)
    assert {"As", "Ad"} <= set(t["kept"]) and len(t["discard"]) >= 2
    assert t["gain"] > 0 and t["equity_before"] < d["equity"]
    assert len(t["options"]) == 5 and t["options"][0]["equity"] == d["equity"]
    assert d["p_set"] is None  # pas de cotes implicites dans cette variante


def test_analyze_draw_main_figee(client):
    d = client.post(
        "/api/analyze",
        json={
            "variant": "draw",
            "hand": ["As", "Ad", "Ah", "Kc", "Kd"],
            "can_draw": False,
            "dead": ["2c", "3c"],
            "n_sims": 300,
        },
    ).get_json()
    assert d["draw"] is None and d["hand_name"] == "Full" and d["equity"] > 0.9


def test_analyze_draw_servi(client):
    d = client.post(
        "/api/analyze", json={"variant": "draw", "hand": ["As", "Ad", "Ah", "Ac", "Ks"], "n_sims": 300}
    ).get_json()
    assert d["draw"]["discard"] in ([], [4])  # carre : on ne casse rien
    assert d["equity"] > 0.95 and d["recommendation"] != "fold"


@pytest.mark.parametrize(
    "payload",
    [
        {"variant": "draw", "hand": ["As", "Kd"]},  # 2 cartes au lieu de 5
        {"variant": "draw", "hand": HAND5, "board": ["2h", "3c", "4s"]},  # pas de board
        {"variant": "draw", "hand": HAND5, "dead": ["As"]},  # doublon avec la main
        {"variant": "draw", "hand": HAND5, "n_opponents": 7},  # 6 adversaires au maximum
        {"variant": "swap", "hand": HAND5},  # ancienne variante
        {"hand": HAND5},  # 5 cartes mais variante holdem
    ],
)
def test_analyze_draw_errors(client, payload):
    r = client.post("/api/analyze", json=payload)
    assert r.status_code == 400 and "error" in r.get_json()


def test_game_draw_new(client):
    r = client.post(
        "/api/game/new",
        json={"variant": "draw", "players": [{"name": "Moi"}, {"name": "Bot", "bot": True}], "stack": 500},
    )
    assert r.status_code == 200
    d = r.get_json()
    assert d["variant"] == "draw" and d["n_hole"] == 5 and d["max_draw"] == 5
    assert d["board"] == [] and d["street"] == "deal" and d["phase"] == "bet"
    v = client.get(f"/api/game/{d['id']}?viewer=0").get_json()
    assert len(v["players"][0]["hole"]) == 5 and v["players"][1]["n_cards"] == 5


def test_game_draw_huit_joueurs_refuse(client):
    r = client.post(
        "/api/game/new", json={"variant": "draw", "players": [{"name": f"P{i}"} for i in range(8)]}
    )
    assert r.status_code == 400


def test_game_draw_main_complete_contre_bot(client):
    gid = client.post(
        "/api/game/new",
        json={"variant": "draw", "players": [{"name": "Moi"}, {"name": "Bot", "bot": True}], "stack": 500},
    ).get_json()["id"]
    phases = set()
    for _ in range(120):
        d = client.get(f"/api/game/{gid}").get_json()
        if d["hand_over"]:
            break
        phases.add((d["street"], d["phase"]))
        if d["players"][d["current"]]["bot"]:
            assert client.post(f"/api/game/{gid}/bot").status_code == 200
        elif d["legal"]["phase"] == "draw":
            r = client.post(f"/api/game/{gid}/action", json={"action": "draw", "discard": [0, 1]})
            assert r.status_code == 200
        else:
            act = "check" if d["legal"]["check"] else "call"
            assert client.post(f"/api/game/{gid}/action", json={"action": act}).status_code == 200
    d = client.get(f"/api/game/{gid}").get_json()
    assert d["hand_over"] and sum(p["stack"] for p in d["players"]) == 1000
    assert d["board"] == []
    assert ("draw", "draw") in phases  # on est bien passe par le tirage


def test_game_draw_tirage_illegal(client):
    gid = client.post(
        "/api/game/new", json={"variant": "draw", "players": [{"name": "A"}, {"name": "B"}], "stack": 500}
    ).get_json()["id"]
    r = client.post(f"/api/game/{gid}/action", json={"action": "draw", "discard": [0]})
    assert r.status_code == 400  # on est en phase d'encheres, pas de tirage


# ---------- mode JEU : cas d'erreur de chaque route ----------
BOTS = [{"name": "B1", "bot": True}, {"name": "B2", "bot": True}]


@pytest.mark.parametrize(
    "method, path",
    [
        ("post", "/api/game/inconnu/action"),
        ("post", "/api/game/inconnu/bot"),
        ("post", "/api/game/inconnu/next"),
    ],
)
def test_game_partie_introuvable(client, method, path):
    r = getattr(client, method)(path, json={"action": "check"})
    assert r.status_code == 404 and "error" in r.get_json()


@pytest.mark.parametrize(
    "payload",
    [
        {"players": DUO_API, "variant": "omaha"},
        {"players": DUO_API, "stack": "abc"},
        {"players": DUO_API, "small_blind": 50, "big_blind": 10},
        {"players": DUO_API, "stack": 10, "big_blind": 10},
    ],
)
def test_game_new_parametres_invalides(client, payload):
    r = client.post("/api/game/new", json=payload)
    assert r.status_code == 400 and "error" in r.get_json()


def test_game_action_humaine_au_tour_d_un_bot(client):
    gid = client.post("/api/game/new", json={"players": BOTS}).get_json()["id"]
    r = client.post(f"/api/game/{gid}/action", json={"action": "fold"})
    assert r.status_code == 400 and "ordinateur" in r.get_json()["error"]


def test_game_actions_apres_la_fin_de_la_main(client):
    gid = client.post("/api/game/new", json={"players": BOTS}).get_json()["id"]
    for _ in range(100):
        if client.get(f"/api/game/{gid}").get_json()["hand_over"]:
            break
        assert client.post(f"/api/game/{gid}/bot").status_code == 200
    assert client.post(f"/api/game/{gid}/action", json={"action": "check"}).status_code == 400
    assert client.post(f"/api/game/{gid}/bot").status_code == 400


def test_game_partie_finie_pas_de_main_suivante(client):
    # tapis minuscule : un des deux bots finit forcément ruiné
    gid = client.post(
        "/api/game/new", json={"players": BOTS, "stack": 3, "small_blind": 1, "big_blind": 2}
    ).get_json()["id"]
    for _ in range(500):
        d = client.get(f"/api/game/{gid}").get_json()
        if d["game_over"]:
            break
        if d["hand_over"]:
            assert client.post(f"/api/game/{gid}/next").status_code == 200
        else:
            assert client.post(f"/api/game/{gid}/bot").status_code == 200
    assert d["game_over"]
    assert client.post(f"/api/game/{gid}/next").status_code == 400


def test_game_plus_ancienne_partie_oubliee(client, monkeypatch):
    from api import game_routes

    monkeypatch.setattr(game_routes, "MAX_GAMES", 2)
    monkeypatch.setattr(game_routes, "GAMES", {})
    ids = [_new(client).get_json()["id"] for _ in range(3)]
    assert client.get(f"/api/game/{ids[0]}").status_code == 404
    assert all(client.get(f"/api/game/{g}").status_code == 200 for g in ids[1:])


def test_mock_variants_a_jour(client):
    """Le mock du front doit être exactement la réponse de /api/variants (pas de copie qui diverge)."""
    import json
    import os

    path = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "mock", "variants.json")
    with open(path, encoding="utf-8") as f:
        assert json.load(f) == client.get("/api/variants").get_json()
