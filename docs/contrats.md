# Contrats

Toute modification passe par une PR validée par les 4 membres.

## Cartes
Chaîne de 2 caractères : rang `23456789TJQKA` + couleur `shdc`.
Exemples : `"As"`, `"Td"`, `"7h"`.

## Variantes (`backend/engine/variants.py`)
Deux variantes, décrites par une **table unique** côté back-end (`VARIANTS`). Le front n'en
garde aucune copie : il la lit au démarrage via `GET /api/variants`. Tout le reste du projet est commun.

| clé | nom | cartes en main | cartes communes comptant dans la main | rues | joueurs max |
|---|---|---|---|---|---|
| `holdem` | Texas Hold'em | 2 | 5 (le board) | `preflop`, `flop`, `turn`, `river` | 10 |
| `draw` | Poker 5 cartes | 5 | 0 | `deal`, `draw` | 7 |

```python
Variant(key, name, n_hole, final_board, board_sizes, streets, draw_streets,
        max_players, max_draw=0)
# n_hole      : cartes privées par joueur
# final_board : cartes communes comptant dans la main de chacun (0 en 5 cartes)
# board_sizes : tailles de `board` acceptées par /api/analyze ((0,) en 5 cartes)
# draw_streets: rues qui commencent par un tour de tirage
# max_draw    : cartes qu'on peut jeter et remplacer en une fois (5 en 5 cartes, 0 au Hold'em)
# max_opponents (propriété) = max_players - 1
```

Règles du **Poker 5 cartes** (five-card draw) : chaque joueur reçoit 5 cartes privées, il n'y
a aucune carte commune. La rue `draw` commence par un tour de tirage : à son tour, chaque
joueur encore en jeu jette de 0 à 5 cartes et en reçoit autant de la pioche. Les autres voient
**combien** il en prend, pas lesquelles. Les joueurs à tapis tirent aussi. Au showdown, la main
d'un joueur est exactement ses 5 cartes. Déroulement complet :
`donne → enchères → tirage → enchères → showdown` (2 tours d'enchères).
Si la pioche ne suffit pas, on remélange les cartes déjà jetées, sauf celles que le joueur
vient de jeter. 7 joueurs au plus (35 cartes distribuées) ; pour l'analyse, il faut
`5 × adversaires + 5 remplaçantes + 5 en main + cartes mortes ≤ 52`.
Pour jouer avec plusieurs tirages, ajouter des rues `draw2`, … à `streets` et `draw_streets`.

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
  paquet.

Appel typique : `equity(hand2, board, n)` au Hold'em. Le Poker 5 cartes a son propre Monte
Carlo, `draw_equity` (ci-dessous), car il faut y simuler le tirage de chacun.
`ValueError` si le paquet ne suffit pas (`n_hole * n_opponents + cartes à tirer > 52 - connues`).

```python
draw_equity(hand: list[str], n_opponents: int, n_sims: int = 2000, can_draw: bool = True,
            dead: list[str] = (), max_draw: int = 5, seed: int | None = None) -> dict
# {"discard", "discarded", "kept",              # écart conseillé : indices, cartes jetées, gardées
#  "share", "share_ci", "win", "tie", "lose",   # équité en jouant cet écart (comme equity)
#  "curve",                                     # curve[m - 1] = équité contre m adversaires
#  "equity_before", "gain",                     # équité si l'on reste servi, et gain du tirage
#  "hand_name", "options"}                      # main actuelle ; 5 meilleurs écarts {discard, discarded, equity}
# can_draw=False : main figée, seule l'option « servi » est évaluée
# dead : cartes connues hors jeu (celles qu'on a déjà jetées)

best_draw(hand, n_opponents=1, n_sims=600, max_draw=5, dead=(), seed=None) -> list[int]
discard_options(max_draw=5) -> list[tuple[int, ...]]   # les 32 écarts, `()` en premier
opponent_keep(cards_parsed) -> list[int]               # cartes gardées par un adversaire simulé
```
Modèle Monte Carlo (une simulation) : on mélange le paquet restant ; les premières cartes
sont les remplaçantes du héros, **communes aux 32 écarts** (nombres aléatoires communs, ce qui
rend la comparaison des écarts peu bruitée) ; chaque adversaire reçoit 5 cartes au hasard
puis **tire lui aussi** selon une stratégie standard (`opponent_keep`) : quinte ou mieux,
servi ; brelan, double paire, paire : il garde les cartes appariées ; sinon 4 cartes à la
couleur, puis 4 cartes consécutives ; sinon sa plus haute carte. On retient l'écart d'équité
maximale ; à égalité, celui qui jette le moins de cartes.
Hypothèse : on ignore ce que les mises et le nombre de cartes tirées révèlent des adversaires.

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
  **Hold'em uniquement** : en 5 cartes on passe `hand=None`, donc `p_set` vaut `null`
  (l'amélioration passe par le tirage, déjà compté dans l'équité de `draw_equity`).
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
act(action, amount=None, discard=None)
view(viewer=None) -> dict
hand_cards(player) -> list[str]   # cartes qui composent sa main au showdown
```
Moteur d'enchères **commun aux deux variantes** : blindes, relance minimum, tapis, pots
annexes, jeton impair à gauche du bouton, showdown. `ValueError` si la variante est inconnue
ou si le nombre de joueurs dépasse `max_players`.

Une main a deux phases possibles, `game.phase` :
- `"bet"` : tour d'enchères, `action ∈ {fold, check, call, raise, allin}`, `amount` = montant
  **total** misé sur la rue (« relance à ») ;
- `"draw"` : tour de tirage (Poker 5 cartes), `action = "draw"` avec `discard` (indices des
  cartes jetées, `≤ max_draw`) ; vide (ou `action = "stand"`) = servi. Toute action
  d'enchères y est illégale, et inversement. Les joueurs à tapis tirent aussi.

`legal()` renvoie `None` si ce n'est le tour de personne, sinon un dict qui annonce sa phase :
```python
{"phase": "bet",  "draw": None, "fold": bool, "check": bool, "call": bool,
 "call_amount": int, "raise": {"min", "max"} | None}
{"phase": "draw", "draw": {"max": int},
 "fold": False, "check": False, "call": False, "call_amount": 0, "raise": None}
```

Les bots (`game/bot.py`) décident avec `equity_curve` (Hold'em) ou `draw_equity` (5 cartes)
+ `analyze`, et jettent l'écart conseillé par `draw_equity` pendant le tirage :
```python
bot_action(game, n_sims=400, rng=None) -> dict   # à passer tel quel : game.act(**bot_action(game))
# {"action": "raise", "amount": 60} | {"action": "call"} | {"action": "check"} |
# {"action": "fold"} | {"action": "draw", "discard": [...]}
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
Entrée (Poker 5 cartes) : `hand` fait 5 cartes, pas de `board` ; `can_draw` dit si le tirage
est encore à venir, `dead` (facultatif) liste les cartes qu'on a déjà jetées.
```json
{"variant": "draw", "hand": ["As","Ad","7h","9c","Kd"], "can_draw": true, "dead": [],
 "n_opponents": 2, "pot": 100, "to_call": 20, "n_sims": 4000}
```
`variant` vaut `"holdem"` par défaut, `can_draw` vaut `true` par défaut. En 5 cartes,
`n_sims` est plafonné à 4000 (32 écarts évalués par simulation).

Sortie `200` :
```json
{"variant": "holdem", "equity": 0.62, "equity_ci": 0.009, "win": 0.60, "tie": 0.04, "lose": 0.36,
 "hand_name": "Carte haute", "draw": null, "pot_odds": 0.167,
 "expected_pot": 120, "ev": {"fold": 0, "call": 54.4, "raise": 61.2},
 "ev_call_direct": 54.4, "ev_call_implied": null, "p_set": null, "p_all_fold": 0.3,
 "raise_size": 140, "recommendation": "raise"}
```
En Poker 5 cartes, `equity`, `win/tie/lose`, `ev` et `recommendation` portent sur la main
**en jouant le meilleur tirage** (ou sur la main figée si `can_draw` est faux), `hand_name` est
la main actuelle, et `draw` détaille le tirage conseillé :
```json
"draw": {"discard": [2,3], "discarded": ["7h","9c"], "kept": ["As","Ad","Kd"],
         "equity_before": 0.62, "gain": 0.05,
         "options": [{"discard": [2,3], "discarded": ["7h","9c"], "equity": 0.67}, ...]}
```
`draw` vaut `null` au Hold'em, ou si `can_draw` est faux. `"discard": []` = rester servi.

Erreur `400` : `{"error": "message"}`
- carte invalide, doublon entre main, board et `dead`
- main ≠ `n_hole` cartes, board hors de `board_sizes`
  (Hold'em : 0, 3, 4 ou 5 — 5 cartes : aucun board)
- `n_opponents` hors de `[1, max_opponents]` (9 au Hold'em, 6 en 5 cartes), `pot` < 0, `to_call` < 0
- `fold_equity` ∉ [0, 1], `raise_size` ≤ `to_call`
- `players_behind` ∉ [0, n_opponents], `effective_stack` < 0, `implied_fraction` ∉ [0, 1]
- `variant` inconnue

`hand_name` vaut `null` préflop (Hold'em sans board).

### `GET /api/health`
`{"status": "ok"}`

### `GET /api/variants`
La table des variantes, lue par le front au démarrage (`loadVariants()` dans `app.js`) ;
`frontend/mock/variants.json` en est la copie exacte pour `USE_MOCK` :
```json
{"holdem": {"name": "Texas Hold'em", "n_hole": 2, "final_board": 5, "board_sizes": [0,3,4,5],
            "streets": ["preflop","flop","turn","river"], "draw_streets": [],
            "max_players": 10, "max_draw": 0},
 "draw":   {"name": "Poker 5 cartes", "n_hole": 5, "final_board": 0, "board_sizes": [0],
            "streets": ["deal","draw"], "draw_streets": ["draw"],
            "max_players": 7, "max_draw": 5}}
```

### Mode JEU : `/api/game`
Toutes les routes acceptent `?viewer=<index>` (joueur dont on veut voir les cartes).
- `POST /api/game/new` `{"variant": "draw", "players": [{"name": "Moi"}, {"name": "Bot 1", "bot": true}], "stack": 1000, "small_blind": 5, "big_blind": 10}` → état, première main distribuée
  - validé par `parse_new_game_request()` (`api/validation.py`) : 400 si variante inconnue, nombre de joueurs hors de `[2, max_players]`, paramètres non numériques ou si l'on n'a pas `0 < small_blind ≤ big_blind < stack`
  - toutes les routes `/<id>/…` renvoient 404 si la partie est inconnue
- `GET /api/game/<id>` → état
- `POST /api/game/<id>/action` `{"action": "raise", "amount": 60}` → joue pour l'humain dont c'est le tour
- `POST /api/game/<id>/action` `{"action": "draw", "discard": [1,2]}` → tirage pendant une phase `draw`
- `POST /api/game/<id>/bot` → fait jouer **une** action à l'ordinateur dont c'est le tour
- `POST /api/game/<id>/next` → main suivante

État : `{"id", "variant", "n_hole", "max_draw", "final_board", "hand_no", "street", "phase",
"board", "pot", "button", "current", "current_bet", "sb", "bb",
"players": [{"name", "bot", "stack", "bet", "folded", "all_in", "out", "n_cards", "drew",
"hole", "discards"}],
"legal": <voir legal() ci-dessus> | null,
"hand_over", "results": [{"name", "amount", "hand_name"}], "game_over", "winner", "log"}`.

En Poker 5 cartes, `board` est toujours vide ; `street ∈ {deal, draw, showdown}` et
`phase ∈ {bet, draw}`. `drew` = nombre de cartes tirées par le joueur (public, `null` avant son
tirage) ; `discards` = cartes qu'il a jetées, visibles comme `hole` (lui seul, ou au showdown).

Erreurs : `400` action illégale, variante inconnue, trop de joueurs ; `404` partie inconnue.
