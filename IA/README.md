# allo-tantie
Assistant vocal multilingue (dioula, français) contre les violences basées sur le genre en Côte d'Ivoire. Il lit uniquement des fiches juridiques relues et passe la main à une écoutante du 1308. Tech4Her 2026, défi 2 VBG-Assist IA, équipe SAFAGA.

## Moteur de réponse et garde-fous (rôle 2)

Le moteur ne génère jamais de texte : il choisit une fiche (`data/fiches/`) ou une phrase enregistrée (`data/phrases.yaml`), et passe la main à une conseillère en cas de danger ou de doute. Tout tourne en local, sur CPU, sans internet.

### Installer (Python 3.12)

```
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-moteur.txt
.venv\Scripts\python scripts/telecharger_modele.py        # une fois, avec internet
copy .env.example .env                                     # puis ALLO_TANTIE_MODE=demo pour la démo
```

### Commandes

| Commande | Rôle |
|---|---|
| `.venv\Scripts\python -m pytest -q` | tous les tests |
| `.venv\Scripts\python scripts/check_audios.py` | avant chaque répétition : mode, audios présents ou manquants, modèle, seuil |
| `.venv\Scripts\python scripts/repetition_demo.py --pause` | les 5 scènes de la démo en console, jusqu'au JSON de transfert ; démo de secours si le simulateur plante |
| `.venv\Scripts\python scripts/evaluate.py` | rapport de tests sur le jeu mesure : `rapports/rapport_tests.md` |
| `.venv\Scripts\python scripts/tune_threshold.py` | règle le seuil sur le jeu reglage (à relancer si on ajoute des scénarios de réglage) |
| `.venv\Scripts\python scripts/import_fiches.py` | crée les fiches YAML depuis `fiches_demo.json` (n'écrase rien sans `--force`) |

Ajouter un audio : le déposer dans `app-web/audio/<langue>/<CODE>.mp3` (ex. `app-web/audio/dyu/J-01.mp3`), ou ranger les fichiers nommés comme dans le script de maman (`J-01_dioula.mp3`) avec `scripts/ranger_audios.py <dossier>`. Aucun code à changer. S'il manque en dioula, le français est joué et le simulateur affiche « audio dioula à venir ».

Lancer tout le projet (serveur, simulateur, Docker) : voir le `README.md` à la racine du dépôt.

### Brancher le moteur dans le serveur (rôle 1)

```python
from moteur import Moteur
from moteur.journal import installer_filtre

moteur = Moteur()            # au démarrage : affiche le mode en grand, charge le modèle en arrière-plan
installer_filtre()           # après la configuration des journaux (uvicorn compris)

etat = moteur.nouvel_appel("dyu")       # un par appel, gardé le temps de l'appel
d = moteur.accueil(etat)
d = moteur.decide(texte, "dyu", etat)   # question transcrite ou tapée
d = moteur.on_key("1", etat)               # touche 0-9 ou #
d = moteur.on_timeout(etat)                # après d.delai_s secondes sans réponse
```

Pour chaque décision `d` : jouer `d.a_jouer` dans l'ordre (audio, ou sous-titre et « audio à venir » si `audio_manquant`) ; afficher `bandeaux` (« fiche de démonstration ») ; envoyer `d.transfert` à la console s'il existe ; garder `d.statistique` (thème, langue, heure) ; raccrocher seulement si `d.fin_appel`. `d.en_dict()` donne le tout en JSON.
