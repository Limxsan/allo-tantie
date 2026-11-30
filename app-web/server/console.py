"""Diffusion des transferts vers la console de l'écoutante (Server-Sent Events).

Rien n'est conservé : un transfert est envoyé aux consoles connectées, puis oublié.
Le message ne contient jamais de numéro de téléphone ni d'audio.
"""
import asyncio
import json

# Chaque console connectée : sa file, et la boucle asyncio qui la lit.
_subscribers: dict[asyncio.Queue, asyncio.AbstractEventLoop | None] = {}


def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=50)
    try:
        boucle = asyncio.get_running_loop()
    except RuntimeError:   # hors d'une boucle (tests)
        boucle = None
    _subscribers[q] = boucle
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subscribers.pop(q, None)


def _deposer(q: asyncio.Queue, data: str) -> None:
    try:
        q.put_nowait(data)
    except asyncio.QueueFull:
        pass


def publish(transfer: dict) -> int:
    """Envoie un transfert à toutes les consoles connectées. Renvoie le nombre de consoles touchées.

    Les routes de l'appel tournent dans d'autres fils que la console : on passe par
    call_soon_threadsafe pour réveiller la console tout de suite (sinon, seulement au ping suivant).
    """
    data = json.dumps(transfer, ensure_ascii=False)
    for q, boucle in list(_subscribers.items()):
        if boucle is None:
            _deposer(q, data)
        else:
            boucle.call_soon_threadsafe(_deposer, q, data)
    return len(_subscribers)
