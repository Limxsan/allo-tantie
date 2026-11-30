# Allô Tantie : serveur d'appel, simulateur, moteur de réponse et reconnaissance vocale.
# Tout tourne sur le processeur, SANS internet une fois l'image construite :
# les modèles (e5 pour choisir la fiche, Whisper pour la voix) sont copiés dans l'image.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

WORKDIR /app

# 1. Les bibliothèques, aux versions exactes (couche gardée en cache tant que la liste ne change pas).
COPY requirements-docker.txt .
RUN pip install -r requirements-docker.txt

# 2. Un utilisateur sans droits d'administrateur : le serveur ne tourne jamais en root.
RUN useradd --create-home --uid 1000 tantie

# 3. Les modèles, puis le code. Le fichier .env n'est PAS copié (voir .dockerignore) :
#    les secrets arrivent au lancement, par docker-compose (env_file).
COPY --chown=tantie:tantie models/ models/
COPY --chown=tantie:tantie IA/ IA/
COPY --chown=tantie:tantie app-web/ app-web/

USER tantie

# 4. Vérifications à la construction : chaque modèle se charge sans internet, et les embeddings
#    des exemples sont calculés une fois pour toutes (cache dans l'image, rien à écrire au démarrage).
RUN cd /app/IA && python -c "\
from moteur.config import lire_parametres_selection; \
from moteur.donnees import charger_base; \
from moteur.selection import Selecteur; \
s = Selecteur(charger_base(), lire_parametres_selection(), charger_modele=True, en_arriere_plan=False); \
assert s.pret, s.echec_chargement; print('Modèle e5 et cache des embeddings : prêts')"
RUN python -c "\
import pathlib; from faster_whisper import WhisperModel; \
tailles = [p.name for p in pathlib.Path('/app/models').glob('whisper-*')]; \
[WhisperModel(f'/app/models/{t}', device='cpu', compute_type='int8') for t in tailles]; \
print('Whisper prêt :', ', '.join(tailles))"

WORKDIR /app/app-web
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000"]
