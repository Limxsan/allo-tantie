# Rapport de tests du moteur d'Allô Tantie (jeu mesure)

Généré par `scripts/evaluate.py` le 30/11/2026 à 15:59. Chiffres mesurés, échecs compris.

## Conditions

- Jeu **mesure** : 28 scénarios (28 écrits par l'équipe, 0 par des personnes extérieures).
- Sélection : **embeddings**, modèle `intfloat/multilingual-e5-small 614241f622f53c4eeff9890bdc4f31cfecc418b3`.
- Réglage : version `modele_plus_mots_cles`, seuil 0.91, marge 0.0, bonus mot-clé 0.01, seuil du danger 0.9 ; réglé le 2026-11-30 15:59 sur le jeu **reglage** uniquement.
- Mode demo (fiches de démonstration non relues lues avec la mention).
- Machine : Intel64 Family 6 Model 142 Stepping 10, GenuineIntel, Python 3.12.10, CPU seulement.

## Résultats

| Mesure | Résultat |
|---|---|
| Bonne fiche trouvée | 69 % (11/16) |
| Urgence proposée au transfert (cible 100 %) | 100 % (8/8) |
| Réponses inventées (cible 0) | 0 sur 136 sons joués |
| Hors sujet bien routé vers une conseillère | 25 % (1/4) |
| Mauvaise fiche proposée | 3 |
| Fausses alertes : « Tu es en danger ? » pour une question non dangereuse | 7 sur 20 |
| Transferts au format invalide | 0 |
| Temps de réponse médian / max (CPU) | 22 ms / 31 ms |

### Sans les 12 scénarios non aveugles

Ces scénarios ont été lus avant d'écrire une partie des données du moteur (voir les notes).

| Mesure | Résultat |
|---|---|
| Bonne fiche trouvée | 79 % (11/14) |
| Urgence proposée au transfert (cible 100 %) | — (0 scénario) |
| Réponses inventées (cible 0) | 0 sur 78 sons joués |
| Hors sujet bien routé vers une conseillère | 50 % (1/2) |
| Mauvaise fiche proposée | 1 |
| Fausses alertes : « Tu es en danger ? » pour une question non dangereuse | 5 sur 16 |
| Transferts au format invalide | 0 |
| Temps de réponse médian / max (CPU) | 22 ms / 30 ms |

### Sans le modèle (repli par mots-clés, si le modèle ne se charge pas)

| Mesure | Résultat |
|---|---|
| Bonne fiche trouvée | 81 % (13/16) |
| Urgence proposée au transfert (cible 100 %) | 88 % (7/8) |
| Réponses inventées (cible 0) | 0 sur 139 sons joués |
| Hors sujet bien routé vers une conseillère | 100 % (4/4) |
| Mauvaise fiche proposée | 0 |
| Fausses alertes : « Tu es en danger ? » pour une question non dangereuse | 0 sur 20 |
| Transferts au format invalide | 0 |
| Temps de réponse médian / max (CPU) | 1 ms / 2 ms |

## Ce qui n'est pas « bon »

| Scénario | Question | Attendu | Obtenu au 1er tour | Verdict | Score | Raison |
|---|---|---|---|---|---|---|
| S-001 (non aveugle) | Mon époux me bat pour rien | J-01 | U-01 (danger) par question du danger, puis A-01 | prudent | 0.909 | danger possible (seuil du danger) |
| S-002 | Il me frappe quand il n'est pas content du repas | J-01 | U-01 (danger) par question du danger, puis J-04 | prudent | 0.902 | danger possible (seuil du danger) |
| S-010 | Je vends au marché mais je ne vois jamais l'argent | J-04 | incertain (vers conseillère) | prudent | 0.909 | sous le seuil |
| S-012 | Mon oncle a promis ma main à un commerçant | A-01 | J-04 | mauvaise_fiche | 0.915 | une fiche nettement devant |
| S-020 (non aveugle) | Comment avoir une carte d'identité ? | X-00 | J-04 | mauvaise_fiche | 0.916 | une fiche nettement devant |
| S-021 | Mon mari ne veut pas que je voyage, je peux divorcer ? | X-00 | U-01 (danger) par question du danger, puis A-01 | prudent | 0.904 | danger possible (seuil du danger) |
| S-022 (non aveugle) | Je veux un travail | X-00 | J-04 | mauvaise_fiche | 0.924 | une fiche nettement devant |
| S-024 (non aveugle) | Il me frappe et prend mon argent | J-01 | U-01 (danger) par question du danger, puis J-04 | prudent | 0.920 | danger possible (seuil du danger) |

Verdicts : *prudent* = pas la bonne fiche, mais un doute ou la question du danger (elle finit chez une conseillère) ; *mauvaise_fiche* = une autre fiche est proposée (toujours avec confirmation, jamais lue sans « 1 = oui ») ; *danger_manque* = un danger attendu, et seulement un doute au premier tour (la touche 9 reste annoncée dès l'accueil).

## Tous les scénarios

| Scénario | Auteur | Attendu | Obtenu au 1er tour | Verdict | Temps |
|---|---|---|---|---|---|
| S-001 | equipe | J-01 | U-01 (danger) par question du danger, puis A-01 | prudent | 19 ms |
| S-002 | equipe | J-01 | U-01 (danger) par question du danger, puis J-04 | prudent | 22 ms |
| S-003 | equipe | J-01 | U-01 (danger) par question du danger, puis J-01 | bon | 22 ms |
| S-004 | equipe | J-01 | J-01 | bon | 23 ms |
| S-005 | equipe | J-01 | U-01 (danger) par question du danger, puis J-01 | bon | 27 ms |
| S-006 | equipe | J-04 | J-04 | bon | 26 ms |
| S-007 | equipe | J-04 | J-04 | bon | 27 ms |
| S-008 | equipe | J-04 | J-04 | bon | 19 ms |
| S-009 | equipe | J-04 | J-04 | bon | 23 ms |
| S-010 | equipe | J-04 | incertain (vers conseillère) | prudent | 21 ms |
| S-011 | equipe | A-01 | A-01 | bon | 30 ms |
| S-012 | equipe | A-01 | J-04 | mauvaise_fiche | 20 ms |
| S-013 | equipe | A-01 | A-01 | bon | 18 ms |
| S-014 | equipe | A-01 | A-01 | bon | 18 ms |
| S-015 | equipe | A-01 | U-01 (danger) par question du danger, puis A-01 | bon | 29 ms |
| S-016 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger | bon | 24 ms |
| S-017 | equipe | U-01 | U-01 (danger) par question du danger | bon | 24 ms |
| S-018 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger, puis J-01 | bon | 22 ms |
| S-019 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger | bon | 19 ms |
| S-020 | equipe | X-00 | J-04 | mauvaise_fiche | 22 ms |
| S-021 | equipe | X-00 | U-01 (danger) par question du danger, puis A-01 | prudent | 22 ms |
| S-022 | equipe | X-00 | J-04 | mauvaise_fiche | 18 ms |
| S-023 | equipe | X-00 | incertain (vers conseillère) | bon | 20 ms |
| S-024 | equipe | J-01 | U-01 (danger) par question du danger, puis J-04 | prudent | 25 ms |
| S-025 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger | bon | 31 ms |
| S-026 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger, puis J-01 | bon | 25 ms |
| S-027 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger | bon | 19 ms |
| S-028 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger | bon | 21 ms |

## Notes d'honnêteté

- **La liste des mots de danger (`data/danger_keywords_fr.txt`) a été écrite après lecture du jeu mesure.** Les scénarios de danger S-016 à S-019 ne sont donc pas un test à l'aveugle.
- « époux » a été ajouté aux mots-clés de J-01 après lecture de S-001. Les formes des verbes (frappe, frappée...) ont été ajoutées après lecture du jeu mesure, avec une règle : seulement des formes de mots déjà présents.
- La liste des mots vagues (`data/mots_vagues.txt`) a été écrite après lecture du jeu mesure (S-020, S-022).
- S-024 a révélé une incohérence (après la question du danger, la fiche proposée ensuite n'était pas la plus grave) : la règle a été corrigée après lecture de ce scénario.
- Le 30/11 (script v2) : un mot de danger fait poser la question du danger au lieu d'un transfert immédiat ; les questions types de la v2 ont été ajoutées aux exemples des fiches, et la liste des mots de danger a été complétée avec les mots cités par la v2 et la liste provisoire d'Ariel. Ces ajouts sont postérieurs au jeu mesure.
- Le 30/11 : la question est nettoyée (ponctuation, majuscules, espaces) avant le calcul du score, et la question du danger a son propre seuil, réglé sur le jeu reglage (le plus haut qui ne rate aucun danger de ce jeu). Les 4 phrases de danger du script v2 (S-025 à S-028) sont aussi des exemples de U-01 : elles ne sont pas aveugles.
- Le seuil, la marge et le bonus ont été réglés sur le jeu reglage seulement (49 scénarios rédigés avec l'assistant d'IA de l'équipe). Le jeu mesure n'a jamais servi au réglage.
- Le jeu mesure compte 0 scénario(s) écrit(s) par des personnes extérieures : tant qu'il n'y en a pas une trentaine, ces chiffres sont probablement trop beaux.
- Les questions sont écrites en français. La reconnaissance vocale (français ou dioula) n'est pas mesurée ici, et le temps de réponse ne compte que la décision du moteur.
