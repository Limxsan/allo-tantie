"""Parcours d'un appel : le serveur garde le début, puis le moteur du rôle 2 pilote.

Ce que ce fichier garde (rôle 1) :
- le début de l'appel : tout de suite le menu de langue P-LANG (sans « Tantie ») : la partie
  française (audio/fr/P-LANG), puis la partie dioula dite par maman (audio/dyu/P-LANG.mp3) ;
  1 français, 2 dioula ; 9 danger et # sortie rapide marchent dès ce menu ; autre touche ou pas
  de réponse : le menu est rejoué (2 fois au plus), puis français par défaut ;
- le rappel neutre P-VERIF, seulement avec ALLO_TANTIE_RAPPEL=1 (désactivé par défaut) :
  1 = c'est bien elle, puis le menu de langue ; autre touche : P-SORTIE et fin ;
- la langue de l'appel : chaque audio est cherché dans la langue choisie ; s'il manque, la
  version française est jouée (bandeau « audio dioula à venir »), sinon le sous-titre seul :
  l'appel n'est jamais bloqué ;
- l'envoi du transfert à la console, et l'effacement de l'appel à la fin.
Ensuite, le moteur (IA/moteur) décide de tout : touches 9, 0, #, question du danger,
confirmation P-CONF, âge P-AGE, fiches, escalade, résumé consenti (voir moteur/moteur.py).

Principes : l'assistant ne lit que des messages fixes et des fiches ; un appel est gardé en
mémoire seulement, puis effacé ; aucun contenu dans les journaux.
"""
import logging
import secrets
import time
from dataclasses import dataclass, field

from moteur.audio import trouver_audio
from moteur.modeles import Decision, EtatAppel

from . import config, console
from .content import LANGS, audio_dans, text_for
from .tantie import MOTEUR

log = logging.getLogger("allo.calls")

LANGUES_DU_MENU = MOTEUR.base.phrases["P-LANG"].menu   # {"1": "fr", "2": "dyu"}
LANGUE_PAR_DEFAUT = "fr"      # sans choix (menu rejoué 2 fois, touche 9 dans le menu) : français
RELANCES_MAX_LANG = 2         # le menu de langue est rejoué 2 fois au plus
TOUCHE_DANGER, TOUCHE_SORTIE = "9", "#"
AVANT_LE_CHOIX = ("VERIF", "LANG")   # touches seulement : ni voix, ni texte


@dataclass
class Call:
    id: str
    state: str = "LANG"        # VERIF (option), LANG (choix de la langue), puis l'étape du moteur, puis ENDED
    lang: str = LANGUE_PAR_DEFAUT
    relances_lang: int = 0     # nombre de fois où le menu de langue a été rejoué
    etat: EtatAppel = field(default_factory=lambda: MOTEUR.nouvel_appel(LANGUE_PAR_DEFAUT))
    last_seen: float = field(default_factory=time.time)


CALLS: dict[str, Call] = {}


def _purge() -> None:
    now = time.time()
    for cid in [c.id for c in CALLS.values() if now - c.last_seen > config.CALL_TTL_SECONDS]:
        CALLS.pop(cid, None)


class Reply:
    """Ce que le simulateur doit jouer et afficher après une action."""

    def __init__(self, call: Call):
        self.call = call
        self.play: list[dict] = []
        self.events: list[str] = []
        self.ended = False
        self.transfer: dict | None = None
        self.attend: str | None = None      # « touche » ou « parole » : le simulateur lance le délai
        self.delai_s: float | None = None

    def say(self, code: str) -> "Reply":
        """Une phrase jouée par le serveur lui-même au rappel (P-VERIF, P-SORTIE), avant le choix."""
        chemin, langue_jouee = trouver_audio(code, self.call.lang, config.AUDIO_DIR)
        bandeaux = []
        if chemin is None:
            self.events.append(f"Audio {code} pas encore enregistré : sous-titre seul")
            bandeaux = [f"audio {LANGS[self.call.lang]} à venir"]
        elif langue_jouee != self.call.lang:
            self.events.append(f"Audio {code} pas encore enregistré en {LANGS[self.call.lang]} : version française jouée")
            bandeaux = [f"audio {LANGS[self.call.lang]} à venir"]
        self.play.append({"code": code, "url": f"/audio/{chemin}" if chemin else None,
                          "text": text_for(code), "bandeaux": bandeaux})
        return self

    def menu_langue(self) -> "Reply":
        """P-LANG : la partie française (audio/fr/P-LANG), puis la partie dioula dite par maman
        (audio/dyu/P-LANG.mp3). Un seul sous-titre pour les deux. Puis le délai de 8 s."""
        partie_fr, partie_dyu = audio_dans("fr", "P-LANG"), audio_dans("dyu", "P-LANG")
        bandeaux = []
        for nom, url in (("français", partie_fr), ("dioula", partie_dyu)):
            if url is None:   # jamais bloquant : le sous-titre reste, le menu marche
                self.events.append(f"Audio P-LANG en {nom} pas encore enregistré : sous-titre seul")
                bandeaux.append(f"audio {nom} à venir")
        self.play.append({"code": "P-LANG", "url": partie_fr, "text": text_for("P-LANG"), "bandeaux": bandeaux})
        if partie_dyu:   # la suite du même message : pas de 2e sous-titre
            self.play.append({"code": "P-LANG", "url": partie_dyu, "text": "", "bandeaux": []})
        self.attend, self.delai_s = "touche", MOTEUR.delai_s
        return self

    def decision(self, d: Decision) -> "Reply":
        """Ce que le moteur a décidé : sons à jouer, mentions, transfert."""
        call = self.call
        if d.motif:
            self.events.append(f"Tantie ({d.type}) : {d.motif}")
        for e in d.a_jouer:
            if e.genre == "fiche":
                if e.est_demo_non_relue:
                    self.events.append(f"Fiche {e.code} lue — FICHE DE DÉMONSTRATION, non relue par un juriste")
                self.events.append(f"Source : {e.source}")
            if e.audio_manquant:   # le moteur a déjà pris la version française si elle existe
                joue = "version française jouée" if e.audio else "sous-titre seul"
                self.events.append(f"Audio {e.code} pas encore enregistré en {LANGS[call.lang]} : {joue}")
            self.play.append({"code": e.code, "url": f"/audio/{e.audio}" if e.audio else None,
                              "text": e.sous_titre_dioula_fr or e.sous_titre_fr, "bandeaux": e.bandeaux})
        self.attend, self.delai_s = d.attend, d.delai_s
        if call.state not in AVANT_LE_CHOIX:
            call.state = call.etat.etape
        if d.transfert is not None:
            n = console.publish(d.transfert)
            self.transfer = d.transfert
            priorite = d.transfert["priorite_suggeree"]
            self.events.append(f"Transfert {priorite} vers le 1308 (SIMULÉ) — {n} console(s) connectée(s)")
            self.events.append("Résumé transmis avec l'accord de la femme" if d.transfert["resume"]
                               else "Aucun résumé transmis")
            _end(self)
        elif d.fin_appel:
            _end(self)
        return self

    def to_dict(self) -> dict:
        return {"call_id": self.call.id, "state": self.call.state, "lang": self.call.lang,
                "play": self.play, "events": self.events, "ended": self.ended,
                "transfer": self.transfer, "attend": self.attend, "delai_s": self.delai_s}


def start_call() -> dict:
    _purge()
    call = Call(id=secrets.token_urlsafe(12))  # aléatoire, sans lien avec un numéro
    CALLS[call.id] = call
    log.info("appel démarré")
    r = Reply(call)
    if config.RAPPEL:   # option : vérification neutre d'abord (P-VERIF)
        call.state = "VERIF"
        r.events.append("Rappel : vérification neutre que c'est bien la bonne personne (ALLO_TANTIE_RAPPEL=1)")
        return r.say("P-VERIF").to_dict()
    r.events.append("Rappel depuis un numéro neutre : d'abord le choix de la langue")
    return r.menu_langue().to_dict()


def _fixer_langue(call: Call, langue: str) -> None:
    """La langue de tout l'appel : passée au moteur (audios, résumé de la console)."""
    call.lang = langue
    call.etat.langue = langue
    call.state = "MOTEUR"


def _accueil(r: Reply, langue: str, motif: str) -> Reply:
    _fixer_langue(r.call, langue)
    r.events.append(motif)
    return r.decision(MOTEUR.accueil(r.call.etat))


def _rejouer_menu(r: Reply, motif: str) -> Reply:
    """Autre touche ou pas de réponse : le menu est rejoué 2 fois au plus, puis français par défaut."""
    call = r.call
    if call.relances_lang >= RELANCES_MAX_LANG:
        return _accueil(r, LANGUE_PAR_DEFAUT, f"{motif} : menu déjà rejoué {RELANCES_MAX_LANG} fois, français par défaut")
    call.relances_lang += 1
    r.events.append(f"{motif} : choix de la langue rejoué ({call.relances_lang}/{RELANCES_MAX_LANG})")
    return r.menu_langue()


def _end(r: Reply) -> None:
    r.ended = True
    r.call.state = "ENDED"
    CALLS.pop(r.call.id, None)  # rien n'est gardé après l'appel
    r.events.append("Fin d'appel : données de l'appel effacées de la mémoire")
    log.info("appel terminé")


def press_key(call_id: str, key: str) -> dict | None:
    call = CALLS.get(call_id)
    if call is None:
        return None
    call.last_seen = time.time()
    r = Reply(call)
    r.events.append(f"Touche {key}")

    if call.state == "VERIF" and key not in (TOUCHE_DANGER, TOUCHE_SORTIE):
        if key == "1":
            call.state = "LANG"
            return r.menu_langue().to_dict()
        r.events.append("Ce n'est peut-être pas la bonne personne : phrase neutre et fin")
        r.say("P-SORTIE")
        _end(r)
        return r.to_dict()

    if call.state in AVANT_LE_CHOIX:
        if call.state == "LANG" and key in LANGUES_DU_MENU:   # 1 français, 2 dioula
            langue = LANGUES_DU_MENU[key]
            return _accueil(r, langue, f"Langue choisie : {LANGS[langue]}").to_dict()
        if key == TOUCHE_DANGER:                   # le danger d'abord : transfert urgent tout de suite
            _fixer_langue(call, LANGUE_PAR_DEFAUT)
        elif key != TOUCHE_SORTIE:                 # 0, 3 à 8, * : le menu est rejoué
            return _rejouer_menu(r, f"Touche {key} hors du menu").to_dict()

    if key == TOUCHE_DANGER:
        r.events.append("DANGER : transfert urgent proposé immédiatement")
    return r.decision(MOTEUR.on_key(key, call.etat)).to_dict()


def handle_text(call_id: str, text: str, source: str = "voix") -> dict | None:
    """Question posée à la voix (transcrite) ou tapée dans le champ texte : le moteur décide."""
    call = CALLS.get(call_id)
    if call is None:
        return None
    call.last_seen = time.time()
    r = Reply(call)
    if call.state in AVANT_LE_CHOIX:
        r.events.append("Message ignoré à cette étape : utiliser les touches")
        return r.to_dict()
    if text:
        quoi = "Texte compris" if source == "voix" else "Texte tapé"
        r.events.append(f"{quoi} (affiché ici, jamais enregistré) : « {text} »")
    else:
        r.events.append("Rien de compréhensible n'a été entendu")
    return r.decision(MOTEUR.decide(text, call.lang, call.etat)).to_dict()


def handle_menu(call_id: str, motif: str) -> dict | None:
    """Voix impossible à comprendre ici (dioula, ou reconnaissance indisponible) : le menu à touches."""
    call = CALLS.get(call_id)
    if call is None:
        return None
    call.last_seen = time.time()
    r = Reply(call)
    r.events.append(motif)
    return r.decision(MOTEUR.menu_a_touches(call.etat, motif)).to_dict()


def handle_timeout(call_id: str) -> dict | None:
    """Pas de réponse pendant le délai : le moteur repose la question une fois, puis passe à la conseillère."""
    call = CALLS.get(call_id)
    if call is None:
        return None
    call.last_seen = time.time()
    r = Reply(call)
    if call.state == "LANG":
        return _rejouer_menu(r, "Pas de réponse").to_dict()
    if call.state == "VERIF":
        return r.to_dict()   # pas de délai avant que la femme soit identifiée
    r.events.append("Pas de réponse pendant le délai")
    return r.decision(MOTEUR.on_timeout(call.etat)).to_dict()


def hang_up(call_id: str) -> bool:
    call = CALLS.pop(call_id, None)
    if call:
        log.info("appel raccroché")
    return call is not None
