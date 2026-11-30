# Ressources utilisées par Allô Tantie

Chaque outil, modèle, bibliothèque, voix et assistant d'IA est noté ici **au moment où on l'ajoute**, avec sa licence.
Ce fichier sert à la fiche technique remise au jury.

Pendant un appel, **aucune API d'IA externe n'est appelée** (ni Claude, ni GPT, ni autre). Tout tourne en local, sans carte graphique.

## Modèles

| Modèle | Version | Usage | Licence | Où la licence a été lue | Ajouté le |
|---|---|---|---|---|---|
| `intfloat/multilingual-e5-small` | révision `614241f622f53c4eeff9890bdc4f31cfecc418b3` | Choisir la fiche la plus proche de la question (embeddings, sur CPU) | MIT | Fiche officielle du modèle sur Hugging Face (`license: mit`) | 29/11/2026 |

Le modèle (environ 490 Mo) est téléchargé une fois avec `scripts/telecharger_modele.py`, puis chargé uniquement depuis `models/`, sans réseau.

## Bibliothèques Python du moteur (rôle 2)

Python **3.12.10** pour toute l'équipe (licence PSF).
Versions exactes dans `requirements-moteur.txt`. Licences lues dans les métadonnées des paquets installés le 29/11/2026.

| Bibliothèque | Version | Usage | Licence déclarée |
|---|---|---|---|
| torch (version CPU) | 2.15.0 | Fait tourner le modèle d'embeddings | Apache-2.0 AND BSD-3-Clause AND autres licences libres des composants embarqués (BSD-2-Clause, BSL-1.0, ISC, MIT, Zlib) |
| sentence-transformers | 6.3.0 | Charge le modèle et calcule les embeddings | Apache-2.0 |
| transformers, huggingface-hub, tokenizers, safetensors | 5.24.1, 2.5.0, 0.23.3, 0.8.0 | Dépendances de sentence-transformers | Apache-2.0 |
| numpy, scipy, scikit-learn | 2.5.5, 1.18.1, 1.9.1 | Calcul numérique (dépendances) | BSD-3-Clause (numpy : BSD-3-Clause et autres licences libres) |
| PyYAML | 6.0.4 | Lire les fiches et les phrases en YAML | MIT |
| python-dotenv | 1.2.4 | Lire le fichier `.env` | BSD-3-Clause |
| tinytag | 2.3.2 | Lire la durée des audios (`check_audios.py`) | MIT |
| pytest | 9.2.0 | Tests automatiques | MIT |

## Voix et contenus

| Ressource | Usage | Statut |
|---|---|---|
| Voix d'une locutrice native dioula | Audios des fiches et des phrases du parcours | Consentement écrit à obtenir (rôle 3), pour l'usage « démo du hackathon et dépôt privé de l'équipe ». Le dépôt GitHub reste privé pendant le hackathon. |
| Textes des fiches (`fiches_demo.json`) | Contenu lu à l'appelante | Fiches de démonstration, **non relues** par un(e) juriste à ce jour |

## Assistants d'IA utilisés pour préparer le projet

| Assistant | Usage | Conditions |
|---|---|---|
| Claude Code (Anthropic), modèle Claude Opus 5.5 | Assistance au code du rôle 2 : moteur, garde-fous, tests, scripts, une partie des scénarios de réglage (marqués `origine: assistant_ia`) | Conditions d'utilisation d'Anthropic |

## À compléter par les rôles 1 et 3

Serveur (FastAPI, Uvicorn), reconnaissance vocale (faster-whisper, Meta MMS), synthèse vocale, chiffrement, console : à ajouter ici au moment de l'installation.
