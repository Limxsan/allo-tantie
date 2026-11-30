"""Le moteur de réponse du rôle 2 (IA/moteur), créé une seule fois pour tout le serveur.

À sa création, il affiche le mode (demo ou production) en grand et charge le modèle e5 en
arrière-plan ; en attendant, il répond par mots-clés et par touches.
ALLO_PRELOAD=0 (tests) : pas de chargement du modèle, sélection par mots-clés seulement.
"""
import os

from moteur import Moteur

from .config import AUDIO_DIR

MOTEUR = Moteur(dossier_audio=AUDIO_DIR, charger_modele=os.environ.get("ALLO_PRELOAD", "1") != "0")
