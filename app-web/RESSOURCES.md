# RESSOURCES.md — Bibliothèques, modèles et outils d'IA d'Allô Tantie

Obligation du règlement Tech4Her (TDR, section 9.1) : toute bibliothèque, API, modèle ou outil d'IA utilisé est déclaré avec sa licence dans la fiche technique.
**Règle de l'équipe** : on ajoute une ligne **au moment où on installe** la ressource.

Les licences des modèles ont été vérifiées le 29 novembre 2026 sur leur page officielle. Celles marquées « À VÉRIFIER » restent à contrôler avant le dépôt du 1er décembre.

## Modèles d'IA (tous exécutés en local, aucune donnée envoyée à l'extérieur)

| Ressource | Usage | Licence | Source | Remarque |
| --- | --- | --- | --- | --- |
| Whisper `small` et `base`, convertis par Systran (CTranslate2) | Reconnaissance vocale du français | MIT | https://huggingface.co/Systran/faster-whisper-small | **small retenu** au chronométrage du 30/11 (3,0 % d'erreurs de mots contre 9,6 % pour base ; 3,5 s par question sur CPU) ; seul modèle dans l'image Docker |
| multilingual-e5-small (intfloat) | Sélection de la fiche (embeddings) | MIT | https://huggingface.co/intfloat/multilingual-e5-small | Préfixes `query:` / `passage:` obligatoires |
| Meta MMS `mms-1b-all`, adaptateur `dyu` | Reconnaissance vocale du dioula (optionnel) | **CC-BY-NC 4.0 (non commercial)** | https://huggingface.co/facebook/mms-1b-all | Le baoulé (`bci`) n'est **pas** pris en charge par MMS, d'où le menu à touches |
| Voix Piper `fr_FR-siwis-medium` | Pré-synthèse des fiches en audio français | CC-BY 4.0 (base SIWIS, université d'Édimbourg) | https://huggingface.co/rhasspy/piper-voices | Attribution à citer dans la fiche technique |

## Bibliothèques

| Ressource | Usage | Licence |
| --- | --- | --- |
| faster-whisper | Exécution de Whisper sur CPU | MIT |
| piper-tts | Fabrication des audios français (outil, pas dans le parcours d'appel) | GPL-3.0 |
| PyTorch (CPU) | Calcul pour les embeddings et MMS | À VÉRIFIER (BSD-3-Clause attendu) |
| sentence-transformers | Embeddings | À VÉRIFIER (Apache-2.0 attendu) |
| transformers | Chargement de MMS | À VÉRIFIER (Apache-2.0 attendu) |
| huggingface_hub | Téléchargement des modèles (une seule fois, hors appel) | À VÉRIFIER (Apache-2.0 attendu) |
| FastAPI, Uvicorn, python-multipart | Serveur | À VÉRIFIER (MIT / BSD attendus) |
| PyYAML | Lecture des fiches | À VÉRIFIER (MIT attendu) |
| cryptography | Chiffrement du numéro | À VÉRIFIER (Apache-2.0 / BSD) |
| pytest | Tests | À VÉRIFIER (MIT attendu) |
| psutil | Mesure de la mémoire dans le script de vérification | À VÉRIFIER (BSD-3-Clause attendu) |

## Interface du simulateur (téléphone à touches)

| Ressource | Usage | Licence |
| --- | --- | --- |
| Police VT323 (Peter Hull) | Texte de l'écran du téléphone simulé ; fichier local `web/simulator/polices/`, aucun appel à internet | SIL Open Font License 1.1 (texte joint : `web/simulator/polices/OFL.txt`) |
| Playwright pour Python, avec le Chrome installé | Essais des 5 scènes dans un vrai navigateur et captures d'écran (outil de développement : ni dans le dépôt, ni dans l'image Docker) | Apache-2.0 |

## Services externes

| Ressource | Statut |
| --- | --- |
| Africa's Talking (voix) | **Non utilisé** : la voix n'est pas proposée en Côte d'Ivoire (seulement les SMS, d'après la liste officielle consultée le 29/11/2026) |
| Twilio | Non utilisé |

## Assistants d'IA utilisés par l'équipe

| Outil | Usage | Conditions |
| --- | --- | --- |
| Claude (Anthropic), y compris Claude Code | Dossier, maquette, fiche projet, scripts d'installation, assistance au code | Conditions d'utilisation d'Anthropic |
| *(autre outil utilisé par un membre)* | *à compléter* | *à compléter* |
