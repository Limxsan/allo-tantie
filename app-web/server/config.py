"""Configuration lue dans le fichier .env (jamais versionné) et les variables d'environnement."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent      # app-web/
DEPOT = ROOT.parent                                 # racine du dépôt : .env, models/, IA/


def _load_dotenv(path: Path) -> None:
    """Lecteur minimal de .env : CLE=valeur, lignes # ignorées. N'écrase pas une variable déjà définie."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv(DEPOT / ".env")   # un seul .env pour tout le projet, à la racine du dépôt

# Le mode (demo ou production) est lu par le moteur : variable ALLO_TANTIE_MODE, production par défaut.
MODELS_DIR = DEPOT / "models"   # un seul dossier de modèles : e5 (moteur) et Whisper (voix)
CONSOLE_TOKEN = os.environ.get("ALLO_CONSOLE_TOKEN", "")
# Rappel neutre P-VERIF (« si c'est bien vous, tapez 1 ») avant le menu de langue : retiré de la
# démo, gardé derrière cette option. 1 = activé ; tout autre valeur ou absente = désactivé.
RAPPEL = os.environ.get("ALLO_TANTIE_RAPPEL", "0").strip() == "1"
NUMBER_KEY = os.environ.get("ALLO_NUMBER_KEY", "")
AUDIO_DIR = ROOT / "audio"
WEB_DIR = ROOT / "web"
CALL_TTL_SECONDS = 30 * 60  # un appel inactif est effacé de la mémoire après 30 min
