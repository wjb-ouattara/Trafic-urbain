# Trafic urbain : simulateur et générateur de données

SUMO fait rouler les véhicules, la page web montre la ville, et les capteurs simulés écrivent les données.

## Lancer

Python 3.10 ou plus récent.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt

python -m simulateur.construire_ville      # Casablanca, secteur Twin Center / Maârif
python -m simulateur.serveur               # puis ouvrir http://localhost:8000
```

Si OpenStreetMap est saturé, une petite ville finlandaise est fournie :
`python -m simulateur.construire_ville --osm exemples/demo.osm`

Autre quartier : `--bbox sud,ouest,nord,est` (rester sous 2 km de côté pour commencer).

## Générer un jeu de données sans interface

```bash
python -m simulateur.generer --minutes 60 --graine 1 --accidents 3
```

## Fichiers produits (`data/executions/<date>-graine<N>/`)

| Fichier | Contenu | Usage |
|---|---|---|
| `observations.jsonl` | Mesures des capteurs : bruit, pertes, retards | Seule entrée autorisée du modèle |
| `verite.jsonl` | Vitesse réelle par rue et par minute | Évaluation uniquement |
| `evenements.jsonl` | Accidents, pannes, changements de demande | Analyse des scénarios |

`heure_mesure` est l'instant mesuré, `heure_arrivee` celui où la donnée atteint le système.
Les deux sont en secondes simulées. Les lignes sont dans l'ordre d'arrivée.

## Code

- `construire_ville.py` : OpenStreetMap vers réseau SUMO, capteurs, trajets, calibrage du débit
- `moteur.py` : simulation, capteurs, accidents
- `serveur.py` : boucle temps réel et WebSocket
- `generer.py` : génération rapide sans interface
- `web/` : carte 3D avec deck.gl

## Limites connues

- Les trajets sont aléatoires et le débit est calibré pour rester fluide, pas sur des comptages réels.
- Un véhicule bloqué 10 minutes est déplacé par SUMO. Le compteur « Déblocages forcés » le signale.
- Les restrictions de virage d'OpenStreetMap ne sont pas téléchargées.

Données cartographiques © contributeurs OpenStreetMap (ODbL). Simulation : Eclipse SUMO.
