"""Étape 7 : check_audios.py et evaluate.py (sans relancer tout le modèle)."""

import shutil

from scripts import check_audios
from scripts.outils_mesure import juger, obtenu
from server.engine.donnees import RACINE, Scenario
from server.engine.selection import ResultatSelection


def scenario(attendu, aussi=()):
    return Scenario("S-900", "fr", "question fictive", attendu, "droits", "equipe", "mesure", aussi_accepte=aussi)


def test_juger():
    assert juger(scenario("J-01"), "J-01", None) == "bon"
    assert juger(scenario("J-01"), "U-01", "J-01") == "bon"          # question du danger, puis la bonne fiche
    assert juger(scenario("J-01"), "X-00", None) == "prudent"
    assert juger(scenario("J-01"), "J-04", None) == "mauvaise_fiche"
    assert juger(scenario("U-01"), "X-00", None) == "danger_manque"
    assert juger(scenario("J-01", ("X-00",)), "X-00", None) == "bon"  # cas mixte : conseillère acceptée


def test_obtenu():
    assert obtenu("ce soir", None) == ("U-01", None)
    assert obtenu(None, ResultatSelection("proposer", "U-01", "J-01", 0.9, "", "embeddings")) == ("U-01", "J-01")
    assert obtenu(None, ResultatSelection("incertain", None, None, 0.5, "", "embeddings")) == ("X-00", None)


def test_check_audios_sans_aucun_audio(base, tmp_path):
    texte = check_audios.rapport(base, tmp_path, environ={"ALLO_TANTIE_MODE": "demo"})
    assert "MODE DÉMO" in texte.splitlines()[1]
    assert "Fiches en dioula : 0 présents sur 6" in texte
    assert "Phrases du parcours en dioula : 0 présents sur 16" in texte
    assert "audio à venir" in texte


def test_check_audios_present_mauvais_format_et_nom_inconnu(base, tmp_path):
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "J-01_dioula.mp3").write_bytes(b"ID3 faux audio")
    (tmp_path / "audio" / "J-04_dioula.ogg").write_bytes(b"OggS faux audio")
    (tmp_path / "audio" / "j01-dioula.mp3").write_bytes(b"ID3 faux")
    texte = check_audios.rapport(base, tmp_path, environ={})
    assert "MODE PRODUCTION" in texte
    assert "Fiches en dioula : 1 présents sur 6" in texte
    assert "J-04_dioula.ogg trouvé : à convertir en .mp3" in texte
    assert "j01-dioula.mp3" in texte.split("nom inconnu")[1]


def test_evaluate_ecrit_les_notes_d_honnetete():
    source = (RACINE / "scripts" / "evaluate.py").read_text(encoding="utf-8")
    assert "La liste des mots de danger (`data/danger_keywords_fr.txt`) a été écrite après lecture du jeu mesure." in source
    assert 'if s.jeu == args.jeu' in source and 'default="mesure"' in source
