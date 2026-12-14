"""Routes de l'API (pôle C)."""

from flask import Blueprint, jsonify, request

from api.validation import ValidationError, parse_analyze_request
from decision import analyze
from engine import draw_equity, equity, equity_curve, hand_name
from engine.variants import VARIANTS

bp = Blueprint("api", __name__)


@bp.get("/health")
def health():
    return jsonify({"status": "ok"})


@bp.get("/variants")
def variants():
    """Table des variantes, pour que le front se configure tout seul."""
    return jsonify(
        {
            v.key: {
                "name": v.name,
                "n_hole": v.n_hole,
                "final_board": v.final_board,
                "board_sizes": list(v.board_sizes),
                "streets": list(v.streets),
                "draw_streets": list(v.draw_streets),
                "max_players": v.max_players,
                "max_draw": v.max_draw,
            }
            for v in VARIANTS.values()
        }
    )


# Poker 5 cartes : 32 écarts évalués à chaque simulation, on plafonne donc le nombre de tirages
MAX_DRAW_SIMS = 4000


@bp.post("/analyze")
def analyze_route():
    try:
        req = parse_analyze_request(request.get_json(silent=True))
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400

    v = VARIANTS[req["variant"]]
    n = req["n_opponents"]
    hand, board, draw = req["hand"], req["board"], None

    try:
        if v.draw_streets:
            # Poker 5 cartes : équité en jouant le meilleur écart (ou main figée après le tirage)
            d = draw_equity(
                hand, n, min(req["n_sims"], MAX_DRAW_SIMS), req["can_draw"], req["dead"], v.max_draw
            )
            eq = {k: d[k] for k in ("share", "share_ci", "win", "tie", "lose")}
            curve = d["curve"]
            if req["can_draw"]:
                draw = {k: d[k] for k in ("discard", "discarded", "kept", "equity_before", "gain", "options")}
        else:
            eq = equity(hand, board, n, req["n_sims"])
            # équité contre 1..n adversaires (pour le nombre de payeurs d'une relance)
            curve = equity_curve(hand, board, n, max(500, req["n_sims"] // 2)) if n > 1 else [eq["share"]]
            curve[-1] = eq["share"]
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    decision = analyze(
        eq["share"],
        req["pot"],
        req["to_call"],
        req["raise_size"],
        req["fold_equity"],
        n_opponents=n,
        players_behind=req["players_behind"],
        effective_stack=req["effective_stack"],
        implied_fraction=req["implied_fraction"],
        hand=hand if v.key == "holdem" else None,
        board=board,
        equity_curve=curve,
    )

    current = hand + board
    return jsonify(
        {
            "variant": v.key,
            "equity": eq["share"],
            "equity_ci": eq["share_ci"],
            "win": eq["win"],
            "tie": eq["tie"],
            "lose": eq["lose"],
            "hand_name": hand_name(current) if len(current) >= 5 else None,
            "draw": draw,
            **decision,
        }
    )
