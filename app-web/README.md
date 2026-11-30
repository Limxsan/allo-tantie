# Allô Tantie — prototype (Hackathon Tech4Her 2026, défi 2)

Assistant vocal d'information et d'orientation sur les VBG. **Démo sur simulateur d'appel web** : la ligne téléphonique réelle est prévue avec les opérateurs. Transfert vers le 1308 **simulé**. Données fictives uniquement.

## Lancer le prototype (Windows, PowerShell)

```powershell
cd $HOME\Desktop\allo-tantie
..\allo-tantie-setup\.venv\Scripts\Activate.ps1     # environnement installé le 29/11
pip install httpx                                    # une seule fois (tests)
copy .env.example .env                               # une seule fois, puis éditer .env
python -m pytest -q                                  # les tests doivent tous passer
uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Puis ouvrir **http://127.0.0.1:8000** dans le navigateur.

## Ce qui est réel, simulé, prévu (30/11, 13h)

| Fonction | Statut |
| --- | --- |
| Parcours au clavier : vérification neutre, langues, touches 9 et 0, âge, fiches, résumé avec accord | RÉEL |
| Voix française | Provisoire (Piper), remplacée par la voix de Sakina, mêmes noms de fichiers |
| Audios dioula et baoulé | À enregistrer (repli sur le français, signalé à l'écran) |
| Reconnaissance vocale | À partir de 14h |
| Transfert 1308 | SIMULÉ (console de l'équipe) |
| Fiches | DÉMONSTRATION, non relues par un juriste |

## Structure

```
server/        FastAPI : parcours d'appel (calls.py), contenus (content.py), console (console.py)
web/simulator/ simulateur : téléphone à touches + panneau du jury
data/          messages (prompts_fr.yaml) et fiches (fiches/*.yaml)
audio/<langue>/<CODE>.wav|mp3   un fichier par message ou fiche
scripts/       make_prompts.py : audios provisoires Piper
tests/         pytest
```
