"""La page de la console de l'écoutante : servie à /console/, sans ressource externe ; le flux reste protégé."""
import os
import re
from pathlib import Path

os.environ["ALLO_PRELOAD"] = "0"
os.environ["ALLO_TANTIE_MODE"] = "demo"

from fastapi.testclient import TestClient  # noqa: E402

from server.main import app  # noqa: E402

client = TestClient(app)
CONSOLE = Path(__file__).resolve().parents[1] / "web" / "console"


def test_la_page_de_la_console_est_servie():
    page = client.get("/console/")
    assert page.status_code == 200 and "console.js" in page.text and "console.css" in page.text
    assert client.head("/console/").status_code == 200        # le simulateur affiche alors son lien
    assert client.get("/console/console.js").status_code == 200
    assert client.get("/console/console.css").status_code == 200


def test_la_console_ne_charge_rien_de_l_exterieur():
    for nom in ("index.html", "console.js", "console.css"):
        assert not re.search(r"https?://", (CONSOLE / nom).read_text(encoding="utf-8")), nom


def test_le_flux_reste_protege_par_le_jeton_malgre_la_page():
    assert client.get("/console/stream?token=faux").status_code == 403
    assert client.get("/console/stream").status_code == 403
