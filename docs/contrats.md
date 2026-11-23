# Contrats

Toute modification passe par une PR validée par les 4 membres.

## Cartes
Chaîne de 2 caractères : rang `23456789TJQKA` + couleur `shdc`.
Exemples : `"As"`, `"Td"`, `"7h"`.

## Variantes (`backend/engine/variants.py`)
Deux variantes, décrites par une **table unique** côté back-end (`VARIANTS`) et recopiée
côté front (`VARIANTS` dans `frontend/app.js`). Tout le reste du projet est commun.

| clé | nom | cartes en main | cartes communes comptant dans la main | rues | joueurs max |
|---|---|---|---|---|---|
| `holdem` | Texas Hold'em | 2 | 5 (le board) | `preflop`, `flop`, `turn`, `river` | 10 |
| `swap` | Échange 5 cartes | 5 | 0 | `deal`, `swap1`, `swap2` | 9 |

```python
Variant(key, name, n_hole, final_board, board_sizes, streets, swap_streets,
        max_players, max_swap=0, swap_flop=0)
# n_hole      : cartes privées par joueur
# final_board : cartes communes comptant dans la main de chacun (0 en Échange)
# board_sizes : tailles de `board` acceptées par /api/analyze
# swap_streets: rues qui commencent par une phase d'échange
# max_swap    : cartes échangeables en une fois (3 en Échange, 0 au Hold'em)
# swap_flop   : cartes communes posées à la donne pour les seuls échanges (3 en Échange)
# max_opponents (propriété) = max_players - 1
# contrainte : n_hole * max_players + max(swap_flop, final_board) <= 52
```

Règles de la variante **Échange 5 cartes** : chaque joueur reçoit 5 cartes privées et un
flop commun de 3 cartes est posé face visible. Les rues `swap1` et `swap2` commencent par
une phase d'échange : à son tour, un joueur donne 0 à 3 cartes de sa main contre autant de
cartes du flop. Le flop reste donc toujours à 3 cartes, et ce qu'un joueur jette devient
visible et disponible pour les suivants. Les joueurs à tapis échangent aussi. Au showdown,
la main d'un joueur est exactement ses 5 cartes. Déroulement complet :
`donne → enchères → échange → enchères → échange → enchères → showdown` (3 tours d'enchères).
Le paquet limite le nombre de joueurs : `5 × joueurs + 3 ≤ 52`, donc 9 joueurs au maximum.

## Moteur (`backend/engine`)
```python
evaluate(cards: list[str]) -> int
# 5 à 7 cartes, plus grand = meilleure main
# catégorie * 16^5 + 5 kickers (4 bits chacun)
hand_name(cards) -> str         # "Paire", "Full", ...

equity(hand: list[str], board: list[str], n_opponents: int,
       n_sims: int = 10000, seed: int | None = None,
       n_hole: int = 2, final_board: int = 5, dead: list[str] = ()) -> dict
# {"win", "tie", "lose", "share", "share_ci"}  (share_ci = demi-largeur IC 95 %)
# win + tie + lose = 1 ; share = part moyenne du pot (partages à k joueurs comptés 1/k)

equity_curve(hand, board, n_opponents, n_sims=5000, seed=None,
             n_hole=2, final_board=5, dead=()) -> list[float]
# curve[m - 1] = équité contre m adversaires, en une seule passe
```
Les trois derniers paramètres portent la variante (valeurs par défaut = Hold'em) :
- `n_hole` : cartes privées de chaque adversaire ;
- `final_board` : cartes communes comptant dans la main de tous ; celles qui manquent dans
  `board` sont tirées au sort à chaque simulation ;
- `dead` : cartes connues qui ne comptent dans la main de personne, simplement retirées du
  paquet. C'est là qu'on passe le flop d'échange de la variante `swap`.

Appels typiques : `equity(hand2, board, n)` au Hold'em,
`equity(hand5, [], n, n_hole=5, final_board=0, dead=flop)` en Échange.
`ValueError` si le paquet ne suffit pas (`n_hole * n_opponents + cartes à tirer > 52 - connues`).

```python
swap_options(hand: list[str], flop: list[str], max_swap: int = 3) -> list[dict]
# les 56 échanges possibles : {"give", "take", "hand", "flop", "score"}
# `give` indexe la main, `take` indexe le flop ; `hand`/`flop` = état après échange
# l'option d'indice 0 est toujours « ne rien échanger »

best_swap(hand, flop, max_swap=3) -> dict | None
# {"give", "take", "given", "taken", "hand", "flop",
#  "hand_name", "hand_name_before", "gain_score"}
# None si len(hand) != 5, flop vide ou max_swap <= 0
```
La main vaut exactement ses 5 cartes et aucune carte ne reste à venir : l'équité contre des
mains aléatoires est donc **croissante** avec `evaluate`, et maximiser le score maximise
l'équité. Comme il n'y a que `Σ_k C(5,k)·C(3,k) = 56` échanges, on les énumère tous.
À égalité de score on garde le plus petit échange. Choix **glouton** : on optimise la main de
ce tour sans anticiper que l'échange modifie le flop pour le tour suivant (au dernier tour
d'échange, le choix est exactement optimal).

## Décision (`backend/decision`)
Module indépendant du moteur : il ne reçoit que des nombres, donc il sert aux deux variantes
sans modification.
```python
analyze(equity, pot, to_call, raise_size=None, fold_equity=0.3,
        n_opponents=1, players_behind=0, effective_stack=None, implied_fraction=0.5,
        hand=None, board=None, equity_curve=None) -> dict
# {"pot_odds", "expected_pot", "ev": {"fold", "call"|"check", "raise"},
#  "ev_call_direct", "ev_call_implied", "p_set", "p_all_fold", "raise_size", "recommendation"}
```
Conventions : `pot` = ce qu'il y a au milieu, `to_call` = montant à ajouter pour suivre,
`raise_size` = montant total ajouté en relançant (défaut : relance taille du pot = `to_call + pot + to_call`).
`f` = `fold_equity` = probabilité qu'**un** adversaire se couche (indépendamment des autres),
`n` = `n_opponents`, `b` = `players_behind` (adversaires qui parlent encore après nous, `0 ≤ b ≤ n`).

- `pot_odds = to_call / (pot + to_call)` (cote classique, affichée)
- `expected_pot = pot + to_call + b * (1 - f) * to_call` (multiway : les joueurs derrière paient avec proba 1 − f)
- `EV(fold) = 0`
- `EV(call) direct = equity * expected_pot - to_call` (s'appelle `check` si `to_call == 0`)
- Cotes implicites, si paire servie sans brelan et `effective_stack` fourni :
  `p_set` = P(brelan ou mieux à la prochaine rue) = `1 - C(48,3)/C(50,3) ≈ 11,8 %` préflop, `2/47` au flop, `2/46` au turn ;
  `EV(call) implicite = p_set * (expected_pot + implied_fraction * (effective_stack - to_call)) - to_call`
  (on se couche si on rate, on récupère une part du tapis effectif si on touche).
  `ev[call] = max(direct, implicite)`.
  **Hold'em uniquement** : en Échange on passe `hand=None`, donc `p_set` vaut `null` (il n'y a
  ni carte à venir ni notion de brelan à toucher, l'amélioration passe par l'échange).
- `EV(raise) = f^n * pot + Σ_{m=1..n} C(n,m) (1-f)^m f^(n-m) * (eq_m * (pot + raise_size + m * c) - raise_size)`
  avec `c = raise_size - to_call * (1 - b/n)` (mise moyenne d'un payeur) et `eq_m = equity_curve[m-1]`
  (équité contre m adversaires ; à défaut `equity`). `p_all_fold = f^n`.
- Recommandation = action d'EV maximale (jamais `fold` si `check` est gratuit)
- Hypothèses : pas de sur-relance ; mains adverses aléatoires ; on gagne toujours quand on touche le brelan.
- `equity` = `share` renvoyé par le moteur ; `equity_curve` = `engine.equity_curve(...)`

## Partie (`backend/game`, mode JEU)
```python
Game(players=[(nom, est_bot)], stack=1000, small_blind=5, big_blind=10,
     seed=None, variant="holdem")
act(action, amount=None, give=None, take=None)
view(viewer=None) -> dict
hand_cards(player) -> list[str]   # cartes qui composent sa main au showdown
```
Moteur d'enchères **commun aux deux variantes** : blindes, relance minimum, tapis, pots
annexes, jeton impair à gauche du bouton, showdown. `ValueError` si la variante est inconnue
ou si le nombre de joueurs dépasse `max_players`.

Une main a deux phases possibles, `game.phase` :
- `"bet"` : tour d'enchères, `action ∈ {fold, check, call, raise, allin}`, `amount` = montant
  **total** misé sur la rue (« relance à ») ;
- `"swap"` : tour d'échange (variante Échange), `action = "swap"` avec `give` (indices dans la
  main) et `take` (indices dans le flop). `give` et `take` doivent avoir la même longueur,
  `≤ max_swap` ; vides = garder ses cartes. Toute action d'enchères y est illégale, et
  inversement. Les joueurs à tapis échangent aussi (mais ne misent plus).

`legal()` renvoie `None` si ce n'est le tour de personne, sinon un dict qui annonce sa phase :
```python
{"phase": "bet",  "swap": None, "fold": bool, "check": bool, "call": bool,
 "call_amount": int, "raise": {"min", "max"} | None}
{"phase": "swap", "swap": {"max": int, "flop": [str]},
 "fold": False, "check": False, "call": False, "call_amount": 0, "raise": None}
```

Les bots (`game/bot.py`) décident avec `equity_curve` + `analyze`, et avec `best_swap`
pendant une phase d'échange :
```python
bot_action(game, n_sims=400, rng=None) -> dict   # à passer tel quel : game.act(**bot_action(game))
# {"action": "raise", "amount": 60} | {"action": "call"} | {"action": "check"} |
# {"action": "fold"} | {"action": "swap", "give": [...], "take": [...]}
```

## API
### `POST /api/analyze`
Entrée (Hold'em) :
```json
{"variant": "holdem", "hand": ["As","Kd"], "board": ["7h","8c","2s"], "n_opponents": 1,
 "pot": 100, "to_call": 20, "n_sims": 10000,
 "raise_size": null, "fold_equity": 0.3,
 "players_behind": 0, "effective_stack": null, "implied_fraction": 0.5}
```
Entrée (Échange 5 cartes) : `hand` fait 5 cartes, `board` est le **flop d'échange** (3 cartes,
ou 0 si on ne le connaît pas encore), et `can_swap` dit s'il reste un tour d'échange.
```json
{"variant": "swap", "hand": ["As","2d","7h","9c","Kd"], "board": ["Ah","Ac","3s"],
 "can_swap": true, "n_opponents": 2, "pot": 100, "to_call": 20, "n_sims": 10000}
```
`variant` vaut `"holdem"` par défaut, `can_swap` vaut `true` par défaut.

Sortie `200` :
```json
{"variant": "holdem", "equity": 0.62, "equity_ci": 0.009, "win": 0.60, "tie": 0.04, "lose": 0.36,
 "hand_name": "Carte haute", "swap": null, "pot_odds": 0.167,
 "expected_pot": 120, "ev": {"fold": 0, "call": 54.4, "raise": 61.2},
 "ev_call_direct": 54.4, "ev_call_implied": null, "p_set": null, "p_all_fold": 0.3,
 "raise_size": 140, "recommendation": "raise"}
```
En variante Échange, le serveur cherche d'abord le meilleur échange, puis **décide sur la main
d'après échange** : `equity`, `win/tie/lose`, `hand_name`, `ev` et `recommendation` portent donc
sur la main après échange, et `swap` détaille l'échange conseillé :
```json
"swap": {"give": [1,2], "take": [0,1], "given": ["2d","7h"], "taken": ["Ah","Ac"],
         "hand": ["As","Ah","Ac","9c","Kd"], "flop": ["2d","7h","3s"],
         "hand_name": "Brelan", "hand_name_before": "Carte haute",
         "equity_before": 0.231, "gain": 0.754}
```
`swap` vaut `null` si la variante est `holdem`, si `board` est vide, ou si `can_swap` est faux
(dernier tour d'enchères : la main est figée, mais le flop reste retiré du paquet).
`"give": []` = garder ses 5 cartes.

Erreur `400` : `{"error": "message"}`
- carte invalide, doublon entre main et board
- main ≠ `n_hole` cartes, board hors de `board_sizes`
  (Hold'em : 0, 3, 4 ou 5 — Échange : 0 ou 3)
- `n_opponents` hors de `[1, max_opponents]` (9 au Hold'em, 8 en Échange), `pot` < 0, `to_call` < 0
- `fold_equity` ∉ [0, 1], `raise_size` ≤ `to_call`
- `players_behind` ∉ [0, n_opponents], `effective_stack` < 0, `implied_fraction` ∉ [0, 1]
- `variant` inconnue

`hand_name` vaut `null` préflop (Hold'em sans board).

### `GET /api/health`
`{"status": "ok"}`

### `GET /api/variants`
La table des variantes, pour que le front se configure tout seul :
```json
{"holdem": {"name": "Texas Hold'em", "n_hole": 2, "final_board": 5, "board_sizes": [0,3,4,5],
            "streets": ["preflop","flop","turn","river"], "swap_streets": [],
            "max_players": 10, "max_swap": 0},
 "swap":   {"name": "Échange 5 cartes", "n_hole": 5, "final_board": 0, "board_sizes": [0,3],
            "streets": ["deal","swap1","swap2"], "swap_streets": ["swap1","swap2"],
            "max_players": 9, "max_swap": 3}}
```

### Mode JEU : `/api/game`
Toutes les routes acceptent `?viewer=<index>` (joueur dont on veut voir les cartes).
- `POST /api/game/new` `{"variant": "swap", "players": [{"name": "Moi"}, {"name": "Bot 1", "bot": true}], "stack": 1000, "small_blind": 5, "big_blind": 10}` → état, première main distribuée
- `GET /api/game/<id>` → état
- `POST /api/game/<id>/action` `{"action": "raise", "amount": 60}` → joue pour l'humain dont c'est le tour
- `POST /api/game/<id>/action` `{"action": "swap", "give": [1,2], "take": [0,1]}` → échange pendant une phase `swap`
- `POST /api/game/<id>/bot` → fait jouer **une** action à l'ordinateur dont c'est le tour
- `POST /api/game/<id>/next` → main suivante

État : `{"id", "variant", "n_hole", "max_swap", "final_board", "hand_no", "street", "phase",
"board", "pot", "button", "current", "current_bet", "sb", "bb",
"players": [{"name", "bot", "stack", "bet", "folded", "all_in", "out", "n_cards", "hole"}],
"legal": <voir legal() ci-dessus> | null,
"hand_over", "results": [{"name", "amount", "hand_name"}], "game_over", "winner", "log"}`.

En variante Échange, `board` est le flop d'échange (toujours 3 cartes) et ne compte dans la
main de personne ; `street ∈ {deal, swap1, swap2, showdown}` et `phase ∈ {bet, swap}`.

Erreurs : `400` action illégale, variante inconnue, trop de joueurs ; `404` partie inconnue.
