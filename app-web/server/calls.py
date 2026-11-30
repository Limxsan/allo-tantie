"""Parcours d'un appel : le serveur garde le début, puis le moteur du rôle 2 pilote.

Ce que ce fichier garde (rôle 1) :
- le rappel neutre P-VERIF (si quelqu'un d'autre décroche : P-SORTIE et fin) ;
- le choix de la langue P-LANG (1 français, 2 dioula, 3 baoulé : touches seulement) ;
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

from moteur.modeles import Decision, EtatAppel

from . import config, console
from .content import LANGS, audio_for, text_for
from .tantie import MOTEUR

log = logging.getLogger("allo.calls")

LANGUES_DU_MENU = MOTEUR.base.phrases["P-LANG"].menu   # {"1": "fr", "2": "dyu", "3": "bci"}


@dataclass
class Call:
    id: str
    state: str = "VERIF"       # VERIF, LANG, puis l'étape du moteur, puis ENDED
    lang: str = "fr"
    etat: EtatAppel = field(default_factory=lambda: MOTEUR.nouvel_appel("fr"))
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
        """Une phrase jouée par le serveur lui-même (P-VERIF, P-LANG, P-SORTIE)."""
        url, played = audio_for(code, self.call.lang)
        bandeaux = []
        if url is None:
            self.events.append(f"Audio {code} pas encore enregistré : sous-titre seul")
            bandeaux = [f"audio {LANGS[self.call.lang]} à venir"]
        elif played != self.call.lang:
            self.events.append(f"Audio {code} pas encore enregistré en {LANGS[self.call.lang]} : version française jouée")
            bandeaux = [f"audio {LANGS[self.call.lang]} à venir"]
        self.play.append({"code": code, "url": url, "text": text_for(code), "bandeaux": bandeaux})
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
            if e.audio_manquant:
                joue = "version française jouée" if e.audio else "sous-titre seul"
                self.events.append(f"Audio {e.code} pas encore enregistré en {LANGS[call.lang]} : {joue}")
            self.play.append({"code": e.code, "url": f"/audio/{e.audio}" if e.audio else None,
                              "text": e.sous_titre_dioula_fr or e.sous_titre_fr, "bandeaux": e.bandeaux})
        self.attend, self.delai_s = d.attend, d.delai_s
        if call.state not in ("VERIF", "LANG"):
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
    r.events.append("Rappel : vérification neutre que c'est bien la bonne personne")
    r.say("P-VERIF")
    return r.to_dict()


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
    s = call.state

    if s == "VERIF" and key != "9":
        if key == "1":
            call.state = "LANG"
            r.say("P-LANG")
        else:
            r.events.append("Ce n'est peut-être pas la bonne personne : phrase neutre et fin")
            r.say("P-SORTIE")
            _end(r)
        return r.to_dict()

    if s == "LANG" and key in LANGUES_DU_MENU:
        call.lang = LANGUES_DU_MENU[key]
        call.etat.langue = call.lang
        r.events.append(f"Langue choisie : {LANGS[call.lang]}")
        call.state = "MOTEUR"
        if call.lang == "bci":
            r.events.append("Baoulé (PRÉVU) : menu à touches, pas de reconnaissance vocale")
        return r.decision(MOTEUR.accueil(call.etat, menu_a_touches=call.lang == "bci")).to_dict()
    if s == "LANG" and key not in ("0", "9", "#"):
        r.say("P-LANG")
        return r.to_dict()

    if key == "9":
        r.events.append("DANGER : transfert urgent proposé immédiatement")
    return r.decision(MOTEUR.on_key(key, call.etat)).to_dict()


def handle_text(call_id: str, text: str, source: str = "voix") -> dict | None:
    """Question posée à la voix (transcrite) ou tapée dans le champ texte : le moteur décide."""
    call = CALLS.get(call_id)
    if call is None:
        return None
    call.last_seen = time.time()
    r = Reply(call)
    if call.state in ("VERIF", "LANG"):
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
    if call.state in ("VERIF", "LANG"):
        return r.to_dict()   # pas de délai avant que la femme soit identifiée et ait choisi sa langue
    r.events.append("Pas de réponse pendant le délai")
    return r.decision(MOTEUR.on_timeout(call.etat)).to_dict()


def hang_up(call_id: str) -> bool:
    call = CALLS.pop(call_id, None)
    if call:
        log.info("appel raccroché")
    return call is not None
