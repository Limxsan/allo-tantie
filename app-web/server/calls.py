"""Parcours d'un appel : petite machine à états pilotée par les touches (et, dès 14h, par la voix).

Principes appliqués ici :
- l'assistant ne lit que des messages fixes et des fiches relues ;
- touche 9 (danger) et touche 0 (conseillère) marchent à tout moment ;
- l'âge est demandé, jamais deviné ;
- le résumé n'est envoyé à l'écoutante qu'avec l'accord de la femme ;
- un appel est gardé en mémoire seulement, puis effacé ; aucun contenu dans les journaux.
"""
import logging
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import config, console
from .content import FICHES, LANGS, audio_for, text_for

log = logging.getLogger("allo.calls")

THEMES = {"J-01": "violence physique", "J-02": "violence physique", "J-04": "déni de ressources",
          "A-01": "mariage forcé ou précoce", "U-01": "danger immédiat", "X-00": "hors des fiches"}
MENU = {"1": "J-01", "2": "J-04", "3": "A-01"}  # menu à touches (baoulé, ou secours)


@dataclass
class Call:
    id: str
    state: str = "VERIF"
    lang: str = "fr"
    fiches: list = field(default_factory=list)
    minor: bool | None = None
    danger: bool = False
    danger_reason: str = ""
    pending: str | None = None  # fiche à lire après une question (âge, danger)
    misheard: int = 0  # nombre de questions non comprises (2 = passage au menu à touches)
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

    def say(self, code: str) -> "Reply":
        url, played = audio_for(code, self.call.lang)
        if url is None:
            self.events.append(f"Audio {code} introuvable : lancer scripts/make_prompts.py")
        elif played != self.call.lang:
            self.events.append(f"Audio {code} pas encore enregistré en {LANGS[self.call.lang]} : version française jouée")
        self.play.append({"code": code, "url": url, "text": text_for(code)})
        return self

    def fiche(self, fiche_id: str) -> "Reply":
        fiche = FICHES[fiche_id]
        if not fiche.get("relu_par"):
            if config.MODE == "production":
                self.events.append(f"Fiche {fiche_id} non relue : refusée en production")
                return self.fiche("X-00")
            self.events.append(f"Fiche {fiche_id} lue — FICHE DE DÉMONSTRATION, non relue par un juriste")
        else:
            self.events.append(f"Fiche {fiche_id} lue (relue par : {fiche['relu_par']})")
        self.events.append(f"Source : {fiche.get('source', 'À VÉRIFIER')}")
        if fiche_id not in self.call.fiches:
            self.call.fiches.append(fiche_id)
        return self.say(fiche_id)

    def to_dict(self) -> dict:
        return {"call_id": self.call.id, "state": self.call.state, "lang": self.call.lang,
                "play": self.play, "events": self.events, "ended": self.ended,
                "transfer": self.transfer}


def start_call() -> dict:
    _purge()
    call = Call(id=secrets.token_urlsafe(12))  # aléatoire, sans lien avec un numéro
    CALLS[call.id] = call
    log.info("appel démarré")
    r = Reply(call)
    r.events.append("Rappel : vérification neutre que c'est bien la bonne personne")
    return r.say("P-VERIF").to_dict()


def _summary(call: Call) -> str:
    """Résumé de 5 lignes maximum, construit à partir de données structurées (pas de texte libre)."""
    themes = sorted({THEMES.get(f, f) for f in call.fiches}) or ["non précisé"]
    minor = {True: "oui", False: "non", None: "non demandé"}[call.minor]
    return "\n".join([
        f"Langue : {LANGS[call.lang]}",
        f"Thème : {', '.join(themes)}",
        f"Fiches déjà écoutées : {', '.join(call.fiches) or 'aucune'}",
        f"Moins de 18 ans (déclaré) : {minor}",
        f"Danger signalé : {'oui (' + call.danger_reason + ')' if call.danger else 'non'}",
    ])


def _transfer(r: Reply, consent: bool) -> None:
    call = r.call
    priority = "urgente" if call.danger else "normale"
    payload = {
        "id_appel": call.id,
        "langue": call.lang,
        "region_dite": None,
        "theme": ", ".join(sorted({THEMES.get(f, f) for f in call.fiches})) or "non précisé",
        "priorite_suggeree": priority,
        "motif_priorite": call.danger_reason if call.danger else "aucun signal de danger",
        "fiches_donnees": call.fiches,
        "consentement_resume": consent,
        "resume": _summary(call) if consent else None,
        "horodatage": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    n = console.publish(payload)
    r.transfer = payload
    r.events.append(f"Transfert {priority} vers le 1308 (SIMULÉ) — {n} console(s) connectée(s)")
    r.events.append("Résumé transmis avec l'accord de la femme" if consent else "Aucun résumé transmis")
    _end(r)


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

    if key == "9":  # danger, à tout moment
        call.danger, call.danger_reason = True, "touche 9 pressée"
        r.events.append("DANGER : transfert urgent proposé immédiatement")
        r.say("P-TRF-URG")
        _transfer(r, consent=False)
        return r.to_dict()

    if s == "VERIF":
        if key == "1":
            call.state = "LANG"
            r.say("P-LANG")
        else:
            r.events.append("Ce n'est peut-être pas la bonne personne : phrase neutre et fin")
            r.say("P-SORTIE")
            _end(r)
        return r.to_dict()

    if key == "0" and s != "CONSENT":  # conseillère, à tout moment
        call.state = "CONSENT"
        r.events.append("Demande de conseillère : accord pour le résumé demandé")
        r.say("P-CONS")
        return r.to_dict()

    if s == "LANG":
        langs = {"1": "fr", "2": "dyu", "3": "bci"}
        if key not in langs:
            return r.say("P-LANG").to_dict()
        call.lang = langs[key]
        r.events.append(f"Langue choisie : {LANGS[call.lang]}")
        r.say("P-ACC-1")
        if call.lang == "bci":
            call.state = "MENU"
            r.events.append("Baoulé : menu à touches (pas de reconnaissance vocale)")
            r.say("P-INC-2")
        else:
            call.state = "QUESTION"
            r.events.append("En attente de la question (voix à partir de 14h ; touches 1, 2, 3 en secours)")
        return r.to_dict()

    if s == "DANGER_CONF":
        if key not in ("1", "2"):
            return r.say("P-CONF-U01").to_dict()
        if key == "1":
            call.danger = True
            r.events.append("DANGER confirmé par la femme : consignes de sécurité puis transfert urgent")
            r.fiche("U-01")
            _transfer(r, consent=False)
            return r.to_dict()
        r.events.append("Pas de danger immédiat déclaré : on continue")
        call.state = "QUESTION"
        if call.pending:
            target, call.pending = call.pending, None
            return _read_or_ask_age(r, target).to_dict()
        return r.say("P-INC-2").to_dict()

    if s == "CONSENT":
        if key not in ("1", "2"):
            return r.say("P-CONS").to_dict()
        r.say("P-TRF-1")
        _transfer(r, consent=(key == "1"))
        return r.to_dict()

    if s == "AGE":
        if key not in ("1", "2"):
            return r.say("P-AGE").to_dict()
        call.minor = key == "1"
        r.events.append(f"Âge déclaré par la femme : {'moins de 18 ans' if call.minor else '18 ans ou plus'}")
        call.state = "AFTER"
        return r.fiche(call.pending or "A-01").to_dict()

    if s in ("QUESTION", "MENU", "AFTER"):
        last = call.fiches[-1] if call.fiches else None
        follow = FICHES.get(last, {}).get("suite", {}) if s == "AFTER" else {}
        if key in follow:
            call.state = "AFTER"
            return r.fiche(follow[key]).to_dict()
        if key in MENU:
            return _read_or_ask_age(r, MENU[key]).to_dict()
        if key == "#":
            r.say("P-FIN-1")
            _end(r)
            return r.to_dict()
        return r.say("P-INC-2").to_dict()

    return r.to_dict()


def _read_or_ask_age(r: Reply, target: str) -> Reply:
    call = r.call
    if FICHES[target].get("demande_age") and call.minor is None:
        call.state, call.pending = "AGE", target
        return r.say("P-AGE")
    call.state = "AFTER"
    return r.fiche(target)


def handle_text(call_id: str, text: str, choice: dict) -> dict | None:
    """Question posée à la voix (français) : danger d'abord, puis fiche sûre, sinon une conseillère."""
    call = CALLS.get(call_id)
    if call is None:
        return None
    call.last_seen = time.time()
    r = Reply(call)
    if call.state not in ("QUESTION", "AFTER", "MENU"):
        r.events.append("Message vocal ignoré à cette étape : utiliser les touches")
        return r.to_dict()
    if not text:
        call.misheard += 1
        r.events.append("Rien de compréhensible n'a été entendu")
        if call.misheard >= 2:
            call.state = "MENU"
            r.events.append("Deux essais sans succès : passage au menu à touches")
            return r.say("P-INC-2").to_dict()
        return r.say("P-INC-1").to_dict()

    r.events.append(f"Texte compris (affiché ici, jamais enregistré) : « {text} »")
    sure_txt = "sûr" if choice["sure"] else "PAS assez sûr"
    r.events.append(f"Fiche la plus proche : {choice['fiche']} (score {choice['score']}) ; "
                    f"2e : {choice['second']} ({choice['second_score']}) → {sure_txt}")

    if choice["danger_words"] or choice["fiche"] == "U-01":
        call.danger_reason = "mots : " + ", ".join(choice["danger_words"]) if choice["danger_words"] else "phrase proche d'un danger"
        r.events.append(f"Signal de danger ({call.danger_reason}) : Tantie pose la question, la femme décide")
        call.state = "DANGER_CONF"
        call.pending = choice["fiche"] if choice["sure"] and choice["fiche"] not in ("U-01", "X-00") else None
        r.say("P-EMO-PEUR")
        return r.say("P-CONF-U01").to_dict()

    if choice["sure"] and choice["fiche"] not in ("X-00", "U-01"):
        call.misheard = 0
        return _read_or_ask_age(r, choice["fiche"]).to_dict()

    r.events.append("Pas de fiche sûre : Tantie ne devine pas, elle propose une conseillère")
    r.fiche("X-00")
    call.state = "CONSENT"
    return r.say("P-CONS").to_dict()


def hang_up(call_id: str) -> bool:
    call = CALLS.pop(call_id, None)
    if call:
        log.info("appel raccroché")
    return call is not None
