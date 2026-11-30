"""Le simulateur (téléphone à touches) : il charge sans aucune ressource externe (démo sans internet)."""
import os
import re
from pathlib import Path
from urllib.parse import urljoin

os.environ["ALLO_PRELOAD"] = "0"
os.environ["ALLO_TANTIE_MODE"] = "demo"

from fastapi.testclient import TestClient  # noqa: E402

from server.main import app  # noqa: E402

client = TestClient(app)
SIMULATEUR = Path(__file__).resolve().parents[1] / "web" / "simulator"
RESSOURCE = re.compile(r"""(?:src|href)\s*=\s*["']([^"'#]+)["']|url\(\s*["']?([^"')]+)["']?\s*\)""")


def ressources(texte: str) -> list[str]:
    return [a or b for a, b in RESSOURCE.findall(texte)]


def test_la_page_du_telephone_charge_sans_ressource_externe():
    page = client.get("/simulator/")
    assert page.status_code == 200 and "telephone.js" in page.text
    a_verifier = [("/simulator/", lien) for lien in ressources(page.text)]
    vues = set()
    while a_verifier:
        depuis, lien = a_verifier.pop()
        assert not re.match(r"^(https?:)?//", lien), f"ressource externe : {lien}"
        url = urljoin(depuis, lien)
        if url in vues:
            continue
        vues.add(url)
        reponse = client.get(url)
        assert reponse.status_code == 200, f"{url} : {reponse.status_code}"
        if url.endswith(".css"):
            a_verifier += [(url, l) for l in ressources(reponse.text)]
    assert "/simulator/polices/VT323-Regular.woff2" in vues   # la police pixel est locale
    assert "/simulator/app.js" in vues and "/simulator/telephone.js" in vues


def test_aucun_appel_reseau_vers_l_exterieur_dans_les_scripts():
    for nom in ("app.js", "telephone.js"):
        texte = (SIMULATEUR / nom).read_text(encoding="utf-8")
        assert not re.search(r"https?://", texte), nom


def test_l_ancienne_interface_reste_accessible():
    r = client.get("/simulator/ancien.html")
    assert r.status_code == 200 and "app.js" in r.text and "style.css" in r.text
    assert "?ancien" in client.get("/simulator/").text   # /simulator/?ancien=1 y renvoie


def test_aucune_marque_de_telephone():
    for fichier in SIMULATEUR.glob("*.*"):
        if fichier.suffix in (".html", ".css", ".js"):
            assert "nokia" not in fichier.read_text(encoding="utf-8").lower(), fichier.name


def test_l_ecran_du_telephone_ne_montre_ni_le_nom_du_service_ni_le_sujet():
    """Si le mari regarde l'écran : un numéro neutre et « Service client », rien d'autre."""
    texte = (SIMULATEUR / "telephone.js").read_text(encoding="utf-8").lower()
    assert "tantie" not in texte and "violence" not in texte
    assert "service client" in texte
