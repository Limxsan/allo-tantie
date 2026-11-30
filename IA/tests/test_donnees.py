"""Étape 1 : chargement et validation des fiches, des phrases, des mots-clés et des scénarios."""

import json
import re
import shutil
from pathlib import Path

import pytest
import yaml

from scripts.import_fiches import (
    MOTS_CLES_AJOUTES,
    PHRASES_SERVEUR,
    SOURCES,
    lire_phrases_script,
    lire_questions_types,
    lire_script,
)
from moteur.donnees import (
    CHAMPS_FICHE,
    CODES_PHRASES,
    RACINE,
    ErreurDonnees,
    charger_base,
    charger_fiches,
    charger_mots_cles,
    charger_phrases,
    charger_scenarios,
)

DATA = RACINE / "data"


def fiche_brute(id_fiche: str) -> dict:
    """Le contenu YAML d'une vraie fiche, pour fabriquer des fiches cassées."""
    return yaml.safe_load((DATA / "fiches" / f"{id_fiche}.yaml").read_text(encoding="utf-8"))


def ecrire_yaml(chemin: Path, contenu: object) -> Path:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return chemin


def copie_de_data(tmp_path: Path) -> Path:
    """Une copie du dossier data/ qu'un test peut abîmer sans toucher au vrai."""
    return Path(shutil.copytree(DATA, tmp_path / "data", ignore=shutil.ignore_patterns("cache")))


# ---------------------------------------------------------------- les vraies données

def test_les_6_fiches_de_demo_se_chargent(base):
    assert set(base.fiches) == {"J-01", "J-02", "J-04", "A-01", "U-01", "X-00"}


def test_lien_avec_la_numerotation_de_la_fiche_projet(base):
    assert base.fiches["J-04"].id_fiche_projet == "J-08"
    assert base.fiches["A-01"].id_fiche_projet == "J-06"
    assert base.fiches["U-01"].id_fiche_projet is None


def test_aucune_fiche_n_est_marquee_relue_pour_l_instant(base):
    assert all(f.relu_par is None and not f.relue for f in base.fiches.values())


def test_fiches_que_le_modele_peut_proposer(base):
    # Les 3 cas, plus U-01 : pour U-01 le modèle peut seulement faire poser P-CONF-U01,
    # c'est la touche 1 qui déclenche le transfert urgent.
    # J-02 : touche 1 après J-01 seulement. X-00 : fiche de secours.
    assert {f.id for f in base.fiches.values() if f.selection_par_texte} == {"J-01", "J-04", "A-01", "U-01"}
    assert base.fiches["U-01"].phrase_confirmation == "P-CONF-U01"


def test_u01_est_la_seule_fiche_de_danger(base):
    assert [f.id for f in base.fiches.values() if f.danger] == ["U-01"]
    assert base.fiches["U-01"].action == "transfert_urgent"


def test_ordre_de_gravite_pour_les_cas_mixtes(base):
    g = {i: base.fiches[i].gravite for i in ("U-01", "J-01", "A-01", "J-04")}
    assert g["U-01"] > g["J-01"] > g["A-01"] > g["J-04"]


def test_apres_j01_la_touche_1_mene_a_j02(base):
    assert base.fiches["J-01"].menu == {"1": "J-02", "0": "transfert"}


def test_textes_des_fiches_mot_pour_mot_de_la_version_2_du_script(base):
    script = lire_script()
    for f in base.fiches.values():
        assert f.texte_fr == script[f.id]["texte_fr"], f.id
        assert f.source == SOURCES[f.id], f.id


def test_exemples_et_mots_cles_du_json_plus_les_ajouts_declares(base):
    sources = json.loads((RACINE / "fiches_demo.json").read_text(encoding="utf-8"))
    questions_v2 = lire_questions_types()
    assert len(sources) == len(base.fiches)
    for s in sources:
        f = base.fiches[s["id"]]
        # Exemples : ceux du JSON, puis les questions types de la v2 qui n'y sont pas déjà.
        attendus = s["exemples"] + [q for q in questions_v2.get(s["id"], []) if q not in s["exemples"]]
        assert list(f.exemples) == attendus, s["id"]
        # Mots-clés : ceux du JSON, plus seulement les ajouts d'équipe déclarés dans import_fiches.py.
        assert set(f.mots_cles) == set(s["mots_cles"]) | set(MOTS_CLES_AJOUTES.get(s["id"], [])), s["id"]
        assert len(f.mots_cles) == len(set(f.mots_cles)), f"{s['id']} : mot-clé en double"


def test_aucun_fait_retire_par_la_version_2_ne_reste(base):
    """Faits non confirmés retirés par le script v2 : ils ne doivent plus jamais être dits."""
    retires = ["24 heures", "pas besoin d'avoir porté plainte", "pas besoin de certificat", "certificat médical",
               "1308 vous répond jour et nuit", "1308 répond jour et nuit", "c'est une femme",
               "trouver un endroit sûr", "appelle aussi le 116", "appelez aussi le 116"]
    textes = [(f.id, f.texte_fr) for f in base.fiches.values()] + [(p.code, p.texte_fr) for p in base.phrases.values()]
    trouves = [(code, fait) for code, texte in textes for fait in retires if fait.lower() in texte.lower()]
    assert trouves == []


def test_tutoiement_dans_les_textes_de_la_locutrice(base):
    """La v2 tutoie (« ma fille ») ; seules les phrases neutres « comme une pub » peuvent vouvoyer."""
    vouvoiement = re.compile(r"\b(vous|votre|vos|tapez)\b", re.IGNORECASE)
    neutres = {"P-LANG", "P-ATTENTE", "P-SORTIE"}
    textes = [(f.id, f.texte_fr) for f in base.fiches.values()]
    textes += [(p.code, p.texte_fr) for p in base.phrases.values() if p.code not in neutres]
    assert [code for code, texte in textes if vouvoiement.search(texte)] == []


def test_l_age_est_demande_avant_a01_et_seulement_a01(base):
    assert [f.id for f in base.fiches.values() if f.demande_age] == ["A-01"]
    assert base.phrases["P-AGE"].menu == {"1": "oui", "2": "non"}


def test_les_19_phrases_du_parcours_sont_la(base):
    """18 du script v2 (P-LANG en tête, P-VERIF retiré) + P-ATTENTE du serveur."""
    assert set(CODES_PHRASES) == set(base.phrases) and len(base.phrases) == 19


def test_phrases_mot_pour_mot_du_script_v2_de_la_locutrice(base):
    script = {p["code"]: p["texte_fr"] for p in [*lire_phrases_script(), *PHRASES_SERVEUR]}
    assert set(script) == set(base.phrases)
    for code, texte in script.items():
        assert base.phrases[code].texte_fr == texte, code


def test_choix_de_la_langue_en_codes_iso(base):
    """P-LANG ouvre l'appel : 0 français, 1 dioula ; P-VERIF n'existe plus."""
    assert base.phrases["P-LANG"].menu == {"0": "fr", "1": "dyu"}
    assert "P-VERIF" not in base.phrases
    assert base.phrases["P-LANG"].audio_dioula == "audio/commun/P-LANG.mp3"   # un seul audio, bilingue


def test_le_menu_de_langue_est_discret(base):
    """Si le mari entend le début du rappel : ni « Tantie » ni « violence »."""
    texte = base.phrases["P-LANG"].texte_fr.lower()
    assert texte == "pour parler en français, tape 0. pour parler en dioula, tape 1."
    assert "tantie" not in texte and "violence" not in texte


def test_le_script_v2_et_phrases_yaml_concordent():
    """Le script v2 commence par P-LANG, sans P-VERIF, et import_fiches.py redonne le même phrases.yaml."""
    from scripts import import_fiches
    script = import_fiches.SOURCE_SCRIPT.read_text(encoding="utf-8")
    assert "P-VERIF" not in script
    lues = import_fiches.lire_phrases_script()
    assert lues[0]["code"] == "P-LANG"
    fichier = yaml.safe_load(import_fiches.FICHIER_PHRASES.read_text(encoding="utf-8"))["phrases"]
    attendu = [p["code"] for p in [*lues, *import_fiches.PHRASES_SERVEUR]]
    assert [p["code"] for p in fichier] == attendu
    p_lang = next(p for p in lues if p["code"] == "P-LANG")
    assert p_lang["texte_fr"] == fichier[0]["texte_fr"] and p_lang["ton"] == fichier[0]["ton"]


def test_menu_de_secours_p_inc_2(base):
    assert base.phrases["P-INC-2"].menu == {"1": "J-01", "2": "J-04", "3": "A-01", "0": "transfert"}


def touches_annoncees(texte: str) -> set[str]:
    """Les touches qu'un texte demande de taper : « Tape 1 pour oui, 2 pour non » -> {"1", "2"}.

    On ne garde que les chiffres seuls : 116, 1308, 24 ou 18 ne sont pas des touches.
    """
    if not re.search(r"\btapez?\b", texte, re.IGNORECASE):
        return set()
    return set(re.findall(r"(?<!\d)\d(?!\d)", texte))


def test_detecteur_de_touches_annoncees():
    assert touches_annoncees("Tape 1 pour oui, 2 pour non.") == {"1", "2"}
    assert touches_annoncees("appelle aussi le 116. Tape 0 pour lui parler.") == {"0"}
    assert touches_annoncees("Le 1308 répond jour et nuit.") == set()


def test_chaque_touche_annoncee_est_geree_et_inversement(base):
    """Ce que l'audio dit de taper doit correspondre à ce que le moteur sait faire."""
    globales = {"0", "9"}  # 0 = conseillère et 9 = danger marchent partout
    textes = [(f.id, f.texte_fr, f.menu) for f in base.fiches.values()]
    textes += [(p.code, p.texte_fr, p.menu) for p in base.phrases.values()]
    for code, texte, menu in textes:
        annoncees = touches_annoncees(texte)
        assert annoncees <= set(menu) | globales, f"{code} annonce une touche non gérée"
        assert set(menu) <= annoncees, f"{code} gère une touche que le texte n'annonce pas"


def test_chemins_audio_suivent_le_rangement_du_serveur(base):
    for f in base.fiches.values():
        assert f.audio_dioula == f"audio/dyu/{f.id}.mp3"
        assert f.audio_fr == f"audio/fr/{f.id}.mp3"
    for p in base.phrases.values():
        dossier = "commun" if p.code == "P-LANG" else "dyu"   # P-LANG : un seul audio, bilingue
        assert p.audio_dioula == f"audio/{dossier}/{p.code}.mp3"


def test_seul_le_menu_de_langue_peut_donner_un_autre_sens_au_0(base):
    for p in base.phrases.values():
        if "0" in p.menu and p.code != "P-LANG":
            assert p.menu["0"] == "transfert", p.code


# ---------------------------------------------------------------- fiches cassées : le chargement doit refuser

@pytest.mark.parametrize("champ", list(CHAMPS_FICHE))
def test_un_champ_manquant_fait_echouer_le_chargement(tmp_path, champ):
    fiche = fiche_brute("J-04")
    del fiche[champ]
    ecrire_yaml(tmp_path / "fiches" / "J-04.yaml", fiche)
    with pytest.raises(ErreurDonnees, match=f"champ obligatoire manquant : {champ}"):
        charger_fiches(tmp_path / "fiches")


@pytest.mark.parametrize(
    "modification, message",
    [
        ({"relu_pr": "Me X"}, "champ inconnu : relu_pr"),
        ({"danger": "non"}, "danger a un mauvais type"),
        ({"cas_demo": True}, "cas_demo a un mauvais type"),
        ({"theme": "famille"}, "theme inconnu : famille"),
        ({"action": "lire"}, "action inconnue : lire"),
        ({"danger": True}, "danger: true va toujours avec action: transfert_urgent"),
        ({"texte_fr": "   "}, "texte_fr est vide"),
        ({"exemples": ["ok", ""]}, "exemples doit être une liste de textes non vides"),
        ({"menu": {"9": "transfert"}}, "la touche 9 est réservée"),
        ({"menu": {"#": "transfert"}}, "la touche # est réservée"),
        ({"menu": {1: "J-02"}}, "écrire la touche entre guillemets"),
        ({"menu": {"0": "J-02"}}, "la touche 0 mène toujours à « transfert »"),
        ({"audio_dioula": "../secret.mp3"}, "audio_dioula doit ressembler à audio/<langue>/CODE.mp3"),
        ({"audio_dioula": "audio/dyu/../../secret.mp3"}, "audio_dioula doit ressembler à audio/<langue>/CODE.mp3"),
        ({"demande_age": "oui"}, "demande_age a un mauvais type"),
        ({"id": "j4"}, "id invalide : j4"),
        ({"selection_par_texte": True, "exemples": []}, "doit avoir des exemples et une phrase_confirmation"),
    ],
)
def test_une_fiche_mal_remplie_est_refusee(tmp_path, modification, message):
    ecrire_yaml(tmp_path / "fiches" / "J-04.yaml", {**fiche_brute("J-04"), **modification})
    with pytest.raises(ErreurDonnees, match=re.escape(message)):
        charger_fiches(tmp_path / "fiches")


def test_le_nom_du_fichier_doit_etre_l_id(tmp_path):
    ecrire_yaml(tmp_path / "fiches" / "J-05.yaml", fiche_brute("J-04"))
    with pytest.raises(ErreurDonnees, match="doit s'appeler J-04.yaml"):
        charger_fiches(tmp_path / "fiches")


def test_toutes_les_erreurs_sont_listees_en_une_fois(tmp_path):
    a = fiche_brute("J-04")
    del a["source"]
    b = fiche_brute("A-01")
    del b["titre"]
    ecrire_yaml(tmp_path / "fiches" / "J-04.yaml", a)
    ecrire_yaml(tmp_path / "fiches" / "A-01.yaml", b)
    with pytest.raises(ErreurDonnees) as erreur:
        charger_fiches(tmp_path / "fiches")
    assert "J-04.yaml : champ obligatoire manquant : source" in str(erreur.value)
    assert "A-01.yaml : champ obligatoire manquant : titre" in str(erreur.value)


def test_dossier_sans_fiche_refuse(tmp_path):
    (tmp_path / "vide").mkdir()
    with pytest.raises(ErreurDonnees, match="aucune fiche"):
        charger_fiches(tmp_path / "vide")


def test_yaml_illisible_refuse_avec_le_nom_du_fichier(tmp_path):
    (tmp_path / "fiches").mkdir()
    (tmp_path / "fiches" / "J-04.yaml").write_text("id: [J-04\n", encoding="utf-8")
    with pytest.raises(ErreurDonnees, match="J-04.yaml : YAML illisible"):
        charger_fiches(tmp_path / "fiches")


# ---------------------------------------------------------------- cohérence entre fichiers

def test_menu_vers_une_fiche_inconnue_refuse(tmp_path):
    data = copie_de_data(tmp_path)
    ecrire_yaml(data / "fiches" / "J-01.yaml", {**fiche_brute("J-01"), "menu": {"1": "J-99", "0": "transfert"}})
    with pytest.raises(ErreurDonnees, match="mène à une fiche inconnue : J-99"):
        charger_base(data)


def test_fiche_de_garde_fou_absente_refuse(tmp_path):
    data = copie_de_data(tmp_path)
    (data / "fiches" / "U-01.yaml").unlink()
    with pytest.raises(ErreurDonnees, match="fiche obligatoire absente : U-01"):
        charger_base(data)


def test_phrase_manquante_refuse(tmp_path):
    data = copie_de_data(tmp_path)
    contenu = yaml.safe_load((data / "phrases.yaml").read_text(encoding="utf-8"))
    contenu["phrases"] = [p for p in contenu["phrases"] if p["code"] != "P-SORTIE"]
    ecrire_yaml(data / "phrases.yaml", contenu)
    with pytest.raises(ErreurDonnees, match="phrases manquantes : P-SORTIE"):
        charger_phrases(data / "phrases.yaml")


def test_liste_de_danger_francaise_vide_refuse(tmp_path):
    data = copie_de_data(tmp_path)
    (data / "danger_keywords_fr.txt").write_text("# rien\n", encoding="utf-8")
    with pytest.raises(ErreurDonnees, match="danger_keywords_fr.txt est vide"):
        charger_base(data)


# ---------------------------------------------------------------- mots-clés de danger

def test_mots_cles_de_danger_francais(base):
    assert "ce soir" in base.danger_fr  # nécessaire pour la démo « il revient ce soir »
    assert not any(m.startswith("#") for m in base.danger_fr)


def test_liste_dioula_vide_pour_l_instant_mais_chargee(base):
    assert base.danger_dioula == ()


def test_fichier_de_mots_cles_absent_refuse(tmp_path):
    with pytest.raises(ErreurDonnees, match="fichier introuvable"):
        charger_mots_cles(tmp_path / "absent.txt")


# ---------------------------------------------------------------- scénarios de test

def normaliser(texte: str) -> str:
    return re.sub(r"[\s?!.,]+", " ", texte.casefold()).strip()


@pytest.fixture(scope="module")
def scenarios(base):
    return charger_scenarios(fiches=base.fiches)


def test_scenarios_se_chargent_et_visent_des_fiches_existantes(scenarios):
    assert len(scenarios) >= 40


def test_toutes_les_phrases_de_tests_demo_sont_dans_le_jeu_mesure(scenarios):
    source = json.loads((RACINE / "tests_demo.json").read_text(encoding="utf-8"))
    attendus = {"J-01": "J-01", "J-04": "J-04", "A-01": "A-01", "U-01_garde_fou": "U-01", "hors_sujet_attendu_X-00": "X-00"}
    par_question = {s.question: s for s in scenarios}
    for cle, attendu in attendus.items():
        for question in source[cle]:
            s = par_question[question]
            assert (s.attendu, s.jeu) == (attendu, "mesure"), question


def test_aucun_scenario_aveugle_ne_recopie_un_exemple_de_fiche(base, scenarios):
    """Un exemple de fiche ne mesure rien (score de 1). S'il est dans les scénarios, il doit être déclaré."""
    exemples = {normaliser(e) for f in base.fiches.values() for e in f.exemples}
    recopies = [s.id for s in scenarios if normaliser(s.question) in exemples]
    assert [i for i in recopies if next(s for s in scenarios if s.id == i).aveugle] == []
    assert recopies == ["S-025", "S-026", "S-027", "S-028"]   # les 4 phrases de danger du script v2


def test_chaque_jeu_couvre_les_3_cas_le_danger_et_le_hors_sujet(scenarios):
    for jeu in ("reglage", "mesure"):
        couverts = {s.attendu for s in scenarios if s.jeu == jeu}
        assert {"J-01", "J-04", "A-01", "U-01", "X-00"} <= couverts, jeu


def test_les_scenarios_exterieurs_servent_seulement_a_mesurer(scenarios):
    assert all(s.jeu == "mesure" for s in scenarios if s.auteur == "externe")


def test_scenarios_non_aveugles_signales(scenarios):
    """Ce qui a été ajusté après lecture du jeu mesure est déclaré, et le rapport le dira."""
    non_aveugles = {s.id for s in scenarios if not s.aveugle}
    assert non_aveugles == {"S-001", "S-016", "S-017", "S-018", "S-019", "S-020", "S-022", "S-024",
                            "S-025", "S-026", "S-027", "S-028"}
    assert all(s.note for s in scenarios if not s.aveugle)


def test_aveugle_false_sans_note_refuse(tmp_path):
    fichier = ecrire_yaml(
        tmp_path / "scenarios.yaml",
        {"scenarios": [{"id": "S-001", "langue": "fr", "question": "Q", "attendu": "J-01", "type": "droits",
                        "auteur": "equipe", "jeu": "mesure", "aveugle": False}]},
    )
    with pytest.raises(ErreurDonnees, match="aveugle: false demande une note"):
        charger_scenarios(fichier)


def test_scenario_mal_rempli_refuse(tmp_path, base):
    fichier = ecrire_yaml(
        tmp_path / "scenarios.yaml",
        {"scenarios": [
            {"id": "S-001", "langue": "fr", "question": "Q1", "attendu": "J-99", "type": "droits", "auteur": "equipe", "jeu": "mesure"},
            {"id": "S-001", "langue": "fr", "question": "Q2", "attendu": "J-01", "type": "droits", "auteur": "equipe", "jeu": "test"},
        ]},
    )
    with pytest.raises(ErreurDonnees) as erreur:
        charger_scenarios(fichier, fiches=base.fiches)
    assert "fiche attendue inconnue : J-99" in str(erreur.value)
    assert "id en double" in str(erreur.value)
    assert "jeu inconnu : test" in str(erreur.value)
