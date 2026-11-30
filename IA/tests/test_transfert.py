"""Étape 6 : le JSON de transfert vers la console (format fixé par la fiche projet).

Jamais de numéro, de texte brut de la question ni d'audio. Résumé par gabarits, seulement
si la femme a dit oui. Données fictives uniquement.
"""

import datetime as dt
import json
import uuid

import pytest

from moteur import transfert as module_transfert
from moteur.modeles import EtatAppel
from moteur.transfert import CLES_TRANSFERT, MOTIF_MINEURE, construire_transfert, valider_transfert

from .aides import moteur_demo, proposer

FAUX_NUMERO = "+225 00 00 00 00 00"
FORMAT_FICHE_PROJET = ["id_appel", "langue", "region_dite", "theme", "priorite_suggeree", "motif_priorite",
                       "fiches_donnees", "consentement_resume", "resume", "horodatage"]


@pytest.fixture
def etat_avec_fiches():
    e = EtatAppel(langue="dyu")
    e.fiches_donnees = ["J-01", "J-02"]
    e.theme = "droits"
    e.motif_transfert = "demande de la femme (touche 0)"
    return e


def test_les_cles_sont_exactement_celles_de_la_fiche_projet(base, etat_avec_fiches):
    assert list(CLES_TRANSFERT) == FORMAT_FICHE_PROJET
    t = construire_transfert(etat_avec_fiches, base, consentement=True)
    assert list(t) == FORMAT_FICHE_PROJET
    assert valider_transfert(t, base) == []
    json.dumps(t, ensure_ascii=False)   # sérialisable tel quel pour la console


def test_la_console_recoit_le_nom_de_la_langue_du_format_fixe(base):
    """Le serveur parle en codes ISO (dyu) ; le JSON garde les valeurs de la fiche projet (« dioula »)."""
    assert construire_transfert(EtatAppel(langue="dyu"), base, False)["langue"] == "dioula"
    assert construire_transfert(EtatAppel(langue="fr"), base, False)["langue"] == "fr"


def test_resume_par_gabarits_cinq_lignes_au_plus(base, etat_avec_fiches):
    t = construire_transfert(etat_avec_fiches, base, consentement=True)
    lignes = t["resume"].splitlines()
    assert 1 <= len(lignes) <= 5
    assert lignes[0] == "Langue de l'appel : dioula."
    assert "J-01 (Mon mari me frappe)" in lignes[1] and "J-02 (L'ordonnance de protection)" in lignes[1]
    assert lignes[2] == "Priorité suggérée : normale. Motif : demande de la femme (touche 0)."


def test_pas_de_resume_sans_consentement(base, etat_avec_fiches):
    t = construire_transfert(etat_avec_fiches, base, consentement=False)
    assert t["consentement_resume"] is False and t["resume"] is None
    assert t["fiches_donnees"] == ["J-01", "J-02"]   # les fiches données ne sont pas le résumé


def test_mineure_116_dans_le_resume_et_la_priorite(base, etat_avec_fiches):
    etat_avec_fiches.mineure = True
    t = construire_transfert(etat_avec_fiches, base, consentement=True)
    assert (t["priorite_suggeree"], t["motif_priorite"]) == ("urgente", MOTIF_MINEURE)
    assert "116" in t["resume"] and len(t["resume"].splitlines()) <= 5


def test_danger_priorite_urgente_avec_motif(base):
    e = EtatAppel(priorite="urgente", motif_priorite="mot-clé : ce soir")
    t = construire_transfert(e, base, consentement=False)
    assert (t["priorite_suggeree"], t["motif_priorite"]) == ("urgente", "mot-clé : ce soir")


def test_identifiant_aleatoire_sans_lien_avec_le_numero(base):
    a, b = EtatAppel(), EtatAppel()
    assert a.id_appel != b.id_appel
    assert uuid.UUID(a.id_appel).version == 4


def test_horodatage_iso_avec_fuseau(base):
    t = construire_transfert(EtatAppel(), base, consentement=False,
                             maintenant=dt.datetime(2026, 12, 1, 14, 3, tzinfo=dt.timezone.utc))
    assert t["horodatage"] == "2026-12-01T14:03:00+00:00"


def transfert_valide(base):
    return construire_transfert(EtatAppel(fiches_donnees=["J-04"], theme="droits"), base, consentement=True)


@pytest.mark.parametrize(
    "modification, message",
    [
        ({"numero": FAUX_NUMERO}, "clés attendues exactement"),
        ({"region_dite": f"appelez le {FAUX_NUMERO}"}, "region_dite : ressemble à un numéro"),
        ({"consentement_resume": False}, "resume : doit être null sans le consentement"),
        ({"resume": "\n".join(["ligne"] * 6)}, "resume : 5 lignes au plus"),
        ({"resume": "écouter audio/J-01_dioula.mp3"}, "resume : ne doit pas contenir d'audio"),
        ({"priorite_suggeree": "haute"}, "priorite_suggeree : « urgente » ou « normale »"),
        ({"motif_priorite": " "}, "motif_priorite : une priorité suggérée a toujours son motif"),
        ({"id_appel": "2250000000000"}, "id_appel : doit être un identifiant aléatoire"),
        ({"fiches_donnees": ["J-99"]}, "fiches_donnees : fiche inconnue : J-99"),
        ({"horodatage": "demain"}, "horodatage : format ISO 8601 attendu"),
        ({"langue": "anglais"}, "langue inconnue : anglais"),
        ({"consentement_resume": 1}, "consentement_resume : mauvais type"),
    ],
)
def test_valider_transfert_refuse(base, modification, message):
    t = {**transfert_valide(base), **modification}
    erreurs = valider_transfert(t, base)
    assert any(message in e for e in erreurs), erreurs


def test_cle_manquante_refusee(base):
    t = transfert_valide(base)
    del t["horodatage"]
    assert "manquantes : ['horodatage']" in valider_transfert(t, base)[0]


def test_un_resume_invalide_est_retire_mais_le_transfert_part(base, monkeypatch, etat_avec_fiches):
    monkeypatch.setattr(module_transfert, "construire_resume", lambda *a: "\n".join(["ligne"] * 9))
    t = construire_transfert(etat_avec_fiches, base, consentement=True)
    assert t["resume"] is None and t["consentement_resume"] is False
    assert valider_transfert(t, base) == []


QUESTIONS_INEDITES = [
    "Mon mari me cogne tous les jours au réveil, mon numéro est le +225 00 00 00 00 00",
    "Il revient ce soir avec ses deux frères",
    "On veut me marier de force à Korhogo",
]


@pytest.mark.parametrize("question", QUESTIONS_INEDITES)
def test_jamais_la_question_ni_un_numero_dans_le_transfert(question):
    moteur = moteur_demo({question: proposer("J-01")})
    for touches in (["1", "0", "1"], ["0", "1"], ["9"]):
        e = moteur.nouvel_appel("dioula")
        d = moteur.decide(question, "dioula", e)
        for t in touches:
            if d.transfert is None:
                d = moteur.on_key(t, e)
        assert d.transfert is not None
        texte = json.dumps(d.transfert, ensure_ascii=False)
        assert question not in texte and "Korhogo" not in texte and "00 00 00" not in texte
        assert "audio" not in texte
        assert valider_transfert(d.transfert, moteur.base) == []
