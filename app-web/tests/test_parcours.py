"""Tests du parcours (clavier, champ texte et voix), serveur branché sur le moteur du rôle 2.

Lancement : python -m pytest -q
Le moteur tourne ici sans le modèle e5 (ALLO_PRELOAD=0) : sélection par mots-clés, plus rapide.
Les phrases sont FICTIVES.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

os.environ["ALLO_PRELOAD"] = "0"  # pas de chargement des modèles pendant les tests
os.environ["ALLO_TANTIE_MODE"] = "demo"
os.environ.setdefault("ALLO_CONSOLE_TOKEN", "jeton-de-test")

from fastapi.testclient import TestClient  # noqa: E402

from server import console, engine  # noqa: E402
from server.main import app  # noqa: E402
from moteur.transfert import valider_transfert  # noqa: E402

client = TestClient(app)


def start():
    r = client.post("/call/start")
    assert r.status_code == 200
    return r.json()


def key(cid, k):
    return client.post(f"/call/{cid}/key", json={"key": k}).json()


def texte(cid, t):
    return client.post(f"/call/{cid}/text", json={"text": t}).json()


def codes(reply):
    return [p["code"] for p in reply["play"]]


def en_ligne(langue="1"):
    """Un appel vérifié (1), langue choisie (1 français, 2 dioula) : Tantie attend la question."""
    cid = start()["call_id"]
    key(cid, "1")
    key(cid, langue)
    return cid


# --- Début d'appel : gardé par le serveur ------------------------------------------------

def test_health():
    r = client.get("/health").json()
    assert r["status"] == "ok" and r["mode"] == "demo"
    assert r["fiches"] == 6 and r["messages"] == 20 and r["selection"] == "mots_cles"


def test_rappel_commence_par_verification_neutre():
    r = start()
    assert codes(r) == ["P-VERIF"]
    assert "Tantie" not in r["play"][0]["text"]  # le mari qui décroche n'entend pas « Tantie »


def test_mauvaise_personne_phrase_neutre_et_fin():
    r = start()
    r2 = key(r["call_id"], "5")
    assert codes(r2) == ["P-SORTIE"] and r2["ended"]
    assert client.post(f"/call/{r['call_id']}/key", json={"key": "1"}).status_code == 404  # appel effacé


def test_choix_du_dioula_puis_accueil_avec_repli_francais():
    cid = start()["call_id"]
    assert codes(key(cid, "1")) == ["P-LANG"]
    r = key(cid, "2")
    assert codes(r) == ["P-ACC-1"] and r["lang"] == "dyu"
    assert r["play"][0]["url"] == "/audio/fr/P-ACC-1.wav"          # audio dioula pas encore enregistré
    assert r["play"][0]["bandeaux"] == ["audio dioula à venir"]


def test_baoule_menu_a_touches():
    cid = start()["call_id"]
    key(cid, "1")
    assert codes(key(cid, "3")) == ["P-ACC-1", "P-INC-2"]


def test_pas_de_raccourci_1_2_3_juste_apres_l_accueil():
    """Une touche que la femme n'entend pas n'existe pas : P-ACC-1 n'annonce ni 1, ni 2, ni 3."""
    cid = en_ligne()
    assert codes(key(cid, "1")) == ["P-ECO-1"]


# --- Le moteur pilote : champ texte, confirmation, âge, conseillère ----------------------

def test_cas_1_par_le_champ_texte_confirmation_puis_j01_puis_j02():
    cid = en_ligne()
    assert codes(texte(cid, "Mon mari me frappe")) == ["P-CONF-J01"]   # toujours confirmer avant de lire
    assert codes(key(cid, "1")) == ["P-EMO-NEUTRE", "J-01"]
    assert codes(key(cid, "1")) == ["P-EMO-NEUTRE", "J-02"]           # suite de J-01


def test_mariage_force_l_age_est_demande_avant_la_fiche():
    cid = en_ligne()
    assert codes(texte(cid, "On veut me marier de force")) == ["P-CONF-A01"]
    assert codes(key(cid, "1")) == ["P-AGE"]
    assert codes(key(cid, "1")) == ["P-EMO-NEUTRE", "A-01"]
    key(cid, "0")
    assert key(cid, "2")["transfer"]["priorite_suggeree"] == "urgente"  # moins de 18 ans : 116


def test_touche_9_transfert_urgent_sans_resume():
    cid = en_ligne("2")
    r = key(cid, "9")
    assert codes(r) == ["U-01", "P-TRF-URG"] and r["ended"]
    assert r["transfer"]["priorite_suggeree"] == "urgente" and r["transfer"]["resume"] is None
    assert r["transfer"]["langue"] == "dioula"


def test_touche_0_avec_accord_envoie_resume_sans_numero():
    cid = en_ligne()
    texte(cid, "Il prend tout mon argent")
    key(cid, "1")
    assert codes(key(cid, "0")) == ["P-CONS"]
    t = key(cid, "1")["transfer"]
    assert t["consentement_resume"] is True and "J-04" in t["fiches_donnees"]
    assert len(t["resume"].splitlines()) <= 5
    assert "numero" not in t and "audio" not in json.dumps(t)
    assert valider_transfert(t) == []


def test_touche_0_sans_accord_pas_de_resume():
    cid = en_ligne()
    key(cid, "0")
    assert key(cid, "2")["transfer"]["resume"] is None


def test_le_json_de_transfert_part_vers_la_console():
    q = console.subscribe()
    try:
        cid = en_ligne()
        t = key(cid, "9")["transfer"]
        assert json.loads(q.get_nowait()) == t
    finally:
        console.unsubscribe(q)


def test_delai_on_repose_la_question_puis_conseillere():
    cid = en_ligne()
    texte(cid, "Mon mari me frappe")
    r = client.post(f"/call/{cid}/timeout").json()
    assert codes(r) == ["P-CONF-J01"] and r["attend"] == "touche" and r["delai_s"] == 8
    r = client.post(f"/call/{cid}/timeout").json()
    assert codes(r) == ["P-TRF-1"] and r["transfer"]["resume"] is None


def test_pas_de_delai_avant_le_choix_de_la_langue():
    cid = start()["call_id"]
    assert codes(client.post(f"/call/{cid}/timeout").json()) == []


def test_texte_ignore_avant_le_choix_de_la_langue():
    cid = start()["call_id"]
    assert codes(texte(cid, "Mon mari me frappe")) == []


def test_texte_trop_long_refuse():
    cid = en_ligne()
    assert client.post(f"/call/{cid}/text", json={"text": "a" * 501}).status_code == 422


def test_touche_invalide_refusee():
    cid = start()["call_id"]
    assert client.post(f"/call/{cid}/key", json={"key": "12"}).status_code == 422


def test_console_refusee_sans_jeton():
    assert client.get("/console/stream?token=faux").status_code == 403


def test_filtre_des_journaux_installe_au_demarrage_du_serveur():
    """Dans un processus à part (comme uvicorn), hors des journaux propres à pytest."""
    code = (
        "import logging, server.main\n"
        "h = logging.getLogger().handlers\n"
        "print('FILTRE', bool(h) and all(any(type(f).__name__ == 'FiltreConfidentialite' for f in x.filters) for x in h))\n"
        "logging.getLogger('allo.test').warning('question : %s', 'Mon mari me frappe, +225 00 00 00 00 00')\n"
    )
    env = dict(os.environ, ALLO_PRELOAD="0", PYTHONUTF8="1")
    r = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
                       env=env, capture_output=True, text=True, encoding="utf-8")
    assert "FILTRE True" in r.stdout, r.stdout + r.stderr
    assert "[masqué]" in r.stderr and "mari" not in r.stderr and "00 00" not in r.stderr


# --- Parcours vocal (fausse transcription : on teste la logique, pas Whisper) -------------

def ask(monkeypatch, cid, text):
    monkeypatch.setattr(engine, "transcribe", lambda path, lang="fr": text)
    r = client.post(f"/call/{cid}/audio", files={"audio": ("q.webm", b"faux-audio", "audio/webm")})
    assert r.status_code == 200
    return r.json()


def test_voix_fiche_trouvee_confirmee_avant_lecture(monkeypatch):
    cid = en_ligne()
    assert codes(ask(monkeypatch, cid, "mon mari me frappe")) == ["P-CONF-J01"]
    assert codes(key(cid, "1")) == ["P-EMO-NEUTRE", "J-01"]


def test_voix_pas_comprise_montee_en_trois_temps(monkeypatch):
    cid = en_ligne()
    assert codes(ask(monkeypatch, cid, "comment divorcer")) == ["P-INC-1"]
    assert codes(ask(monkeypatch, cid, "comment divorcer")) == ["P-INC-2"]
    assert codes(ask(monkeypatch, cid, "comment divorcer")) == ["X-00", "P-CONS"]


def test_voix_danger_pose_la_question_puis_transfert_urgent(monkeypatch):
    cid = en_ligne()
    assert codes(ask(monkeypatch, cid, "il va me tuer")) == ["P-EMO-PEUR", "P-CONF-U01"]
    r2 = key(cid, "1")
    assert codes(r2) == ["U-01", "P-TRF-URG"] and r2["ended"]
    assert r2["transfer"]["priorite_suggeree"] == "urgente"


def test_voix_danger_non_confirme_continue_avec_la_fiche(monkeypatch):
    cid = en_ligne()
    ask(monkeypatch, cid, "il m'a frappée et je saigne")
    assert codes(key(cid, "2")) == ["P-CONF-J01"]


def test_voix_rien_compris_deux_fois_menu(monkeypatch):
    cid = en_ligne()
    assert codes(ask(monkeypatch, cid, "")) == ["P-INC-1"]
    assert codes(ask(monkeypatch, cid, "")) == ["P-INC-2"]


def test_voix_en_dioula_menu_a_touches_sans_transcription(monkeypatch):
    def interdit(path, lang="fr"):
        raise AssertionError("pas de reconnaissance du dioula")
    monkeypatch.setattr(engine, "transcribe", interdit)
    cid = en_ligne("2")
    r = client.post(f"/call/{cid}/audio", files={"audio": ("q.webm", b"faux-audio", "audio/webm")}).json()
    assert codes(r) == ["P-INC-2"]


def test_whisper_indisponible_menu_a_touches_et_audio_supprime(monkeypatch):
    seen = []

    def en_panne(path, lang="fr"):
        seen.append(path)
        raise ImportError("bibliothèque bloquée")
    monkeypatch.setattr(engine, "transcribe", en_panne)
    cid = en_ligne()
    r = client.post(f"/call/{cid}/audio", files={"audio": ("q.webm", b"faux-audio", "audio/webm")}).json()
    assert codes(r) == ["P-INC-2"] and seen and not os.path.exists(seen[0])


def test_audio_supprime_apres_traitement(monkeypatch):
    seen = []

    def fake_transcribe(path, lang="fr"):
        seen.append(path)
        assert os.path.exists(path)  # le fichier existe pendant le traitement…
        return "mon mari me frappe"

    cid = en_ligne()
    monkeypatch.setattr(engine, "transcribe", fake_transcribe)
    client.post(f"/call/{cid}/audio", files={"audio": ("q.webm", b"faux-audio", "audio/webm")})
    assert seen and not os.path.exists(seen[0])  # …et plus du tout après
