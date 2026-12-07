# Poker Bot — Aide à la décision au poker

Application web : back-end Flask (API REST) + front-end séparé.

## Deux variantes de poker

Le choix se fait sur le **premier écran**. Les deux variantes offrent exactement les mêmes
options par la suite (modes, nombre de joueurs, blindes, tapis, conseils du bot).

- **Texas Hold'em No-Limit** — 2 cartes en main, un board commun de 5 cartes qui se dévoile
  en trois rues (flop, turn, river).
- **Poker 5 cartes** (five-card draw) — 5 cartes en main, **aucune carte commune**. Au tirage,
  chacun, à son tour, jette autant de cartes qu'il veut (0 à 5) et en reprend autant dans la
  pioche, face cachée : les autres voient combien il en prend, pas lesquelles. Au showdown,
  la main d'un joueur est exactement ses 5 cartes. Une main se déroule ainsi :

  ```
  DONNE      5 cartes privées à chacun
             └─ tour d'enchères (blindes)
  TIRAGE     chacun, à son tour, jette 0 à 5 cartes et en tire autant dans la pioche
             └─ tour d'enchères
  SHOWDOWN   la meilleure main de 5 cartes remporte le pot
  ```

  Table de 7 joueurs au plus. Si la pioche s'épuise pendant le tirage, on remélange les
  cartes déjà jetées (sauf celles que le joueur vient de jeter). Les joueurs à tapis tirent
  aussi, mais ne misent plus.

## Deux modes de jeu

- **TRICHE** : on entre sa main (et le board au Hold'em), l'appli calcule l'équité
  et recommande fold / call / raise — cotes implicites, multiway, fold equity par adversaire.
  En Poker 5 cartes, elle indique **en plus quelles cartes jeter** et de combien cela
  fait progresser l'équité ; le bouton « 🔄 Tirer » applique ce conseil.
- **JEU** : une vraie partie, en solo contre des bots qui décident avec notre moteur
  (Monte Carlo + module décision), ou en multijoueur local sur le même ordinateur.

## Lancer le projet

```bash
# Back-end
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows : voir plus bas
pip install -r requirements.txt
python app.py                    # ouvrir http://localhost:5000

# Tests
pytest
```

Windows PowerShell : `.venv\Scripts\Activate.ps1` (si bloqué : `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`).

Flask sert aussi le front-end : une seule commande suffit.
Pour développer le front seul : `cd frontend; python -m http.server 8000`.

Dans `frontend/app.js`, `USE_MOCK = true` utilise `mock/variants.json` et `mock/analyze.json`
sans back-end (`mock/variants.json` est vérifié par un test : il reste identique à `/api/variants`).

---

# Architecture du projet

## Vue d'ensemble

Le projet est découpé en **couches**. Chaque couche ne connaît que celles du dessous :
il n'y a aucune dépendance circulaire, et on peut tester chaque couche isolément.

```
        ┌──────────────────────────────────────────────────────────┐
        │  frontend/            index.html · app.js · game.js      │  pôle D
        │                       affichage, animations, saisie      │
        └───────────────────────────┬──────────────────────────────┘
                                    │  fetch (JSON, HTTP)
        ┌───────────────────────────▼──────────────────────────────┐
        │  backend/app.py       point d'entrée Flask               │
        │                       sert l'API *et* le front-end       │
        └───────────────────────────┬──────────────────────────────┘
                                    │
        ┌───────────────────────────▼──────────────────────────────┐
        │  backend/api/         validation.py · routes.py          │  pôle C
        │                       game_routes.py                    │
        │                       HTTP ↔ Python, aucune règle de jeu │
        └──────────┬───────────────────────────────┬───────────────┘
                   │                               │
        ┌──────────▼─────────────┐     ┌───────────▼───────────────┐
        │  backend/game/         │     │  backend/decision/        │  pôle B
        │  table.py · bot.py     │────▶│  decision.py              │
        │  enchères, pots,       │     │  cotes, EV, recommandation│
        │  showdown, phases      │     │  (ne voit que des nombres)│
        └──────────┬─────────────┘     └───────────────────────────┘
                   │
        ┌──────────▼───────────────────────────────────────────────┐
        │  backend/engine/      variants.py · cards.py             │  pôle A
        │                       evaluator.py · montecarlo.py       │
        │                       draw.py                            │
        │                       cartes, mains, équité, tirages     │
        └──────────────────────────────────────────────────────────┘
```

`decision/` est volontairement **indépendant** du moteur : il ne reçoit que des nombres
(équité, pot, mise à suivre…). C'est pour cela qu'il sert aux deux variantes sans une ligne
de changement.

## Arborescence commentée

```
poker-bot/
├── README.md                    ce fichier
├── docs/contrats.md             LE contrat entre les 4 pôles : signatures, formules, API
├── .github/workflows/ci.yml     CI : pytest sur chaque push et chaque PR
│
├── backend/
│   ├── app.py                   crée l'app Flask, branche les blueprints, sert frontend/
│   ├── requirements.txt         flask, flask-cors, pytest
│   │
│   ├── engine/                  ── pôle A : les cartes et les probabilités ──
│   │   ├── variants.py          table des variantes (Hold'em / 5 cartes) : LA source de vérité
│   │   ├── cards.py             "As" ↔ (rang, couleur), paquet de 52, validité d'une carte
│   │   ├── evaluator.py         score d'une main de 5 à 7 cartes, en un entier comparable
│   │   ├── montecarlo.py        équité par simulation : equity(), equity_curve()
│   │   └── draw.py              tirage 5 cartes : draw_equity(), best_draw(), opponent_keep()
│   │
│   ├── decision/                ── pôle B : l'aide à la décision ──
│   │   └── decision.py          cote du pot, EV de call/raise, cotes implicites, reco
│   │
│   ├── game/                    ── la partie elle-même ──
│   │   ├── table.py             classe Game : blindes, enchères, tirages, pots annexes, showdown
│   │   └── bot.py               joueurs ordinateur : equity_curve / draw_equity + analyze
│   │
│   ├── api/                     ── pôle C : la frontière HTTP ──
│   │   ├── validation.py        contrôle et normalise tout ce qui entre (une seule porte) :
│   │   │                        parse_analyze_request(), parse_new_game_request()
│   │   ├── routes.py            /api/health, /api/variants, /api/analyze  (mode TRICHE)
│   │   └── game_routes.py       /api/game/*  (mode JEU), parties gardées en mémoire
│   │
│   └── tests/                   ── pôle C : les tests ──
│       ├── conftest.py          ajoute backend/ au sys.path
│       ├── test_cards.py        représentation des cartes
│       ├── test_evaluator.py    ordre des mains, cas limites (roue, kickers)
│       ├── test_montecarlo.py   équité : bornes, cohérence, convergence
│       ├── test_decision.py     formules d'EV et recommandations
│       ├── test_validation.py   entrées refusées / normalisées par api/validation.py
│       ├── test_draw.py         Poker 5 cartes : stratégie de tirage et équité
│       ├── test_game.py         déroulement d'une main, pots annexes, tirages
│       └── test_api.py          routes, codes d'erreur (404, 400) de chaque route, parties complètes
│
└── frontend/                    ── pôle D : l'interface ──
    ├── index.html               une seule page ; le mode et la variante sont des data-attributs
    ├── style.css                table, croupier, cartes, panneaux ; variantes en CSS
    ├── app.js                   variantes, cases de cartes, sélecteur, mode TRICHE, écrans de départ
    ├── game.js                  mode JEU : boucle de jeu, sièges, tirages, animations
    ├── mock/variants.json       copie exacte de /api/variants (contrôlée par test_api.py)
    ├── mock/analyze.json        réponse d'exemple pour travailler sans back-end
    └── assets/                  dealer.png (optionnel : sinon le croupier SVG est utilisé)
```

Chaque paquet Python a un `__init__.py` qui ré-exporte son interface publique : c'est lui
qui permet d'écrire `from engine import equity, draw_equity` ou `from game import Game` sans
connaître le découpage interne en fichiers. Les couches du dessus passent par ces
ré-exports, jamais par les modules internes — sauf pour `engine.variants` et `engine.cards`,
importés explicitement là où c'est plus lisible.

## Le flux d'une analyse (mode TRICHE)

```
clic sur « Analyser »                                       frontend/app.js
  └─ runAnalysis() construit le payload JSON
       └─ POST /api/analyze ─────────────────────────────▶  api/routes.py
            ├─ parse_analyze_request()                      api/validation.py
            │    vérifie les cartes, les doublons, les bornes, la variante
            ├─ Hold'em : equity() + equity_curve()                     engine/montecarlo.py
            ├─ 5 cartes : draw_equity()                                engine/draw.py
            │    les 32 écarts possibles simulés ensemble, adversaires qui tirent aussi ;
            │    l'équité retenue est celle du meilleur écart
            └─ analyze(equity, pot, to_call, …)                        decision/decision.py
                 cote du pot, EV de fold/call/raise, recommandation
       ◀──────── JSON {equity, ev, recommendation, draw, …}
  └─ renderResult() : barre win/tie/lose, grille d'EV, conseil de tirage, surlignage des cases
```

## Le flux d'une main (mode JEU)

Toute la règle du jeu est **côté serveur** : le front n'affiche que l'état reçu et anime les
changements. Une seule instance de `Game` par partie, gardée en mémoire du serveur
(dictionnaire `GAMES`, 50 parties au plus).

> **Limite assumée.** Cet état en mémoire suppose un seul processus serveur et disparaît au
> redémarrage. Pour plusieurs processus, il faudrait stocker les parties à part (base de
> données ou Redis), ce qui ferait passer l'architecture client-serveur de 2 à 3 tiers.

```
startGame()  ──POST /api/game/new──▶  Game(variant=…) + start_hand()
                                       distribue, pose les blindes
  ◀── état complet (cartes du seul `viewer` visibles)

boucle gameLoop()  (frontend/game.js)
  │
  ├─ au tour d'un bot      ──POST /api/game/<id>/bot──▶  game.act(**bot_action(game))
  │                                                       une seule action par appel,
  │                                                       pour que le front puisse animer
  ├─ au tour d'un humain, phase « bet »
  │    clic Suivre/Relancer ──POST …/action {action, amount}──▶  game.act(...)
  │
  ├─ au tour d'un humain, phase « draw »   [Poker 5 cartes]
  │    clics sur les cartes  ─▶ sélection locale (G.sel)
  │    clic « Tirer »        ──POST …/action {action:"draw", discard}──▶  game.act(...)
  │
  └─ main terminée  ──POST /api/game/<id>/next──▶  start_hand()
```

Côté serveur, `Game._advance_turn()` est le cœur du déroulement : il donne la parole au
joueur suivant, et quand le tour est bouclé il passe à la rue suivante — en distribuant des
cartes communes au Hold'em, en ouvrant le tour de tirage en Poker 5 cartes.

## Comment les deux variantes se branchent

Il n'y a **pas** deux moteurs : une seule table de configuration décrit les différences, et
tout le code la lit.

| Couche | Ce qui change |
|---|---|
| `engine/variants.py` | la table `VARIANTS` : `n_hole`, `final_board`, `streets`, `draw_streets`, `max_players`, `max_draw` |
| `engine/montecarlo.py` | trois paramètres (`n_hole`, `final_board`, `dead`) dont les défauts sont ceux du Hold'em |
| `engine/draw.py` | module ajouté, utilisé par le seul Poker 5 cartes (son propre Monte Carlo) |
| `decision/decision.py` | **rien** : il ne voit que des nombres |
| `game/table.py` | la suite des rues vient de la variante ; la phase `draw` s'insère avant le tour d'enchères de la rue `draw` |
| `game/bot.py` | équité via `draw_equity` en 5 cartes ; pendant le tirage, il jette l'écart conseillé |
| `api/` | `variant` est validé puis transmis ; `/api/analyze` renvoie en plus le champ `draw` |
| `frontend/` | **aucune copie** : `VARIANTS` est chargé au démarrage via `GET /api/variants`, puis pilote le nombre de cases, les libellés et le CSS (`data-variant`) |

En pratique, **ajouter une troisième variante** demande : une entrée dans `VARIANTS` (côté
serveur seulement, le front la reçoit par l'API), et du code neuf seulement pour une mécanique vraiment nouvelle (comme
`engine/draw.py` l'a été pour le tirage).

## Règles de travail

- Les signatures, les formules et l'API sont figées dans [`docs/contrats.md`](docs/contrats.md) :
  on le lit avant de coder, on le met à jour dans la même PR que le code.
- Un dossier par pôle : `backend/engine` (A), `backend/decision` (B), `backend/api` +
  `backend/tests` (C), `frontend` (D).
- Chacun ne modifie que son dossier. `docs/contrats.md`, `backend/app.py` et
  `backend/engine/variants.py` sont partagés : PR relue obligatoire.
- Les couches basses ne remontent jamais : `engine` n'importe ni `api` ni `game`,
  `decision` n'importe rien du projet.
- `main` doit toujours tourner de bout en bout et la CI être verte.
