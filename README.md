# Poker Bot — Aide à la décision au poker

Application web : back-end Flask (API REST) + front-end séparé.

## Deux variantes de poker

Le choix se fait sur le **premier écran**. Les deux variantes offrent exactement les mêmes
options par la suite (modes, nombre de joueurs, blindes, tapis, conseils du bot).

- **Texas Hold'em No-Limit** — 2 cartes en main, un board commun de 5 cartes qui se dévoile
  en trois rues (flop, turn, river).
- **Échange 5 cartes** — 5 cartes en main et un flop commun de 3 cartes posé face visible.
  À son tour, un joueur donne de 0 à 3 cartes de sa main contre autant de cartes du flop :
  le flop reste toujours à 3 cartes, et ce qu'un joueur jette devient visible et disponible
  pour les suivants. Au showdown, la main d'un joueur est exactement ses 5 cartes.
  Une main se déroule ainsi :

  ```
  DONNE      5 cartes privées à chacun + flop commun de 3 cartes
             └─ tour d'enchères (blindes)
  ÉCHANGE 1  chacun, à son tour, échange 0 à 3 cartes avec le flop
             └─ tour d'enchères
  ÉCHANGE 2  chacun, à son tour, échange 0 à 3 cartes avec le flop
             └─ tour d'enchères
  SHOWDOWN   la meilleure main de 5 cartes remporte le pot
  ```

  Le paquet limite la table à 9 joueurs (`5 × 9 + 3 = 48 ≤ 52`). Les joueurs à tapis
  échangent aussi, mais ne misent plus.

## Deux modes de jeu

- **TRICHE** : on entre sa main (et le board, ou le flop d'échange), l'appli calcule l'équité
  et recommande fold / call / raise — cotes implicites, multiway, fold equity par adversaire.
  En variante Échange, elle indique **en plus quelles cartes échanger** et de combien cela
  fait progresser l'équité.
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

Dans `frontend/app.js`, `USE_MOCK = true` utilise `mock/analyze.json` sans back-end.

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
        │                       swap.py                            │
        │                       cartes, mains, équité, échanges    │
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
│   │   ├── variants.py          table des variantes (Hold'em / Échange) : LA source de vérité
│   │   ├── cards.py             "As" ↔ (rang, couleur), paquet de 52, validité d'une carte
│   │   ├── evaluator.py         score d'une main de 5 à 7 cartes, en un entier comparable
│   │   ├── montecarlo.py        équité par simulation : equity(), equity_curve()
│   │   └── swap.py              échanges main ↔ flop : swap_options(), best_swap()
│   │
│   ├── decision/                ── pôle B : l'aide à la décision ──
│   │   └── decision.py          cote du pot, EV de call/raise, cotes implicites, reco
│   │
│   ├── game/                    ── la partie elle-même ──
│   │   ├── table.py             classe Game : blindes, enchères, échanges, pots annexes, showdown
│   │   └── bot.py               joueurs ordinateur : equity_curve + analyze + best_swap
│   │
│   ├── api/                     ── pôle C : la frontière HTTP ──
│   │   ├── validation.py        contrôle et normalise tout ce qui entre (une seule porte)
│   │   ├── routes.py            /api/health, /api/variants, /api/analyze  (mode TRICHE)
│   │   └── game_routes.py       /api/game/*  (mode JEU), parties gardées en mémoire
│   │
│   └── tests/                   ── pôle C : les tests ──
│       ├── conftest.py          ajoute backend/ au sys.path
│       ├── test_cards.py        représentation des cartes
│       ├── test_evaluator.py    ordre des mains, cas limites (roue, kickers)
│       ├── test_montecarlo.py   équité : bornes, cohérence, convergence
│       ├── test_decision.py     formules d'EV et recommandations
│       ├── test_swap.py         variante Échange : échanges et équité à 5 cartes
│       ├── test_game.py         déroulement d'une main, pots annexes, phases d'échange
│       └── test_api.py          routes, codes d'erreur, parties complètes
│
└── frontend/                    ── pôle D : l'interface ──
    ├── index.html               une seule page ; le mode et la variante sont des data-attributs
    ├── style.css                table, croupier, cartes, panneaux ; variantes en CSS
    ├── app.js                   variantes, cases de cartes, sélecteur, mode TRICHE, écrans de départ
    ├── game.js                  mode JEU : boucle de jeu, sièges, tours d'échange, animations
    ├── mock/analyze.json        réponse d'exemple pour travailler sans back-end
    └── assets/                  dealer.png (optionnel : sinon le croupier SVG est utilisé)
```

Chaque paquet Python a un `__init__.py` qui ré-exporte son interface publique : c'est lui
qui permet d'écrire `from engine import equity, best_swap` ou `from game import Game` sans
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
            ├─ best_swap(main, flop)        [variante Échange seulement]
            │    les 56 échanges possibles, on garde le meilleur       engine/swap.py
            ├─ equity() + equity_curve()                               engine/montecarlo.py
            │    simulations sur la main *d'après échange*
            └─ analyze(equity, pot, to_call, …)                        decision/decision.py
                 cote du pot, EV de fold/call/raise, recommandation
       ◀──────── JSON {equity, ev, recommendation, swap, …}
  └─ renderResult() : barre win/tie/lose, grille d'EV, conseil d'échange, surlignage des cases
```

## Le flux d'une main (mode JEU)

Toute la règle du jeu est **côté serveur** : le front n'affiche que l'état reçu et anime les
changements. Une seule instance de `Game` par partie, gardée en mémoire du serveur.

```
startGame()  ──POST /api/game/new──▶  Game(variant=…) + start_hand()
                                       distribue, pose les blindes (et le flop en Échange)
  ◀── état complet (cartes du seul `viewer` visibles)

boucle gameLoop()  (frontend/game.js)
  │
  ├─ au tour d'un bot      ──POST /api/game/<id>/bot──▶  game.act(**bot_action(game))
  │                                                       une seule action par appel,
  │                                                       pour que le front puisse animer
  ├─ au tour d'un humain, phase « bet »
  │    clic Suivre/Relancer ──POST …/action {action, amount}──▶  game.act(...)
  │
  ├─ au tour d'un humain, phase « swap »   [variante Échange]
  │    clics sur les cartes  ─▶ sélection locale (G.sel)
  │    clic « Échanger »     ──POST …/action {action:"swap", give, take}──▶  game.act(...)
  │
  └─ main terminée  ──POST /api/game/<id>/next──▶  start_hand()
```

Côté serveur, `Game._advance_turn()` est le cœur du déroulement : il donne la parole au
joueur suivant, et quand le tour est bouclé il passe à la rue suivante — en distribuant des
cartes communes au Hold'em, en ouvrant une phase d'échange en variante Échange.

## Comment les deux variantes se branchent

Il n'y a **pas** deux moteurs : une seule table de configuration décrit les différences, et
tout le code la lit.

| Couche | Ce qui change |
|---|---|
| `engine/variants.py` | la table `VARIANTS` : `n_hole`, `final_board`, `streets`, `swap_streets`, `max_players`, `max_swap` |
| `engine/montecarlo.py` | trois paramètres (`n_hole`, `final_board`, `dead`) dont les défauts sont ceux du Hold'em |
| `engine/swap.py` | module ajouté, utilisé par la seule variante Échange |
| `decision/decision.py` | **rien** : il ne voit que des nombres |
| `game/table.py` | la suite des rues vient de la variante ; la phase `swap` s'insère avant chaque tour d'enchères |
| `game/bot.py` | pendant une phase `swap`, il appelle `best_swap` au lieu de `analyze` |
| `api/` | `variant` est validé puis transmis ; `/api/analyze` renvoie en plus le champ `swap` |
| `frontend/` | une table `VARIANTS` jumelle pilote le nombre de cases, les libellés et le CSS (`data-variant`) |

En pratique, **ajouter une troisième variante** demande : une entrée dans `VARIANTS` (des
deux côtés), et du code neuf seulement pour une mécanique vraiment nouvelle (comme
`engine/swap.py` l'a été pour l'échange).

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
