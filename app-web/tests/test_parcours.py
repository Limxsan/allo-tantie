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


def timeout(cid):
    return client.post(f"/call/{cid}/timeout").json()


def en_ligne(langue="1"):
    """Langue choisie (1 français, 2 dioula) : Tantie attend la question."""
    cid = start()["call_id"]
    key(cid, langue)
    return cid


def visible(reply):
    """Il se passe quelque chose : au moins un son ou un sous-titre."""
    return any(p["url"] or p["text"] for p in reply["play"])


# --- Début d'appel : le menu de langue, gardé par le serveur -------------------------------

def test_health():
    r = client.get("/health").json()
    assert r["status"] == "ok" and r["mode"] == "demo"
    assert r["fiches"] == 6 and r["messages"] == 20 and r["selection"] == "mots_cles"


def test_rappel_commence_par_le_menu_de_langue_francais_puis_dioula_de_maman():
    r = start()
    assert codes(r) == ["P-LANG", "P-LANG"] and r["state"] == "LANG"   # P-VERIF absent
    francais, dioula = r["play"]
    assert francais["url"] == "/audio/fr/P-LANG.mp3"            # « Si vous voulez parler en français, tapez 1 » (voix humaine)
    assert dioula["url"] == "/audio/dyu/P-LANG.mp3"             # la vraie voix de maman, jouée après
    assert francais["text"] == "Si vous parlez français, tapez 1. Si vous voulez parler en dioula, tapez 2."
    assert dioula["text"] == "" and francais["bandeaux"] == []  # un seul sous-titre pour les deux
    assert "tantie" not in francais["text"].lower() and "violence" not in francais["text"].lower()
    assert r["attend"] == "touche" and r["delai_s"] == 8     # le simulateur lance le délai de 8 s


def test_touche_1_francais():
    r = key(start()["call_id"], "1")
    assert codes(r) == ["P-ACC-1"] and r["lang"] == "fr" and r["transfer"] is None and not r["ended"]
    assert r["play"][0]["url"] == "/audio/fr/P-ACC-1.mp3" and r["play"][0]["bandeaux"] == []


def test_touche_2_dioula_avec_l_audio_de_maman():
    r = key(start()["call_id"], "2")
    assert codes(r) == ["P-ACC-1"] and r["lang"] == "dyu"
    assert r["play"][0]["url"] == "/audio/dyu/P-ACC-1.mp3" and r["play"][0]["bandeaux"] == []


def test_dioula_audio_de_maman_quand_il_existe_sinon_version_francaise():
    cid = en_ligne("2")
    p = texte(cid, "Mon mari me frappe")["play"][0]
    assert p["code"] == "P-CONF-J01" and p["url"] == "/audio/dyu/P-CONF-J01.mp3"   # enregistré par maman
    r = key(cid, "1")
    assert codes(r) == ["P-EMO-NEUTRE", "J-01"]
    assert r["play"][0]["url"] == "/audio/fr/P-EMO-NEUTRE.mp3"   # pas encore enregistré en dioula
    j01 = r["play"][1]
    assert j01["url"] == "/audio/fr/J-01.mp3"                   # pas encore en dioula : le français est joué
    assert "audio dioula à venir" in j01["bandeaux"] and j01["text"]   # et c'est dit à l'écran


def test_touche_9_dans_le_menu_danger_tout_de_suite():
    r = key(start()["call_id"], "9")
    assert codes(r) == ["U-01", "P-TRF-URG"] and r["ended"] and r["lang"] == "fr"
    assert r["transfer"]["priorite_suggeree"] == "urgente" and r["transfer"]["langue"] == "fr"


def test_touche_diese_dans_le_menu_sortie_rapide():
    r = key(start()["call_id"], "#")
    assert codes(r) == ["P-SORTIE"] and r["ended"] and r["transfer"] is None


def test_autre_touche_rejoue_le_menu_deux_fois_puis_francais():
    cid = start()["call_id"]
    for k in "05":
        r = key(cid, k)
        assert codes(r) == ["P-LANG", "P-LANG"] and r["state"] == "LANG" and r["transfer"] is None, k
    r = key(cid, "*")
    assert codes(r) == ["P-ACC-1"] and r["lang"] == "fr"


def test_pas_de_reponse_menu_rejoue_deux_fois_puis_francais_par_defaut():
    cid = start()["call_id"]
    for _ in range(2):
        r = timeout(cid)
        assert codes(r) == ["P-LANG", "P-LANG"] and r["state"] == "LANG" and r["attend"] == "touche"
    r = timeout(cid)
    assert codes(r) == ["P-ACC-1"] and r["lang"] == "fr"
    assert "Pas de réponse : menu déjà rejoué 2 fois, français par défaut" in r["events"]


def test_option_rappel_p_verif_desactivee_par_defaut_mais_gardee(monkeypatch):
    from server import config
    assert config.RAPPEL is False and codes(start())[0] == "P-LANG"
    monkeypatch.setattr(config, "RAPPEL", True)       # ALLO_TANTIE_RAPPEL=1
    r = start()
    assert codes(r) == ["P-VERIF"] and r["state"] == "VERIF"
    assert codes(key(r["call_id"], "1")) == ["P-LANG", "P-LANG"]      # c'est bien elle : le menu
    r = start()
    r2 = key(r["call_id"], "5")
    assert codes(r2) == ["P-SORTIE"] and r2["ended"]                  # quelqu'un d'autre : fin neutre


def test_la_langue_choisie_est_dans_le_resume_de_la_console():
    for touche, langue, nom in (("1", "fr", "français"), ("2", "dioula", "dioula")):
        cid = en_ligne(touche)
        key(cid, "0")                    # conseillère
        t = key(cid, "1")["transfer"]    # accord pour le résumé
        assert t["langue"] == langue and f"Langue de l'appel : {nom}." in t["resume"]
        assert valider_transfert(t) == []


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
    assert codes(r) == ["P-INC-2"] and visible(r)
    assert r["play"][0]["url"] == "/audio/fr/P-INC-2.mp3"   # pas encore en dioula : on entend le français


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


# --- Règle : à chaque tour, il se passe TOUJOURS quelque chose (son, sous-titre ou relance) --

def test_voix_francaise_mon_mari_me_frappe_mene_a_j01(monkeypatch):
    cid = en_ligne("1")                               # touche 1 = français
    r = ask(monkeypatch, cid, "mon mari me frappe")
    assert codes(r) == ["P-CONF-J01"] and r["play"][0]["url"] == "/audio/fr/P-CONF-J01.mp3"
    r = key(cid, "1")
    assert codes(r) == ["P-EMO-NEUTRE", "J-01"] and r["play"][1]["url"] == "/audio/fr/J-01.mp3"


def test_voix_hors_sujet_donne_une_relance(monkeypatch):
    r = ask(monkeypatch, en_ligne("1"), "comment on prépare la sauce graine")
    assert codes(r) == ["P-INC-1"] and r["play"][0]["url"] == "/audio/fr/P-INC-1.mp3"


def test_audio_vide_donne_p_inc_1_sans_appeler_whisper(monkeypatch):
    def interdit(path, lang="fr"):
        raise AssertionError("un audio vide ne va pas à Whisper")
    monkeypatch.setattr(engine, "transcribe", interdit)
    cid = en_ligne("1")
    r = client.post(f"/call/{cid}/audio", files={"audio": ("q.webm", b"", "audio/webm")}).json()
    assert codes(r) == ["P-INC-1"] and visible(r) and "Message vocal vide reçu" in r["events"]


def test_audio_illisible_avec_whisper_charge_donne_p_inc_1(monkeypatch):
    def illisible(path, lang="fr"):
        raise ValueError("webm coupé")
    monkeypatch.setattr(engine, "transcribe", illisible)
    monkeypatch.setattr(engine, "disponible", lambda: True)
    r = client.post(f"/call/{en_ligne('1')}/audio", files={"audio": ("q.webm", b"x", "audio/webm")}).json()
    assert codes(r) == ["P-INC-1"]           # « redis », pas le menu de panne


def test_chaque_tour_montre_ou_fait_entendre_quelque_chose(monkeypatch):
    """Français et dioula, voix et texte, touches et silences : jamais une réponse vide."""
    for langue in ("1", "2"):
        cid = start()["call_id"]
        tours = [key(cid, "5"), timeout(cid), key(cid, langue)]
        tours += [ask(monkeypatch, cid, "") if langue == "1" else texte(cid, "bonjour"),
                  texte(cid, "comment on prépare la sauce graine"), timeout(cid),
                  texte(cid, "Mon mari me frappe"), key(cid, "1"), key(cid, "7"), key(cid, "0")]
        for i, r in enumerate(tours):
            assert visible(r), (langue, i, r["events"])
