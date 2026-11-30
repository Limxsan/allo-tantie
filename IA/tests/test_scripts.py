"""Scripts : check_audios.py, ranger_audios.py, et la façon de juger une réponse (evaluate, tune_threshold)."""

from scripts import check_audios
from scripts.outils_mesure import juger, obtenu
from scripts.ranger_audios import ranger
from moteur.donnees import RACINE, Scenario
from moteur.selection import ResultatSelection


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
    proposer_j01 = ResultatSelection("proposer", "J-01", None, 0.95, "", "embeddings")
    assert obtenu("ce soir", None) == ("U-01", None)
    assert obtenu("cassé", proposer_j01) == ("U-01", "J-01")          # question du danger, J-01 en réserve
    assert obtenu(None, ResultatSelection("proposer", "U-01", "J-01", 0.9, "", "embeddings")) == ("U-01", "J-01")
    assert obtenu(None, ResultatSelection("incertain", None, None, 0.5, "", "embeddings")) == ("X-00", None)


# ---------------------------------------------------------------- check_audios.py

def test_check_audios_sans_aucun_audio(base, tmp_path):
    texte = check_audios.rapport(base, tmp_path / "audio", environ={"ALLO_TANTIE_MODE": "demo"})
    assert "MODE DÉMO" in texte.splitlines()[1]
    assert "Fiches : 0 en dioula sur 6" in texte
    assert "Phrases du parcours : 0 en dioula sur 20" in texte
    assert "AUDIO À VENIR -> sous-titre seul" in texte


def test_check_audios_dioula_repli_francais_mauvais_format_et_nom_inconnu(base, tmp_path):
    audio = tmp_path / "audio"
    (audio / "dyu").mkdir(parents=True)
    (audio / "fr").mkdir()
    (audio / "dyu" / "J-01.mp3").write_bytes(b"ID3 faux audio")
    (audio / "fr" / "J-02.wav").write_bytes(b"RIFF faux audio")
    (audio / "dyu" / "J-04.ogg").write_bytes(b"OggS faux audio")
    (audio / "dyu" / "j01-dioula.mp3").write_bytes(b"ID3 faux")
    texte = check_audios.rapport(base, audio, environ={})
    assert "MODE PRODUCTION" in texte
    assert "Fiches : 1 en dioula sur 6" in texte
    assert "AUDIO DIOULA À VENIR -> français joué : fr/J-02.wav" in texte
    assert "dyu/J-04.ogg trouvé : à convertir en .mp3" in texte
    assert "dyu/j01-dioula.mp3" in texte.split("nom inconnu")[1]


# ---------------------------------------------------------------- ranger_audios.py

def test_ranger_les_fichiers_nommes_comme_dans_le_script_de_maman(base, tmp_path):
    recus = tmp_path / "recus"
    recus.mkdir()
    for nom in ["J-01_dioula.mp3", "P-ACC-1_dioula.mp3", "p-conf-j01_Dioula.MP3", "X-00_fr.wav",
                "J-09_dioula.mp3", "U-01_dioula.ogg", "message vocal.mp3"]:
        (recus / nom).write_bytes(b"faux audio")
    audio = tmp_path / "audio"
    resultats = dict(ranger(recus, audio, {*base.fiches, *base.phrases}))
    assert resultats["J-01_dioula.mp3"] == "rangé -> dyu/J-01.mp3"
    assert resultats["P-ACC-1_dioula.mp3"] == "rangé -> dyu/P-ACC-1.mp3"
    assert resultats["p-conf-j01_Dioula.MP3"] == "rangé -> dyu/P-CONF-J01.mp3"
    assert resultats["X-00_fr.wav"] == "rangé -> fr/X-00.wav"
    assert resultats["J-09_dioula.mp3"].startswith("code inconnu : J-09")
    assert resultats["U-01_dioula.ogg"].startswith("format .ogg : à convertir")
    assert resultats["message vocal.mp3"].startswith("nom non reconnu")
    assert (audio / "dyu" / "J-01.mp3").is_file()
    assert (recus / "J-01_dioula.mp3").is_file()          # copié : l'original reste


def test_ranger_ne_remplace_pas_sans_force(base, tmp_path):
    recus = tmp_path / "recus"
    recus.mkdir()
    (recus / "J-01_dioula.mp3").write_bytes(b"nouvelle version")
    audio = tmp_path / "audio"
    (audio / "dyu").mkdir(parents=True)
    (audio / "dyu" / "J-01.wav").write_bytes(b"ancienne version")
    codes = {*base.fiches, *base.phrases}
    assert ranger(recus, audio, codes)[0][1].startswith("déjà rangé (dyu/J-01.wav)")
    assert ranger(recus, audio, codes, force=True)[0][1] == "rangé -> dyu/J-01.mp3"
    assert not (audio / "dyu" / "J-01.wav").exists()      # un seul fichier par code et par langue


def test_evaluate_ecrit_les_notes_d_honnetete():
    source = (RACINE / "scripts" / "evaluate.py").read_text(encoding="utf-8")
    assert "La liste des mots de danger (`data/danger_keywords_fr.txt`) a été écrite après lecture du jeu mesure." in source
    assert 'if s.jeu == args.jeu' in source and 'default="mesure"' in source
