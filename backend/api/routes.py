"""Routes de l'API (pôle C)."""
from flask import Blueprint, jsonify, request

from api.validation import ValidationError, parse_analyze_request
from decision import analyze
from engine import best_swap, equity, equity_curve, hand_name
from engine.variants import VARIANTS

bp = Blueprint("api", __name__)


@bp.get("/health")
def health():
    return jsonify({"status": "ok"})


@bp.get("/variants")
def variants():
    """Table des variantes, pour que le front se configure tout seul."""
    return jsonify({v.key: {"name": v.name, "n_hole": v.n_hole, "final_board": v.final_board,
                            "board_sizes": list(v.board_sizes), "streets": list(v.streets),
                            "swap_streets": list(v.swap_streets),
                            "max_players": v.max_players, "max_swap": v.max_swap}
                    for v in VARIANTS.values()})


def _swap_advice(req, v):
    """Variante Échange : meilleur échange, puis main et flop à jouer après échange.

    Renvoie `(hand, dead, swap)` : la main sur laquelle décider (après échange),
    les cartes retirées du paquet (le flop après échange) et le détail de l'échange.
    Sans flop connu, ou si `can_swap` est faux (dernier tour d'enchères : la main
    est figée), on décide sur la main telle quelle.
    """
    swap = best_swap(req["hand"], req["board"], v.max_swap) if req["board"] and req["can_swap"] else None
    if swap is None:
        return req["hand"], req["board"], None
    return swap["hand"], swap["flop"], swap


@bp.post("/analyze")
def analyze_route():
    try:
        req = parse_analyze_request(request.get_json(silent=True))
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400

    v = VARIANTS[req["variant"]]
    n = req["n_opponents"]

    if v.swap_streets:                      # variante Échange : on décide après échange
        hand, dead, swap = _swap_advice(req, v)
        board = []
    else:                                   # Hold'em : le board compte dans la main
        hand, board, dead, swap = req["hand"], req["board"], [], None

    mc = {"n_hole": v.n_hole, "final_board": v.final_board, "dead": dead}
    try:
        eq = equity(hand, board, n, req["n_sims"], **mc)
        # équité contre 1..n adversaires (pour le nombre de payeurs d'une relance)
        curve = equity_curve(hand, board, n, max(500, req["n_sims"] // 2), **mc) if n > 1 else [eq["share"]]
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    curve[-1] = eq["share"]

    if swap is not None:
        if swap["give"]:
            before = equity(req["hand"], [], n, min(req["n_sims"], 4000),
                            n_hole=v.n_hole, final_board=v.final_board, dead=req["board"])
            swap["equity_before"] = before["share"]
        else:
            swap["equity_before"] = eq["share"]
        swap["gain"] = eq["share"] - swap["equity_before"]
        swap.pop("gain_score", None)

    decision = analyze(eq["share"], req["pot"], req["to_call"], req["raise_size"], req["fold_equity"],
                       n_opponents=n, players_behind=req["players_behind"],
                       effective_stack=req["effective_stack"], implied_fraction=req["implied_fraction"],
                       hand=hand if v.key == "holdem" else None, board=board, equity_curve=curve)

    current = hand + board
    return jsonify({
        "variant": v.key,
        "equity": eq["share"],
        "equity_ci": eq["share_ci"],
        "win": eq["win"],
        "tie": eq["tie"],
        "lose": eq["lose"],
        "hand_name": hand_name(current) if len(current) >= 5 else None,
        "swap": swap,
        **decision,
    })
