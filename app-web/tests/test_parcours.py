"""Tests du parcours (clavier et voix). Lancement : python -m pytest -q"""
import os

os.environ["ALLO_PRELOAD"] = "0"  # pas de chargement des modèles pendant les tests
os.environ.setdefault("ALLO_CONSOLE_TOKEN", "jeton-de-test")

from fastapi.testclient import TestClient  # noqa: E402

from server import engine  # noqa: E402
from server.main import app  # noqa: E402

client = TestClient(app)


def start():
    r = client.post("/call/start")
    assert r.status_code == 200
    return r.json()


def key(cid, k):
    return client.post(f"/call/{cid}/key", json={"key": k}).json()


def codes(reply):
    return [p["code"] for p in reply["play"]]


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_rappel_commence_par_verification_neutre():
    r = start()
    assert codes(r) == ["P-VERIF"]
    assert "Tantie" not in r["play"][0]["text"]  # le mari qui décroche n'entend pas « Tantie »


def test_mauvaise_personne_phrase_neutre_et_fin():
    r = start()
    r2 = key(r["call_id"], "5")
    assert codes(r2) == ["P-SORTIE"] and r2["ended"]
    assert client.post(f"/call/{r['call_id']}/key", json={"key": "1"}).status_code == 404  # appel effacé


def test_francais_puis_fiche_j01_puis_j02():
    cid = start()["call_id"]
    assert codes(key(cid, "1")) == ["P-LANG"]
    assert codes(key(cid, "1")) == ["P-ACC-1"]
    assert codes(key(cid, "1")) == ["J-01"]
    assert codes(key(cid, "1")) == ["J-02"]  # suite de J-01


def test_mariage_force_demande_age_avant_fiche():
    cid = start()["call_id"]
    key(cid, "1"); key(cid, "1")
    assert codes(key(cid, "3")) == ["P-AGE"]
    r = key(cid, "1")
    assert codes(r) == ["A-01"]
    assert any("moins de 18 ans" in e for e in r["events"])


def test_touche_9_transfert_urgent_sans_resume():
    cid = start()["call_id"]
    key(cid, "1"); key(cid, "1")
    r = key(cid, "9")
    assert codes(r) == ["P-TRF-URG"] and r["ended"]
    assert r["transfer"]["priorite_suggeree"] == "urgente"
    assert r["transfer"]["resume"] is None


def test_touche_0_avec_accord_envoie_resume_sans_numero():
    cid = start()["call_id"]
    key(cid, "1"); key(cid, "1"); key(cid, "2")
    assert codes(key(cid, "0")) == ["P-CONS"]
    r = key(cid, "1")
    t = r["transfer"]
    assert t["consentement_resume"] is True and "J-04" in t["fiches_donnees"]
    assert len(t["resume"].splitlines()) <= 5
    assert "numero" not in t and "audio" not in t


def test_touche_0_sans_accord_pas_de_resume():
    cid = start()["call_id"]
    key(cid, "1"); key(cid, "1")
    key(cid, "0")
    assert key(cid, "2")["transfer"]["resume"] is None


def test_baoule_menu_a_touches():
    cid = start()["call_id"]
    key(cid, "1")
    assert codes(key(cid, "3")) == ["P-ACC-1", "P-INC-2"]


def test_touche_invalide_refusee():
    cid = start()["call_id"]
    assert client.post(f"/call/{cid}/key", json={"key": "12"}).status_code == 422


def test_console_refusee_sans_jeton():
    assert client.get("/console/stream?token=faux").status_code == 403


# --- Parcours vocal (faux moteur : on teste la logique, pas les modèles) --------------------

def choice(fiche, score, sure, danger=()):
    return {"fiche": fiche, "score": score, "second": "J-04", "second_score": 0.5,
            "sure": sure, "danger_words": list(danger)}


def ask(monkeypatch, cid, text, ch):
    monkeypatch.setattr(engine, "transcribe", lambda path, lang="fr": text)
    monkeypatch.setattr(engine, "choose", lambda t: ch)
    r = client.post(f"/call/{cid}/audio", files={"audio": ("q.webm", b"faux-audio", "audio/webm")})
    assert r.status_code == 200
    return r.json()


def in_question():
    cid = start()["call_id"]
    key(cid, "1"); key(cid, "1")
    return cid


def test_voix_fiche_sure_lue(monkeypatch):
    r = ask(monkeypatch, in_question(), "mon mari me frappe", choice("J-01", 0.93, True))
    assert codes(r) == ["J-01"]


def test_voix_pas_sure_propose_conseillere(monkeypatch):
    r = ask(monkeypatch, in_question(), "comment divorcer", choice("J-02", 0.80, False))
    assert codes(r) == ["X-00", "P-CONS"]


def test_voix_danger_pose_la_question_puis_transfert_urgent(monkeypatch):
    cid = in_question()
    r = ask(monkeypatch, cid, "il va me tuer", choice("J-01", 0.9, True, ["tuer"]))
    assert codes(r) == ["P-EMO-PEUR", "P-CONF-U01"]
    r2 = key(cid, "1")
    assert codes(r2) == ["U-01"] and r2["ended"]
    assert r2["transfer"]["priorite_suggeree"] == "urgente"


def test_voix_danger_non_confirme_continue_avec_la_fiche(monkeypatch):
    cid = in_question()
    ask(monkeypatch, cid, "il a cassé mon bras", choice("J-01", 0.92, True, ["casse"]))
    assert codes(key(cid, "2")) == ["J-01"]


def test_voix_rien_compris_deux_fois_menu(monkeypatch):
    cid = in_question()
    assert codes(ask(monkeypatch, cid, "", choice(None, 0, False))) == ["P-INC-1"]
    assert codes(ask(monkeypatch, cid, "", choice(None, 0, False))) == ["P-INC-2"]


def test_audio_supprime_apres_traitement(monkeypatch):
    seen = []

    def fake_transcribe(path, lang="fr"):
        seen.append(path)
        assert os.path.exists(path)  # le fichier existe pendant le traitement…
        return "mon mari me frappe"

    cid = in_question()
    monkeypatch.setattr(engine, "transcribe", fake_transcribe)
    monkeypatch.setattr(engine, "choose", lambda t: choice("J-01", 0.93, True))
    client.post(f"/call/{cid}/audio", files={"audio": ("q.webm", b"faux-audio", "audio/webm")})
    assert seen and not os.path.exists(seen[0])  # …et plus du tout après


def test_mots_de_danger_mot_a_mot():
    assert engine.detect_danger("Il a dit qu'il va me tuer") != []
    assert engine.detect_danger("J'ai des larmes") == []
