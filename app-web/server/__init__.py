"""Serveur Allô Tantie (prototype Tech4Her 2026)."""
import sys
from pathlib import Path

# Le moteur de réponse du rôle 2 vit dans IA/moteur : on le rend importable (« import moteur »).
_IA = Path(__file__).resolve().parents[2] / "IA"
if str(_IA) not in sys.path:
    sys.path.insert(0, str(_IA))
