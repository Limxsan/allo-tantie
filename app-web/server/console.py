"""Diffusion des transferts vers la console de l'écoutante (Server-Sent Events).

Rien n'est conservé : un transfert est envoyé aux consoles connectées, puis oublié.
Le message ne contient jamais de numéro de téléphone ni d'audio.
"""
import asyncio
import json

_subscribers: set[asyncio.Queue] = set()


def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=50)
    _subscribers.add(q)
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subscribers.discard(q)


def publish(transfer: dict) -> int:
    """Envoie un transfert à toutes les consoles connectées. Renvoie le nombre de consoles touchées."""
    data = json.dumps(transfer, ensure_ascii=False)
    for q in list(_subscribers):
        try:
            q.put_nowait(data)
        except asyncio.QueueFull:
            pass
    return len(_subscribers)
