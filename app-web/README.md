# Allô Tantie — prototype (Hackathon Tech4Her 2026, défi 2)

Assistant vocal d'information et d'orientation sur les VBG. **Démo sur simulateur d'appel web** : la ligne téléphonique réelle est prévue avec les opérateurs. Transfert vers le 1308 **simulé**. Données fictives uniquement.

## Lancer le prototype

Voir le `README.md` à la racine du dépôt : avec Docker (recommandé, sans internet) ou sans Docker (secours).
Puis ouvrir **http://localhost:8000** dans le navigateur.

## Ce qui est réel, simulé, prévu (30/11, 13h)

| Fonction | Statut |
| --- | --- |
| Parcours au clavier : vérification neutre, langues, touches 9 et 0, âge, fiches, résumé avec accord | RÉEL |
| Voix française | Provisoire (Piper), remplacée par la voix de Sakina, mêmes noms de fichiers |
| Audios dioula et baoulé | À enregistrer (repli sur le français, signalé à l'écran) |
| Reconnaissance vocale (français) | RÉEL dans Docker (Whisper) ; hors Docker, bloquée par la protection de Windows sur le portable de l'équipe : champ texte et touches |
| Transfert 1308 | SIMULÉ (console de l'équipe) |
| Fiches | DÉMONSTRATION, non relues par un juriste |

## Structure

```
server/        FastAPI : parcours d'appel (calls.py), contenus (content.py), console (console.py)
web/simulator/ simulateur : téléphone à touches + panneau du jury
(textes)       messages et fiches : données du moteur, IA/data (version 2 du script)
audio/<langue>/<CODE>.wav|mp3   un fichier par message ou fiche
scripts/       make_prompts.py : audios provisoires Piper
tests/         pytest
```
