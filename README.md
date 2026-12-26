# CortexReachy

CortexReachy est une bibliothèque Python expérimentale pour [Reachy Mini de Pollen Robotics](https://github.com/pollen-robotics/reachy_mini). La démo fait réagir deux robots virtuels à des signaux fictifs. L’adaptateur matériel permet à un serveur de confiance de recueillir une réaction ponctuelle avec la caméra et le micro.

| Objectif | Point de départ |
| --- | --- |
| Installer et lancer la démo | [Installation rapide](#installation-rapide) |
| Essayer un modèle local | [CortexMux facultatif](#cortexmux-facultatif) |
| Tester sans robot, compte ni caméra | [Simulation](#simulation) |
| Raccorder un robot sur le réseau local | [Déploiement](#déploiement) |
| Examiner les contrôles d’accès | [Tests sur deux sites](tests/test_homes.py) |

Deux modes de simulation sont disponibles, en console et dans le navigateur. Les deux utilisent un résident fictif et une mémoire temporaire. Aucun compte, modèle de langage ou robot physique requis.

![Démo publique de Jarvis montrant les deux robots et la réponse à un rire simulé](docs/jarvis-web.png)

## Projets nécessaires

| Projet | Rôle | Quand l’installer |
| --- | --- | --- |
| [CortexIdentity](https://github.com/tmcuh1982/CortexIdentity) | Vérifie les sessions et leur révocation | Obligatoire |
| [CortexPolicy](https://github.com/tmcuh1982/CortexPolicy) | Décide des droits de lecture et d’écriture par site | Obligatoire |
| [CortexMemory](https://github.com/tmcuh1982/CortexMemory) | Conserve les préférences et contrôle la portée des données | Obligatoire |
| [SDK Reachy Mini](https://github.com/pollen-robotics/reachy_mini) | Simule les antennes et communique avec le robot | Démo ou matériel |
| [MediaPipe](https://github.com/google-ai-edge/mediapipe) | Mesure les repères du visage | Capture sur robot uniquement |
| [CortexMux](https://github.com/tmcuh1982/CortexMux) | Génère une salutation sur demande explicite | Facultatif, désactivé par défaut |

## Installation rapide

Sur macOS ou Linux, extraire le ZIP dans un nouveau dossier. Prévoir Python 3.9 ou ultérieur pour le lanceur, Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js avec npm et un navigateur WebGL 2. Depuis le dossier CortexReachy, lancer les deux commandes suivantes dans le Terminal.

```sh
sh Installer-Demo.command
sh Jarvis-Demo.command
```

Ouvrir [Jarvis sur cet ordinateur](http://127.0.0.1:8797/). Pour arrêter, utiliser Ctrl+C. Sur Mac, les deux fichiers peuvent aussi être ouverts par double-clic si les permissions le permettent.

L’assistant réutilise les révisions compatibles des trois projets Cortex ou les télécharge depuis leurs dépôts publics dans `.demo-deps/`. Il ne change pas les branches voisines. Il prépare Python 3.12 dans `.venv-web`, installe Three.js dans le dossier dédié à la démo et exécute les tests Web et CortexMux avec des données fictives. L’installation standard peut contacter GitHub, les registres de paquets et le service de téléchargement de Python. Aucune connexion à un modèle au démarrage.

- `sh Installer-Demo.command --offline` installe depuis les sources et caches présents, sans téléchargement. Une dépendance manquante interrompt l’installation.
- `sh Installer-Demo.command --check` vérifie les sources et lance les tests sans réinstaller.
- En cas de copie incompatible dans `.demo-deps/`, conserver les modifications éventuelles et extraire l’archive dans un dossier neuf.
- La procédure manuelle ci-dessous est utile pour développer le cœur ou sélectionner les versions séparément. Elle ne s’ajoute pas à l’installation rapide.

## CortexMux facultatif

Le mode standard reste autonome. Pour tester une salutation, disposer d’un [serveur CortexMux v2](https://github.com/tmcuh1982/CortexMux/blob/main/docs/server.md) de confiance, sur cette machine, avec une route locale dédiée aux sorties structurées. La passerelle peut elle-même contacter un fournisseur distant selon sa configuration. Vérifier son routage avant activation.

1. Créer le modèle local avec `sh Installer-Demo.command --init-mux ~/.config/cortexreachy/demo.toml`. Cette commande ne lance aucune installation. Elle refuse les chemins dans le projet et les fichiers existants.
2. Dans ce fichier, renseigner le port de la passerelle, distinct du port Web. Recopier depuis le catalogue authentifié `GET /v1/models` les champs `id` (dans `alias`), `physical_model` et `binding_id` de la même entrée. Choisir une entrée avec `structured` dans les opérations et `capture_private` à false.
3. Renseigner `token_file` avec le chemin absolu du fichier de jeton existant, hors dépôt, appartenant à l’utilisateur et accessible à lui seul (mode 0600). Ne jamais mettre le jeton dans le TOML, le navigateur, la commande ou un ticket.
4. Lancer `sh Jarvis-Demo.command --mux-config ~/.config/cortexreachy/demo.toml`. Cliquer sur **Envoyer cette consigne à CortexMux** pour demander une salutation. Relancer sans cette option pour désactiver CortexMux.

Le bouton appelle uniquement le serveur Web local. Celui-ci vérifie le catalogue sur 127.0.0.1 et transmet à la passerelle la consigne fictive affichée et les paramètres techniques requis. Le jeton reste entre les deux serveurs locaux. Aucune saisie libre, donnée de profil, conversation, image ou mesure des robots ne fait partie de la demande. Une identité non vérifiée, une liaison modifiée ou une erreur interrompt la génération sans répétition ni changement de modèle. La simulation reste utilisable.

## Installation manuelle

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
python3 examples/check_cortex.py
uv sync --locked --python 3.14
uv run --offline pytest -q
```

Le fichier `uv.lock` ne fixe pas les révisions des trois dépôts voisins. Les commandes ci-dessus sélectionnent un ensemble compatible. Si la démo renvoie `PermissionError`, vérifiez les versions et relancez les tests avant tout changement de droits.

## Démo Web

Pour une installation manuelle, utiliser Python 3.12 dans un environnement distinct, Node.js avec npm et un navigateur compatible WebGL 2. Depuis CortexReachy, installer les dépendances une fois. La première installation utilise les registres de paquets. Le serveur fonctionne ensuite hors ligne.

```sh
uv venv --python 3.12 .venv-web
uv pip install --python .venv-web/bin/python . ../CortexIdentity ../CortexPolicy ../CortexMemory -r examples/requirements-web.txt -c examples/constraints-web.txt
npm ci --prefix examples/public_web --ignore-scripts --no-audit --no-fund
.venv-web/bin/python examples/check_public_demo.py
.venv-web/bin/python examples/check_mux.py
./Jarvis-Demo.command
```

Ouvrir [la démo locale](http://127.0.0.1:8797/). Choisir **Belgique**, puis **Rire** pour déclencher un geste des antennes et une réplique. Choisir **Pologne** puis **Agenda privé** pour vérifier le refus. Faire glisser la scène pour tourner et utiliser la molette pour zoomer.

- Pour démarrer côté Pologne sur un autre port, lancer `./Jarvis-Demo.command --site PL --port 8897` puis ouvrir `http://127.0.0.1:8897/`. Le site initial vaut BE par défaut. Les ports de 1024 à 65535 sont acceptés.
- Chaque onglet crée une simulation isolée. **Nouvelle session** recharge la page. Fermer l’onglet termine la simulation et libère la base temporaire. Arrêter le serveur avec Ctrl+C.
- Le serveur écoute uniquement sur 127.0.0.1. Ne pas l’exposer à Internet ni l’utiliser comme service d’authentification. Il n’ouvre aucun profil personnel et n’utilise ni capteurs, ni voix. CortexMux exige une activation distincte. Les boutons simulent des réactions, sans transmission de conversations.
- Après une modification des dépôts voisins, vérifier leurs révisions et réinstaller les paquets Python dans cet environnement. Les versions du SDK et du moteur physique sont fixées dans `examples/requirements-web.txt`. Le fichier de contraintes fixe les versions testées sur macOS Apple Silicon. Sur une autre plateforme, si une version manque, retirer uniquement `-c examples/constraints-web.txt` puis relancer les tests. La compatibilité avec cette autre plateforme reste à vérifier.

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
