"""Les objets échangés entre le moteur et le serveur (rôle 1) : état d'un appel, décision, son à jouer."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field

TEXTE_FICHE_DEMO = "fiche de démonstration"


@dataclass
class EtatAppel:
    """Ce que le moteur retient pendant UN appel. Jamais le texte de la question, jamais le numéro.

    Le serveur garde cet objet le temps de l'appel et le passe au moteur à chaque tour.
    """

    # Identifiant aléatoire, sans aucun lien avec le numéro de téléphone.
    id_appel: str = field(default_factory=lambda: str(uuid.uuid4()))
    langue: str = "dyu"                    # code ISO : fr, dyu (dioula), bci (baoulé)
    # accueil | question | confirmation | age | menu_secours | apres_fiche | consentement | transfere | termine
    etape: str = "accueil"
    fiche_proposee: str | None = None      # fiche en attente du « 1 = oui »
    fiche_suivante: str | None = None      # à proposer si elle répond « non » à la question du danger
    signal_danger: str | None = None       # « mot-clé : ce soir » : pourquoi la question du danger a été posée
    fiche_apres_age: str | None = None     # fiche à lire quand elle aura répondu à P-AGE
    fiche_courante: str | None = None      # dernière fiche lue (pour son menu de touches)
    fiches_donnees: list[str] = field(default_factory=list)
    echecs: int = 0                        # questions pas comprises d'affilée (escalade)
    relances: int = 0                      # silences d'affilée (8 s sans touche)
    derniere_invite: str | None = None     # phrase à reposer après un silence
    theme: str | None = None               # thème de la dernière fiche donnée (statistiques)
    priorite: str = "normale"              # « urgente » dès qu'un danger est signalé
    motif_priorite: str | None = None
    motif_transfert: str | None = None     # pourquoi on passe à une conseillère
    mineure: bool | None = None            # sa réponse à P-AGE (« Tu as moins de 18 ans ? ») ; jamais deviné
    region_dite: str | None = None         # si le serveur la demande ; jamais devinée

    def effacer(self) -> None:
        """Sortie rapide (#) : on oublie tout l'appel, sans trace."""
        identifiant = self.id_appel
        self.__init__()  # remet chaque champ à sa valeur de départ
        self.id_appel = identifiant


@dataclass
class Element:
    """Un son à jouer (une fiche ou une phrase), avec ce que l'écran doit afficher."""

    code: str                          # J-01, P-CONF-J01...
    genre: str                         # « fiche » ou « phrase »
    audio: str | None                  # relatif au dossier audio : « dyu/J-01.mp3 », « fr/J-01.wav », ou None
    langue_audio: str | None           # langue réellement jouée (le français sert de repli)
    audio_manquant: bool               # True : pas d'audio dans la langue de l'appel (bandeau « audio dioula à venir »)
    sous_titre_fr: str                 # texte_fr, mot pour mot
    sous_titre_dioula_fr: str | None   # ce que la locutrice a vraiment dit (quand c'est noté)
    source: str | None                 # pour une fiche : la loi ou l'institution citée
    est_demo_non_relue: bool           # True : afficher « fiche de démonstration »
    bandeaux: list[str] = field(default_factory=list)


@dataclass
class Decision:
    """Ce que Tantie fait à ce tour : les sons à jouer dans l'ordre, et ce qu'elle attend ensuite.

    type : accueil | confirmer | age | fiche | incertain | consentement | transfert | transfert_urgent
           | relance | fin_neutre | fin | attente
    """

    type: str
    a_jouer: list[Element]
    fiche_id: str | None = None
    phrase_code: str | None = None
    score: float | None = None
    motif: str = ""
    attend: str | None = None              # « touche », « parole » ou None
    touches_attendues: list[str] = field(default_factory=list)
    delai_s: float | None = None           # silence avant d'appeler on_timeout()
    mode_selection: str | None = None      # « embeddings » ou « mots_cles », quand une fiche a été cherchée
    transfert: dict | None = None          # JSON pour la console, quand le transfert est fait
    statistique: dict | None = None        # {theme, langue, heure} : la seule trace gardée
    fin_appel: bool = False                # True : raccrocher après la lecture (seulement après #)
    # Raccourcis vers l'élément principal : la fiche s'il y en a une, sinon le premier son.
    audio: str | None = None
    audio_manquant: bool = False
    sous_titre_fr: str | None = None
    source: str | None = None
    est_demo_non_relue: bool = False

    def __post_init__(self) -> None:
        fiches = [e for e in self.a_jouer if e.genre == "fiche"]
        principal = fiches[0] if fiches else (self.a_jouer[0] if self.a_jouer else None)
        if principal is not None:
            self.audio = principal.audio
            self.audio_manquant = principal.audio_manquant
            self.sous_titre_fr = principal.sous_titre_fr
            self.source = principal.source
        self.est_demo_non_relue = any(e.est_demo_non_relue for e in self.a_jouer)

    def en_dict(self) -> dict:
        """Pour l'envoyer au simulateur en JSON."""
        return asdict(self)
