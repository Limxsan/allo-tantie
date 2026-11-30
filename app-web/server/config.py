"""Configuration lue dans le fichier .env (jamais versionné) et les variables d'environnement."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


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


_load_dotenv(ROOT / ".env")

MODE = os.environ.get("ALLO_MODE", "demo")  # "demo" ou "production"
MODELS_DIR = (ROOT / os.environ.get("ALLO_MODELS_DIR", "../allo-tantie-setup/models")).resolve()
CONSOLE_TOKEN = os.environ.get("ALLO_CONSOLE_TOKEN", "")
NUMBER_KEY = os.environ.get("ALLO_NUMBER_KEY", "")
DATA_DIR = ROOT / "data"
AUDIO_DIR = ROOT / "audio"
WEB_DIR = ROOT / "web"
CALL_TTL_SECONDS = 30 * 60  # un appel inactif est effacé de la mémoire après 30 min
