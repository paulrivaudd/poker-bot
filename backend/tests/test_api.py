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
    r = client.post("/api/analyze", json={
        "hand": ["As", "Kd"], "board": ["7h", "8c", "2s"],
        "n_opponents": 1, "pot": 100, "to_call": 20, "n_sims": 1000,
    })
    assert r.status_code == 200
    data = r.get_json()
    for key in ("equity", "equity_ci", "win", "tie", "lose", "pot_odds", "ev",
                "raise_size", "recommendation", "hand_name"):
        assert key in data
    assert data["hand_name"] == "Carte haute"


def test_preflop_no_hand_name(client):
    r = client.post("/api/analyze", json={"hand": ["As", "Kd"], "n_sims": 100})
    assert r.get_json()["hand_name"] is None


@pytest.mark.parametrize("payload", [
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
])
def test_analyze_errors(client, payload):
    r = client.post("/api/analyze", json=payload)
    assert r.status_code == 400 and "error" in r.get_json()


def test_custom_raise(client):
    r = client.post("/api/analyze", json={
        "hand": ["As", "Ah"], "pot": 100, "to_call": 20, "raise_size": 60,
        "fold_equity": 0.2, "n_sims": 500,
    }).get_json()
    assert r["raise_size"] == 60 and "raise" in r["ev"]


# ---------- mode JEU ----------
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
    r = client.post("/api/analyze", json={
        "hand": ["5c", "5d"], "board": [], "n_opponents": 3, "pot": 30, "to_call": 20,
        "n_sims": 2000, "players_behind": 2, "effective_stack": 1500, "fold_equity": 0.3})
    d = r.get_json()
    assert r.status_code == 200
    assert abs(d["p_set"] - 0.1176) < 1e-3 and d["ev_call_implied"] is not None
    assert d["expected_pot"] > 50 and abs(d["p_all_fold"] - 0.027) < 1e-3
    bad = client.post("/api/analyze", json={"hand": ["5c", "5d"], "n_opponents": 1, "players_behind": 3})
    assert bad.status_code == 400


# ---------- variante Echange 5 cartes ----------
SWAP_HAND = ["As", "2d", "7h", "9c", "Kd"]
SWAP_FLOP = ["Ah", "Ac", "3s"]


def test_variants(client):
    d = client.get("/api/variants").get_json()
    assert set(d) == {"holdem", "swap"}
    assert d["swap"]["n_hole"] == 5 and d["swap"]["max_swap"] == 3
    assert d["swap"]["max_players"] == 9 and d["holdem"]["max_players"] == 10
    assert d["swap"]["swap_streets"] == ["swap1", "swap2"]


def test_analyze_swap(client):
    r = client.post("/api/analyze", json={
        "variant": "swap", "hand": SWAP_HAND, "board": SWAP_FLOP,
        "n_opponents": 2, "pot": 100, "to_call": 20, "n_sims": 1000})
    assert r.status_code == 200
    d = r.get_json()
    assert d["variant"] == "swap"
    s = d["swap"]
    assert sorted(s["taken"]) == ["Ac", "Ah"] and sorted(s["given"]) == ["2d", "7h"]
    assert s["hand_name_before"] == "Carte haute" and s["hand_name"] == "Brelan"
    assert s["gain"] > 0 and s["equity_before"] < d["equity"]
    assert d["hand_name"] == "Brelan"          # main apres echange
    assert d["recommendation"] == "raise"      # brelan d'as : on mise
    assert d["p_set"] is None                  # pas de cotes implicites dans cette variante


def test_analyze_swap_sans_flop(client):
    d = client.post("/api/analyze", json={
        "variant": "swap", "hand": ["As", "Ad", "Ah", "Kc", "Kd"], "n_sims": 300}).get_json()
    assert d["swap"] is None and d["hand_name"] == "Full"


def test_analyze_swap_garde_sa_main(client):
    d = client.post("/api/analyze", json={
        "variant": "swap", "hand": ["As", "Ad", "Ah", "Ac", "Ks"], "board": ["2c", "3c", "4c"],
        "n_sims": 300}).get_json()
    assert d["swap"]["give"] == [] and d["swap"]["gain"] == 0


@pytest.mark.parametrize("payload", [
    {"variant": "swap", "hand": ["As", "Kd"]},                      # 2 cartes au lieu de 5
    {"variant": "swap", "hand": SWAP_HAND, "board": ["Ah", "Ac"]},  # flop de 2 cartes
    {"variant": "swap", "hand": SWAP_HAND, "board": ["Ah", "Ac", "As"]},   # doublon
    {"variant": "swap", "hand": SWAP_HAND, "n_opponents": 9},       # 8 adversaires au maximum
    {"variant": "inconnue", "hand": ["As", "Kd"]},
    {"hand": SWAP_HAND},                                            # 5 cartes mais variante holdem
])
def test_analyze_swap_errors(client, payload):
    r = client.post("/api/analyze", json=payload)
    assert r.status_code == 400 and "error" in r.get_json()


def test_game_swap_new(client):
    r = client.post("/api/game/new", json={
        "variant": "swap", "players": [{"name": "Moi"}, {"name": "Bot", "bot": True}], "stack": 500})
    assert r.status_code == 200
    d = r.get_json()
    assert d["variant"] == "swap" and d["n_hole"] == 5 and d["max_swap"] == 3
    assert len(d["board"]) == 3 and d["street"] == "deal" and d["phase"] == "bet"
    v = client.get(f"/api/game/{d['id']}?viewer=0").get_json()
    assert len(v["players"][0]["hole"]) == 5 and v["players"][1]["n_cards"] == 5


def test_game_swap_dix_joueurs_refuse(client):
    r = client.post("/api/game/new", json={
        "variant": "swap", "players": [{"name": f"P{i}"} for i in range(10)]})
    assert r.status_code == 400
    assert client.post("/api/game/new", json={
        "variant": "holdem", "players": [{"name": f"P{i}"} for i in range(10)]}).status_code == 200


def test_game_swap_main_complete_contre_bot(client):
    gid = client.post("/api/game/new", json={
        "variant": "swap", "players": [{"name": "Moi"}, {"name": "Bot", "bot": True}],
        "stack": 500}).get_json()["id"]
    phases = set()
    for _ in range(120):
        d = client.get(f"/api/game/{gid}").get_json()
        if d["hand_over"]:
            break
        phases.add((d["street"], d["phase"]))
        if d["players"][d["current"]]["bot"]:
            assert client.post(f"/api/game/{gid}/bot").status_code == 200
        elif d["legal"]["phase"] == "swap":
            r = client.post(f"/api/game/{gid}/action",
                            json={"action": "swap", "give": [0, 1], "take": [0, 1]})
            assert r.status_code == 200
        else:
            act = "check" if d["legal"]["check"] else "call"
            assert client.post(f"/api/game/{gid}/action", json={"action": act}).status_code == 200
    d = client.get(f"/api/game/{gid}").get_json()
    assert d["hand_over"] and sum(p["stack"] for p in d["players"]) == 1000
    assert len(d["board"]) == 3           # le flop reste a 3 cartes
    assert ("swap1", "swap") in phases    # on est bien passe par un tour d'echange


def test_game_swap_echange_illegal(client):
    gid = client.post("/api/game/new", json={
        "variant": "swap", "players": [{"name": "A"}, {"name": "B"}], "stack": 500}).get_json()["id"]
    r = client.post(f"/api/game/{gid}/action", json={"action": "swap", "give": [0], "take": [0]})
    assert r.status_code == 400   # on est en phase d'encheres, pas d'echange
