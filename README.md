# Allô Tantie

Assistant vocal multilingue (dioula, français) contre les violences basées sur le genre en Côte d'Ivoire. Il lit uniquement des fiches juridiques et des phrases enregistrées, et passe la main à une écoutante du 1308 (simulé). Tech4Her 2026, défi 2 VBG-Assist IA, équipe SAFAGA. **Données fictives uniquement.**

| Dossier | Contenu | Rôle |
|---|---|---|
| `app-web/` | Serveur FastAPI (rappel neutre, choix de la langue, voix Whisper, console), simulateur d'appel, audios | Rôle 1 |
| `IA/` | Moteur de réponse et garde-fous, fiches et phrases (script v2), tests, rapport de tests | Rôle 2 |
| `models/` | Modèles e5 et Whisper (pas dans git : `IA/scripts/telecharger_modele.py`) | — |

Le simulateur s'ouvre dans le navigateur de l'ordinateur : **http://localhost:8000**.

## 1. Lancer avec Docker (recommandé)

Tout est dans l'image : bibliothèques aux versions exactes, modèles e5 et Whisper. Une fois l'image construite, **aucun internet n'est nécessaire**. Le serveur tourne sans droits d'administrateur, et le port 8000 n'est ouvert que sur cet ordinateur.

```powershell
copy .env.example .env          # une fois : ALLO_TANTIE_MODE=demo, et changer ALLO_CONSOLE_TOKEN
docker compose build            # une fois, AVEC internet (bibliothèques) ; les modèles doivent être dans models/
docker compose up -d            # lance le serveur ; prêt quand « docker compose ps » affiche (healthy)
```

- Ouvrir **http://localhost:8000**, cliquer sur le bouton vert, autoriser le micro quand le navigateur le demande.
- Le mode (demo ou production) s'affiche en grand dans `docker compose logs`.
- Ajouter un audio de maman : le déposer dans `app-web/audio/dyu/` avec son code (`J-01.mp3`). Le serveur le voit tout de suite, sans reconstruire l'image (dossier monté en volume). Ou ranger d'un coup les fichiers nommés comme dans le script (`J-01_dioula.mp3`) avec `IA/scripts/ranger_audios.py`.
- Tests dans le conteneur :
  `docker compose run --rm allo-tantie sh -c "cd /app/IA && python -m pytest -q && cd /app/app-web && python -m pytest -q"`
- Répéter les 5 scènes de la démo contre le serveur lancé : `docker compose exec allo-tantie python scripts/jouer_scenes.py`
- Arrêter : `docker compose down`

### Installer sur le portable de démo, sans internet

Sur l'ordinateur où l'image est construite :

```powershell
docker save allo-tantie:demo -o allo-tantie-demo.tar
```

Copier sur une clé USB : `allo-tantie-demo.tar`, `docker-compose.yml`, le dossier `app-web/audio/`, et le fichier `.env` (à part : il contient le jeton de la console, il ne va jamais sur GitHub). Sur le portable de démo, dans un dossier qui contient ces éléments au même emplacement relatif :

```powershell
docker load -i allo-tantie-demo.tar
docker compose up -d --no-build
```

## 2. Lancer sans Docker (secours)

Python 3.12 pour toute l'équipe.

```powershell
py -3.12 -m venv app-web\.venv
app-web\.venv\Scripts\python -m pip install -r requirements-docker.txt
app-web\.venv\Scripts\python IA\scripts\telecharger_modele.py      # une fois, avec internet
copy .env.example .env
cd app-web
.venv\Scripts\python -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Limites connues sur le portable de l'équipe (Windows 11) :
- **La voix ne marche pas sans Docker** : la protection de Windows (contrôle des applications) bloque la bibliothèque audio PyAV. Le serveur le signale (`/health` : `"voix": "indisponible (ImportError)"`) et la démo continue au **champ texte** et au clavier. Dans Docker (Linux), la voix marche.
- L'antivirus (Kaspersky) retient les flux sur le port 8000 : la console reçoit les transferts avec au plus 1 seconde de retard (battement d'une seconde, voir `app-web/server/main.py`).

## Avant chaque répétition

```powershell
IA\.venv\Scripts\python IA\scripts\check_audios.py        # mode, audios présents ou à venir, modèle, seuil
app-web\.venv\Scripts\python app-web\scripts\jouer_scenes.py   # les 5 scènes contre le serveur lancé
IA\.venv\Scripts\python IA\scripts\repetition_demo.py --pause  # démo de secours en console, sans serveur
```

Le rapport de tests (jeu mesure, échecs compris) : `IA/rapports/rapport_tests.md`. Le détail du moteur : `IA/README.md`. Les ressources et licences : `IA/RESSOURCES.md` et `app-web/RESSOURCES.md`.
