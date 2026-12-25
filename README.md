# CortexReachy

CortexReachy est une bibliothèque Python expérimentale pour [Reachy Mini de Pollen Robotics](https://github.com/pollen-robotics/reachy_mini). La démo fait réagir deux robots virtuels à des signaux fictifs. L’adaptateur matériel permet à un serveur de confiance de recueillir une réaction ponctuelle avec la caméra et le micro.

| Objectif | Point de départ |
| --- | --- |
| Tester sans robot, compte ni caméra | [Simulation](#simulation) |
| Raccorder un robot sur le réseau local | [Déploiement](#déploiement) |
| Examiner les contrôles d’accès | [Tests sur deux sites](tests/test_homes.py) |

Cette édition fournit le cœur Python et une démo en console. Elle ne contient ni serveur Web ou mobile préconfiguré, ni service de synthèse vocale, ni application à installer depuis le catalogue Reachy Mini. CortexMux est facultatif et aucune connexion à un modèle n’est requise.

## Aperçu de Jarvis Web

![Jarvis Web en simulation 3D avec deux Reachy Mini, le site Belgique sélectionné et les capteurs désactivés](docs/jarvis-web.png)

Capture de l’interface de développement en fonctionnement. Le bouton **Rire** déclenche une réaction synthétique sur le site sélectionné. Les commandes de caméra, de micro et de voix restent désactivées pendant cette démonstration. La version publique reproduit ce scénario en console avec `--be laugh`. Le serveur Web et sa configuration restent hors de cette distribution.

## Projets nécessaires

| Projet | Rôle | Quand l’installer |
| --- | --- | --- |
| [CortexIdentity](https://github.com/tmcuh1982/CortexIdentity) | Vérifie les sessions et leur révocation | Obligatoire |
| [CortexPolicy](https://github.com/tmcuh1982/CortexPolicy) | Décide des droits de lecture et d’écriture par site | Obligatoire |
| [CortexMemory](https://github.com/tmcuh1982/CortexMemory) | Conserve les préférences et contrôle la portée des données | Obligatoire |
| [SDK Reachy Mini](https://github.com/pollen-robotics/reachy_mini) | Simule les antennes et communique avec le robot | Démo ou matériel |
| [MediaPipe](https://github.com/google-ai-edge/mediapipe) | Mesure les repères du visage | Capture sur robot uniquement |
| [CortexMux](https://github.com/tmcuh1982/CortexMux) | Achemine les demandes vers les modèles de conversation et de vision de Jarvis Web | Facultatif, inutile pour les tests et la démo console |

## Installation

Installer Git et [uv](https://docs.astral.sh/uv/getting-started/installation/). Dans un dossier vide, cloner les quatre projets côte à côte. Les chemins relatifs de `pyproject.toml` dépendent de ces noms. Commandes pour macOS ou Linux.

```sh
git clone https://github.com/tmcuh1982/CortexIdentity.git
git clone https://github.com/tmcuh1982/CortexPolicy.git
git clone https://github.com/tmcuh1982/CortexMemory.git
git clone https://github.com/tmcuh1982/CortexReachy.git
# Reproduire les versions testées dans ces nouveaux clones
git -C CortexIdentity switch --detach 77d4025a6672
git -C CortexPolicy switch --detach 89d3ced4ce6f
git -C CortexMemory switch --detach 5b7578a39327
cd CortexReachy
uv sync --locked --python 3.14
uv run --offline pytest -q
```

Le fichier `uv.lock` ne fixe pas les révisions des trois dépôts voisins. Les commandes ci-dessus sélectionnent un ensemble compatible. Si la démo renvoie `PermissionError`, vérifiez les versions et relancez les tests avant tout changement de droits.

## Simulation

Depuis CortexReachy, créer un environnement Python 3.12 séparé. La version du SDK est fixée car [la démo](examples/jarvis_sim.py) importe directement son simulateur interne.

```sh
uv venv --python 3.12 .venv-mini
uv pip install --python .venv-mini/bin/python . ../CortexIdentity ../CortexPolicy ../CortexMemory "reachy-mini==1.16.0"
.venv-mini/bin/python examples/jarvis_sim.py --be smile --pl uncertain
```

Attendre les lignes `BE · smile` puis `PL · uncertain` avec les angles des antennes. Les deux sites de démonstration partagent une préférence dans une base temporaire supprimée à la sortie. Essayer aussi `laugh` ou `downturned`. Aucun démon réseau, son ou mouvement physique.

## Déploiement

Le serveur exécute CortexReachy sur un ordinateur du réseau privé. Le démon Reachy Mini doit déjà fonctionner. [MiniSensors](src/cortexreachy/live.py) utilise le mode réseau du SDK, sans démarrage automatique du démon. Les gestes de la démo restent simulés.

1. Suivre le [guide officiel du SDK](https://huggingface.co/docs/reachy_mini/SDK/installation) pour le modèle du robot et le système hôte. Sur Wireless, vérifier le démon embarqué dans le tableau de bord. Pour Lite, préparer le poste USB avec le guide Pollen Robotics. La capture USB directe reste à intégrer. Ne pas exposer le démon à Internet.
2. Sur le serveur, terminer l’installation précédente, vérifier les prérequis GStreamer du SDK et installer MediaPipe avec `uv pip install --python .venv-mini/bin/python mediapipe`. Télécharger le modèle [Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/python) et le conserver hors du dépôt.
3. Vérifier les imports sans ouvrir les capteurs avec `.venv-mini/bin/python -c "import reachy_mini, mediapipe, cortexreachy.live"`. Vérifier séparément l’adresse du robot et le port du démon (8000 par défaut).
4. Intégrer la fonction ci-dessous au serveur. Fournir un objet `Robot` provisionné pour le site et une session authentifiée. Charger l’hôte et le chemin du modèle depuis la configuration locale.

```python
from pathlib import Path
from cortexreachy.live import Endpoint, MiniSensors


def observer(robot, hote, fichier_modele, parler, accord_local):
    appareil = robot.device
    capteurs = MiniSensors(
        {appareil.site: Endpoint(appareil, hote)}, Path(fichier_modele)
    )
    return robot.present_live(parler, capteurs, consent_and_presence=accord_local)
```

Le serveur doit fournir les deux fonctions suivantes.

- `parler(texte)` termine la restitution avant de rendre la main.
- `accord_local(appareil, personne)` revérifie l’accord pour les deux capteurs et la présence exclusive de la personne authentifiée à chaque appel. Renvoyer `False` en cas de doute. Les flux peuvent commencer dès la connexion et continuer pendant un appel bloquant.

CortexIdentity établit l’identité. CortexPolicy et CortexMemory doivent tous deux autoriser l’opération. Réserver `configure_resident` au serveur et `simulate_phone` aux essais fictifs. Un visage ou un rire ne prouve aucune identité. Ne jamais journaliser de secrets, de souvenirs ni de captures.

Avant mise en service, vérifier le refus sans accord, puis qualifier chaque appareil avec un volontaire consentant. La mesure dure environ deux secondes après la réplique. Une observation ambiguë peut produire `uncertain`. La connexion se ferme à la sortie de l’appel. Pour arrêter la capture, cesser les appels et fermer le processus hôte. Les tests automatisés utilisent des doublures et ne valident pas le matériel.

## Vérifications hors ligne

Après installation des dépendances de développement, exécuter depuis la racine du dépôt avec des données fictives.

```sh
export UV_OFFLINE=1
uv run pytest
uv run mypy src
uv run ruff check .
uv run ruff format --check .
```

## Proposer un changement

[Demander une évolution ou signaler un bug](https://github.com/tmcuh1982/CortexReachy/issues/new/choose) ne nécessite aucun fork. Pour proposer du code, consultez le [guide de contribution](CONTRIBUTING.md) et la [feuille de route](ROADMAP.md). Le projet reste sous [licence MIT](LICENSE).
