"""Le moteur d'Allô Tantie : à chaque tour, il choisit ce que Tantie fait. Il ne génère jamais de texte.

Le serveur (rôle 1) garde le choix de la langue au rappel (P-LANG), la voix (Whisper),
la console et le nettoyage des appels. Après le choix de la langue, le moteur pilote :

    moteur = Moteur()                       # au démarrage : affiche le mode en grand
    etat = moteur.nouvel_appel("dyu")       # codes ISO : fr, dyu (dioula), bci (baoulé)
    d = moteur.accueil(etat)                # P-ACC-1 (+ menu à touches si menu_a_touches=True)
    d = moteur.decide(texte, "dyu", etat)   # la question (transcrite ou tapée)
    d = moteur.on_key("1", etat)            # une touche du clavier
    d = moteur.on_timeout(etat)             # d.delai_s secondes sans réponse
    # jouer d.a_jouer dans l'ordre ; si d.transfert : l'envoyer à la console ;
    # si d.statistique : la garder (thème, langue, heure) ; si d.fin_appel : raccrocher.

Ordre de décision à chaque tour (script v2 et décisions du 30/11) :
1. Touche 9 : transfert urgent immédiat, à tout moment.
2. Mot de danger dans la question : « Tu es en danger là, maintenant ? » d'abord (P-CONF-U01).
   1 = transfert urgent ; 2 = on continue avec la fiche trouvée ; silence = transfert urgent.
3. Touches : 0 = conseillère, # = sortie rapide, puis le menu en cours.
4. Fiche trouvée par la voix ou le texte : toujours confirmée (« Tape 1 pour oui ») avant d'être lue.
   Fiche choisie par une touche annoncée : lue sans confirmation.
5. Fiche qui le demande (A-01) : l'âge est DEMANDÉ (P-AGE) avant la lecture, jamais deviné.
6. Pas compris : P-INC-1, puis le menu P-INC-2, puis X-00 et la conseillère.
Le texte de la question n'est gardé nulle part après la décision.

Phrases que le moteur ne joue pas lui-même : P-LANG au rappel, et P-VERIF avec ALLO_TANTIE_RAPPEL=1 (serveur),
P-ECO-2 et P-ATTENTE (attente pendant la recherche).
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Mapping
from pathlib import Path

from . import config
from .audio import DOSSIER_AUDIO_PAR_DEFAUT, bandeau_audio_manquant, trouver_audio
from .donnees import RACINE, Base, charger_base, code_langue
from .garde_fous import TOUCHE_CONSEILLERE, TOUCHE_DANGER, TOUCHE_SORTIE, detecter_danger
from .modeles import TEXTE_FICHE_DEMO, Decision, Element, EtatAppel
from .selection import ID_DANGER, ResultatSelection, Selecteur
from .transfert import LANGUE_JSON, construire_transfert

log = logging.getLogger("allo_tantie.moteur")

ID_SECOURS = "X-00"
OUI, NON = "1", "2"
INCERTAIN = ResultatSelection("incertain", None, None, None, "pas de texte", "aucun")


class Moteur:
    def __init__(
        self,
        racine: Path = RACINE,
        environ: Mapping[str, str] | None = None,
        selecteur: Selecteur | None = None,
        afficher: bool = True,
        charger_modele: bool = True,
        dossier_audio: Path | None = None,
    ):
        """
        environ        : pour les tests (sinon les variables d'environnement et le fichier .env).
        charger_modele : False = sélection par mots-clés seulement (tests du serveur, sans modèle).
        dossier_audio  : le dossier audio/ du serveur (audio/<langue>/<CODE>.mp3).
        """
        if environ is None:
            config.charger_env()
        self.racine = racine
        self.dossier_audio = dossier_audio or DOSSIER_AUDIO_PAR_DEFAUT
        self.mode = config.lire_mode(environ)
        self.delai_s = config.lire_delai(environ)
        self.base: Base = charger_base(racine / "data")
        # Le modèle se charge en arrière-plan : en attendant, mots-clés et touches.
        self.selecteur = selecteur or Selecteur(
            self.base, config.lire_parametres_selection(), dossier_modele=config.lire_dossier_modele(environ),
            charger_modele=charger_modele, annoncer=afficher,
        )
        if afficher:
            config.afficher_banniere(environ)
            print(self.etat_au_demarrage(), flush=True)

    def etat_au_demarrage(self) -> str:
        """Quelques lignes pour l'écran du serveur : ce qui est chargé, et ce qui manque."""
        fiches = self.base.fiches.values()
        non_relues = sum(1 for f in fiches if not f.relue)
        lignes = [
            f"Fiches : {len(self.base.fiches)}, dont {non_relues} non relues · phrases : {len(self.base.phrases)}"
            f" · mots de danger : {len(self.base.danger_fr)} en français, {len(self.base.danger_dioula)} en dioula",
        ]
        if getattr(self.selecteur, "pret", False):
            lignes.append("Sélection : modèle d'embeddings prêt.")
        else:
            lignes.append("Sélection : modèle en cours de chargement ; en attendant, mots-clés et touches.")
        parametres = getattr(self.selecteur, "parametres", None)
        if parametres is not None and parametres.regle:
            lignes.append(f"Seuil : réglé le {parametres.regle_le or '?'} sur le jeu reglage (version {parametres.version}).")
        else:
            lignes.append("SEUIL NON RÉGLÉ : aucune fiche proposée par le texte (lancer scripts/tune_threshold.py).")
        return "\n".join(lignes)

    # ------------------------------------------------------------ ce que le serveur appelle

    def nouvel_appel(self, langue: str = "dyu") -> EtatAppel:
        return EtatAppel(langue=code_langue(langue))

    def accueil(self, etat: EtatAppel, menu_a_touches: bool = False) -> Decision:
        """P-ACC-1. Avec menu_a_touches (baoulé, sans reconnaissance vocale) : P-ACC-1 puis le menu P-INC-2."""
        etat.etape = "accueil"
        etat.derniere_invite = None
        elements = [self._phrase("P-ACC-1", etat)]
        if menu_a_touches:
            self._entrer_dans_le_menu(etat)
            elements.append(self._phrase("P-INC-2", etat))
            return self._decision("accueil", etat, elements, phrase_code="P-ACC-1", attend="touche",
                                  touches=self._touches_de("P-INC-2"), motif="menu à touches")
        return self._decision("accueil", etat, elements, phrase_code="P-ACC-1", attend="parole")

    def menu_a_touches(self, etat: EtatAppel, motif: str) -> Decision:
        """Le menu P-INC-2 tout de suite (ex. voix en dioula : reconnaissance pas encore branchée)."""
        etat.relances = 0
        if etat.etape in ("transfere", "termine"):
            return self._attente(etat)
        self._entrer_dans_le_menu(etat)
        return self._decision("incertain", etat, [self._phrase("P-INC-2", etat)], phrase_code="P-INC-2",
                              motif=motif, attend="touche", touches=self._touches_de("P-INC-2"))

    def decide(self, texte: str | None, langue: str, etat: EtatAppel) -> Decision:
        """Un tour à partir de la question (transcrite ou tapée). Le texte est oublié après."""
        etat.langue = code_langue(langue)
        etat.relances = 0
        if etat.etape in ("transfere", "termine"):
            return self._attente(etat)
        texte = texte or ""
        mot = detecter_danger(texte, (*self.base.danger_fr, *self.base.danger_dioula))
        resultat = self.selecteur.selectionner(texte) if texte.strip() else INCERTAIN
        del texte   # la question n'est gardée nulle part

        # 1. Mot de danger : la question du danger d'abord, avec la fiche trouvée en réserve.
        if mot:
            etat.signal_danger = f"mot-clé : {mot}"
            suivante = resultat.fiche_id if resultat.issue == "proposer" else None
            if suivante == ID_DANGER:
                suivante = resultat.fiche_suivante
            return self._confirmer(etat, ID_DANGER, suivante, resultat, motif=etat.signal_danger, rassurer=True)
        # 2. Une fiche proposée, toujours avec confirmation.
        if resultat.issue == "proposer":
            return self._confirmer(etat, resultat.fiche_id, resultat.fiche_suivante, resultat)
        return self._incertain(etat, resultat)

    def on_key(self, touche: str, etat: EtatAppel) -> Decision:
        """Un tour à partir d'une touche du clavier (0-9, #)."""
        etat.relances = 0
        touche = (touche or "").strip()

        if touche == TOUCHE_DANGER:                       # à tout moment : transfert urgent immédiat
            return self._transfert_urgent(etat, "touche 9")
        if touche == TOUCHE_SORTIE:                       # à tout moment, sans trace
            return self._sortie(etat)
        if etat.etape in ("transfere", "termine"):
            return self._attente(etat)

        if etat.etape == "consentement":
            if touche == OUI:
                return self._transferer(etat, consentement=True)
            if touche in (NON, TOUCHE_CONSEILLERE):
                return self._transferer(etat, consentement=False)
            return self._relance(etat, "touche non prévue")

        if touche == TOUCHE_CONSEILLERE:                  # à tout moment
            etat.motif_transfert = "demande de la femme (touche 0)"
            return self._demander_consentement(etat)

        if etat.etape == "confirmation":
            if touche == OUI:
                if etat.fiche_proposee == ID_DANGER:
                    motif = "danger confirmé (touche 1)"
                    return self._transfert_urgent(etat, f"{motif}, {etat.signal_danger}" if etat.signal_danger else motif)
                return self._lire_fiche(etat, etat.fiche_proposee, "confirmée (touche 1)")
            if touche == NON:
                if etat.fiche_proposee == ID_DANGER:
                    etat.signal_danger = None   # elle a dit qu'elle n'est pas en danger maintenant
                if etat.fiche_suivante:
                    return self._confirmer(etat, etat.fiche_suivante, None, None, "non au danger : autre fiche")
                return self._incertain(etat, None, "non (touche 2)")
            return self._relance(etat, "touche non prévue")

        if etat.etape == "age":
            if touche in (OUI, NON):
                etat.mineure = touche == OUI
                return self._lire_fiche(etat, etat.fiche_apres_age, "âge répondu (touche " + touche + ")")
            return self._relance(etat, "touche non prévue")

        if etat.etape == "menu_secours":
            cible = self.base.phrases["P-INC-2"].menu.get(touche)
            if cible in self.base.fiches:
                return self._lire_fiche(etat, cible, f"menu à touches (touche {touche})")

        if etat.etape == "apres_fiche" and etat.fiche_courante:
            cible = self.base.fiches[etat.fiche_courante].menu.get(touche)
            if cible in self.base.fiches:
                return self._lire_fiche(etat, cible, f"suite de {etat.fiche_courante} (touche {touche})")

        return self._relance(etat, "touche non prévue")

    def on_timeout(self, etat: EtatAppel) -> Decision:
        """Pas de réponse pendant delai_s secondes. On repose la question une fois, puis conseillère.

        Jamais de raccrochage automatique.
        """
        if etat.etape in ("transfere", "termine"):
            return self._attente(etat)
        if etat.relances == 0:
            etat.relances = 1
            code = etat.derniere_invite or "P-ECO-1"
            attend = "parole" if code in ("P-ECO-1", "P-INC-1") else "touche"
            return self._decision(
                "relance", etat, [self._phrase(code, etat)], phrase_code=code,
                motif="pas de réponse : on repose la question", attend=attend,
                touches=self._touches_de(code),
            )
        etat.relances = 0
        if etat.etape == "consentement":
            return self._transferer(etat, consentement=False)   # pas de réponse = pas de résumé
        if etat.etape == "confirmation" and etat.fiche_proposee == ID_DANGER:
            # Question du danger restée sans réponse : elle ne peut peut-être pas parler.
            motif = "question du danger sans réponse"
            return self._transfert_urgent(etat, f"{motif}, {etat.signal_danger}" if etat.signal_danger else motif,
                                          lire_u01=False)
        etat.motif_transfert = "pas de réponse après deux silences"
        return self._transferer(etat, consentement=False)

    def terminer(self, etat: EtatAppel) -> Decision:
        """Fin normale d'appel (P-FIN-1). Seule la statistique anonyme reste."""
        etat.etape = "termine"
        return self._decision("fin", etat, [self._phrase("P-FIN-1", etat)], phrase_code="P-FIN-1",
                              statistique=self._statistique(etat), fin_appel=True)

    def build_transfer(self, etat: EtatAppel, consentement: bool) -> dict:
        """Le JSON de transfert pour la console (format fixé de la fiche projet)."""
        return construire_transfert(etat, self.base, consentement)

    # ------------------------------------------------------------ les étapes du parcours

    def _confirmer(
        self, etat: EtatAppel, fiche_id: str, suivante: str | None,
        resultat: ResultatSelection | None, motif: str | None = None, rassurer: bool = False,
    ) -> Decision:
        fiche = self.base.fiches[fiche_id]
        if fiche_id != ID_DANGER and not self._lisible(fiche_id):
            return self._refus_non_relue(etat, fiche_id)
        if suivante and not self._lisible(suivante):
            suivante = None
        etat.etape = "confirmation"
        etat.fiche_proposee = fiche_id
        etat.fiche_suivante = suivante
        etat.derniere_invite = fiche.phrase_confirmation
        elements = [self._phrase("P-EMO-PEUR", etat)] if rassurer else []
        elements.append(self._phrase(fiche.phrase_confirmation, etat))
        return self._decision(
            "confirmer", etat, elements, fiche_id=fiche_id, phrase_code=fiche.phrase_confirmation,
            score=resultat.score if resultat else None,
            motif=motif or (resultat.raison if resultat else ""),
            mode_selection=resultat.mode if resultat and resultat.mode != "aucun" else None,
            attend="touche", touches=[OUI, NON],
        )

    def _entrer_dans_le_menu(self, etat: EtatAppel) -> None:
        etat.etape = "menu_secours"
        etat.derniere_invite = "P-INC-2"
        etat.fiche_proposee = etat.fiche_suivante = None
        etat.echecs = max(etat.echecs, 2)   # un échec de plus après le menu : X-00 et la conseillère

    def _incertain(self, etat: EtatAppel, resultat: ResultatSelection | None, motif: str | None = None) -> Decision:
        etat.echecs += 1
        etat.fiche_proposee = etat.fiche_suivante = None
        commun = dict(
            score=resultat.score if resultat else None,
            motif=motif or (resultat.raison if resultat else ""),
            mode_selection=resultat.mode if resultat and resultat.mode != "aucun" else None,
        )
        if etat.echecs == 1:
            etat.etape = "question"
            etat.derniere_invite = "P-INC-1"
            return self._decision("incertain", etat, [self._phrase("P-INC-1", etat)],
                                  phrase_code="P-INC-1", attend="parole", **commun)
        if etat.echecs == 2:
            self._entrer_dans_le_menu(etat)
            return self._decision("incertain", etat, [self._phrase("P-INC-2", etat)], phrase_code="P-INC-2",
                                  attend="touche", touches=self._touches_de("P-INC-2"), **commun)
        # 3e échec : X-00 (pas de réponse sûre), puis la conseillère.
        etat.motif_transfert = "pas de réponse sûre après 3 essais"
        return self._demander_consentement(etat, avec_secours=True, **commun)

    def _lire_fiche(self, etat: EtatAppel, fiche_id: str, motif: str) -> Decision:
        fiche = self.base.fiches[fiche_id]
        if not self._lisible(fiche_id):
            return self._refus_non_relue(etat, fiche_id)
        if fiche.demande_age and etat.mineure is None:
            # L'âge est demandé, jamais deviné : P-AGE avant de lire la fiche.
            etat.etape = "age"
            etat.fiche_apres_age = fiche_id
            etat.fiche_proposee = etat.fiche_suivante = None
            etat.derniere_invite = "P-AGE"
            return self._decision("age", etat, [self._phrase("P-AGE", etat)], fiche_id=fiche_id,
                                  phrase_code="P-AGE", motif=f"{motif} ; l'âge est demandé avant {fiche_id}",
                                  attend="touche", touches=[OUI, NON])
        etat.etape = "apres_fiche"
        etat.fiche_courante = fiche_id
        etat.fiche_proposee = etat.fiche_suivante = etat.fiche_apres_age = None
        etat.derniere_invite = None
        etat.echecs = 0
        etat.theme = fiche.theme
        if fiche_id not in etat.fiches_donnees:
            etat.fiches_donnees.append(fiche_id)
        elements = [self._phrase("P-EMO-NEUTRE", etat), self._fiche(fiche_id, etat)]
        return self._decision("fiche", etat, elements, fiche_id=fiche_id, phrase_code="P-EMO-NEUTRE",
                              motif=motif, attend="touche", touches=sorted(fiche.menu))

    def _demander_consentement(self, etat: EtatAppel, avec_secours: bool = False, **commun) -> Decision:
        etat.etape = "consentement"
        etat.derniere_invite = "P-CONS"
        etat.fiche_proposee = etat.fiche_suivante = None
        elements = []
        fiche_id = None
        if avec_secours and self._lisible(ID_SECOURS):
            elements.append(self._fiche(ID_SECOURS, etat))
            fiche_id = ID_SECOURS
            if ID_SECOURS not in etat.fiches_donnees:
                etat.fiches_donnees.append(ID_SECOURS)
        elements.append(self._phrase("P-CONS", etat))
        commun.setdefault("motif", etat.motif_transfert or "")
        return self._decision("consentement", etat, elements, fiche_id=fiche_id, phrase_code="P-CONS",
                              attend="touche", touches=[OUI, NON], **commun)

    def _transferer(self, etat: EtatAppel, consentement: bool) -> Decision:
        transfert = self.build_transfer(etat, consentement)
        etat.etape = "transfere"
        return self._decision("transfert", etat, [self._phrase("P-TRF-1", etat)], phrase_code="P-TRF-1",
                              motif=transfert["motif_priorite"], transfert=transfert,
                              statistique=self._statistique(etat))

    def _transfert_urgent(self, etat: EtatAppel, motif: str, lire_u01: bool = True) -> Decision:
        """Danger : U-01 (conseils de sécurité) puis P-TRF-URG, et le transfert part tout de suite.

        Pas de question P-CONS pour ne pas retarder : le résumé reste vide.
        En mode production, U-01 non relue n'est pas lue, mais le transfert urgent part quand même.
        """
        etat.priorite = "urgente"
        etat.motif_priorite = motif
        etat.theme = self.base.fiches[ID_DANGER].theme
        elements = []
        if lire_u01 and self._lisible(ID_DANGER):
            elements.append(self._fiche(ID_DANGER, etat))
            if ID_DANGER not in etat.fiches_donnees:
                etat.fiches_donnees.append(ID_DANGER)
        elements.append(self._phrase("P-TRF-URG", etat))
        transfert = self.build_transfer(etat, consentement=False)
        etat.etape = "transfere"
        return self._decision("transfert_urgent", etat, elements, fiche_id=ID_DANGER if lire_u01 else None,
                              phrase_code="P-TRF-URG", motif=motif, transfert=transfert,
                              statistique=self._statistique(etat))

    def _refus_non_relue(self, etat: EtatAppel, fiche_id: str) -> Decision:
        """Mode production : une fiche non relue n'est jamais lue. On passe à la conseillère."""
        etat.motif_transfert = f"fiche {fiche_id} non relue : refusée en mode production"
        return self._demander_consentement(etat)

    def _sortie(self, etat: EtatAppel) -> Decision:
        """Touche # : phrase neutre « comme une pub », puis fin. Rien n'est gardé, pas même la statistique."""
        langue = etat.langue
        etat.effacer()
        etat.langue = langue
        etat.etape = "termine"
        return self._decision("fin_neutre", etat, [self._phrase("P-SORTIE", etat)], phrase_code="P-SORTIE",
                              motif="sortie rapide (touche #)", fin_appel=True)

    def _relance(self, etat: EtatAppel, motif: str) -> Decision:
        code = etat.derniere_invite or "P-ECO-1"
        attend = "parole" if code in ("P-ECO-1", "P-INC-1") else "touche"
        return self._decision("relance", etat, [self._phrase(code, etat)], phrase_code=code, motif=motif,
                              attend=attend, touches=self._touches_de(code))

    def _attente(self, etat: EtatAppel) -> Decision:
        """Après le transfert : rien à jouer, la conseillère a la main (sauf 9 et #)."""
        return Decision(type="attente", a_jouer=[], motif="déjà transférée")

    # ------------------------------------------------------------ outils

    def _lisible(self, fiche_id: str) -> bool:
        """En production, seule une fiche relue peut être lue. En démo, toutes (avec la mention)."""
        return self.base.fiches[fiche_id].relue or self.mode == "demo"

    def _audio(self, code: str, etat: EtatAppel) -> tuple[str | None, str | None, bool, list[str]]:
        audio, langue_jouee = trouver_audio(code, etat.langue, self.dossier_audio)
        manquant = langue_jouee != etat.langue
        return audio, langue_jouee, manquant, [bandeau_audio_manquant(etat.langue)] if manquant else []

    def _fiche(self, fiche_id: str, etat: EtatAppel) -> Element:
        f = self.base.fiches[fiche_id]
        audio, langue_jouee, manquant, bandeaux = self._audio(f.id, etat)
        non_relue = not f.relue
        return Element(
            code=f.id, genre="fiche", audio=audio, langue_audio=langue_jouee, audio_manquant=manquant,
            sous_titre_fr=f.texte_fr, sous_titre_dioula_fr=f.sous_titre_dioula_fr if langue_jouee == "dyu" else None,
            source=f.source, est_demo_non_relue=non_relue,
            bandeaux=bandeaux + ([TEXTE_FICHE_DEMO] if non_relue else []),
        )

    def _phrase(self, code: str, etat: EtatAppel) -> Element:
        p = self.base.phrases[code]
        audio, langue_jouee, manquant, bandeaux = self._audio(p.code, etat)
        return Element(
            code=p.code, genre="phrase", audio=audio, langue_audio=langue_jouee, audio_manquant=manquant,
            sous_titre_fr=p.texte_fr, sous_titre_dioula_fr=p.sous_titre_dioula_fr if langue_jouee == "dyu" else None,
            source=None, est_demo_non_relue=False, bandeaux=bandeaux,
        )

    def _touches_de(self, code: str) -> list[str]:
        phrase = self.base.phrases.get(code)
        return sorted(phrase.menu) if phrase else []

    def _statistique(self, etat: EtatAppel) -> dict:
        """La seule trace gardée : thème, langue, heure (arrondie à l'heure)."""
        return {"theme": etat.theme or "inconnu", "langue": LANGUE_JSON.get(etat.langue, etat.langue),
                "heure": f"{dt.datetime.now().hour:02d}h"}

    def _decision(self, type_: str, etat: EtatAppel, elements: list[Element], *, touches: list[str] | None = None,
                  attend: str | None = None, **champs) -> Decision:
        return Decision(
            type=type_, a_jouer=elements, attend=attend, touches_attendues=touches or [],
            delai_s=self.delai_s if attend else None, **champs,
        )
