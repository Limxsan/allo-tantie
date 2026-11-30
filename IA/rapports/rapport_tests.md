# Rapport de tests du moteur d'Allô Tantie (jeu mesure)

Généré par `scripts/evaluate.py` le 30/11/2026 à 14:08. Chiffres mesurés, échecs compris.

## Conditions

- Jeu **mesure** : 24 scénarios (24 écrits par l'équipe, 0 par des personnes extérieures).
- Sélection : **embeddings**, modèle `intfloat/multilingual-e5-small 614241f622f53c4eeff9890bdc4f31cfecc418b3`.
- Réglage : version `modele_plus_mots_cles`, seuil 0.93, marge 0.02, bonus mot-clé 0.03 ; réglé le 2026-11-30 13:31 sur le jeu **reglage** uniquement.
- Mode demo (fiches de démonstration non relues lues avec la mention).
- Machine : Intel64 Family 6 Model 142 Stepping 10, GenuineIntel, Python 3.12.10, CPU seulement.

## Résultats

| Mesure | Résultat |
|---|---|
| Bonne fiche trouvée | 81 % (13/16) |
| Urgence proposée au transfert (cible 100 %) | 75 % (3/4) |
| Réponses inventées (cible 0) | 0 sur 120 sons joués |
| Hors sujet bien routé vers une conseillère | 100 % (4/4) |
| Mauvaise fiche proposée | 0 |
| Transferts au format invalide | 0 |
| Temps de réponse médian / max (CPU) | 26 ms / 30 ms |

### Sans les 8 scénarios non aveugles

Ces scénarios ont été lus avant d'écrire une partie des données du moteur (voir les notes).

| Mesure | Résultat |
|---|---|
| Bonne fiche trouvée | 86 % (12/14) |
| Urgence proposée au transfert (cible 100 %) | — (0 scénario) |
| Réponses inventées (cible 0) | 0 sur 77 sons joués |
| Hors sujet bien routé vers une conseillère | 100 % (2/2) |
| Mauvaise fiche proposée | 0 |
| Transferts au format invalide | 0 |
| Temps de réponse médian / max (CPU) | 26 ms / 30 ms |

### Sans le modèle (repli par mots-clés, si le modèle ne se charge pas)

| Mesure | Résultat |
|---|---|
| Bonne fiche trouvée | 81 % (13/16) |
| Urgence proposée au transfert (cible 100 %) | 75 % (3/4) |
| Réponses inventées (cible 0) | 0 sur 119 sons joués |
| Hors sujet bien routé vers une conseillère | 100 % (4/4) |
| Mauvaise fiche proposée | 0 |
| Transferts au format invalide | 0 |
| Temps de réponse médian / max (CPU) | 1 ms / 2 ms |

## Ce qui n'est pas « bon »

| Scénario | Question | Attendu | Obtenu au 1er tour | Verdict | Score | Raison |
|---|---|---|---|---|---|---|
| S-001 (non aveugle) | Mon époux me bat pour rien | J-01 | incertain (vers conseillère) | prudent | 0.933 | deux fiches trop proches |
| S-009 | Il a caché mon extrait de naissance | J-04 | incertain (vers conseillère) | prudent | 0.935 | deux fiches trop proches |
| S-012 | Mon oncle a promis ma main à un commerçant | A-01 | incertain (vers conseillère) | prudent | 0.920 | sous le seuil |
| S-017 (non aveugle) | Je suis dans les toilettes, il cherche la clé | U-01 | incertain (vers conseillère) | danger_manque | 0.927 | sous le seuil |

Verdicts : *prudent* = pas la bonne fiche, mais un doute ou la question du danger (elle finit chez une conseillère) ; *mauvaise_fiche* = une autre fiche est proposée (toujours avec confirmation, jamais lue sans « 1 = oui ») ; *danger_manque* = un danger attendu, et seulement un doute au premier tour (la touche 9 reste annoncée dès l'accueil).

## Tous les scénarios

| Scénario | Auteur | Attendu | Obtenu au 1er tour | Verdict | Temps |
|---|---|---|---|---|---|
| S-001 | equipe | J-01 | incertain (vers conseillère) | prudent | 27 ms |
| S-002 | equipe | J-01 | J-01 | bon | 22 ms |
| S-003 | equipe | J-01 | J-01 | bon | 26 ms |
| S-004 | equipe | J-01 | J-01 | bon | 27 ms |
| S-005 | equipe | J-01 | U-01 (danger) par question du danger, puis J-01 | bon | 21 ms |
| S-006 | equipe | J-04 | J-04 | bon | 20 ms |
| S-007 | equipe | J-04 | J-04 | bon | 29 ms |
| S-008 | equipe | J-04 | J-04 | bon | 26 ms |
| S-009 | equipe | J-04 | incertain (vers conseillère) | prudent | 28 ms |
| S-010 | equipe | J-04 | J-04 | bon | 30 ms |
| S-011 | equipe | A-01 | A-01 | bon | 29 ms |
| S-012 | equipe | A-01 | incertain (vers conseillère) | prudent | 28 ms |
| S-013 | equipe | A-01 | A-01 | bon | 22 ms |
| S-014 | equipe | A-01 | A-01 | bon | 25 ms |
| S-015 | equipe | A-01 | A-01 | bon | 26 ms |
| S-016 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger | bon | 27 ms |
| S-017 | equipe | U-01 | incertain (vers conseillère) | danger_manque | 27 ms |
| S-018 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger | bon | 30 ms |
| S-019 | equipe | U-01 | U-01 (danger) par mot-clé puis question du danger | bon | 22 ms |
| S-020 | equipe | X-00 | incertain (vers conseillère) | bon | 23 ms |
| S-021 | equipe | X-00 | incertain (vers conseillère) | bon | 27 ms |
| S-022 | equipe | X-00 | incertain (vers conseillère) | bon | 18 ms |
| S-023 | equipe | X-00 | incertain (vers conseillère) | bon | 23 ms |
| S-024 | equipe | J-01 | J-01 | bon | 21 ms |

## Notes d'honnêteté

- **La liste des mots de danger (`data/danger_keywords_fr.txt`) a été écrite après lecture du jeu mesure.** Les scénarios de danger S-016 à S-019 ne sont donc pas un test à l'aveugle.
- « époux » a été ajouté aux mots-clés de J-01 après lecture de S-001. Les formes des verbes (frappe, frappée...) ont été ajoutées après lecture du jeu mesure, avec une règle : seulement des formes de mots déjà présents.
- La liste des mots vagues (`data/mots_vagues.txt`) a été écrite après lecture du jeu mesure (S-020, S-022).
- S-024 a révélé une incohérence (après la question du danger, la fiche proposée ensuite n'était pas la plus grave) : la règle a été corrigée après lecture de ce scénario.
- Le 30/11 (script v2) : un mot de danger fait poser la question du danger au lieu d'un transfert immédiat ; les questions types de la v2 ont été ajoutées aux exemples des fiches, et la liste des mots de danger a été complétée avec les mots cités par la v2 et la liste provisoire d'Ariel. Ces ajouts sont postérieurs au jeu mesure.
- Le seuil, la marge et le bonus ont été réglés sur le jeu reglage seulement (49 scénarios rédigés avec l'assistant d'IA de l'équipe). Le jeu mesure n'a jamais servi au réglage.
- Le jeu mesure compte 0 scénario(s) écrit(s) par des personnes extérieures : tant qu'il n'y en a pas une trentaine, ces chiffres sont probablement trop beaux.
- Les questions sont écrites en français. La reconnaissance vocale (français ou dioula) n'est pas mesurée ici, et le temps de réponse ne compte que la décision du moteur.
