"""Anbindung an Sprachmodelle mit einheitlicher Schnittstelle.

Jedes Modell hat `name`, Preise je Million Tokens und `json(system, nutzer, schema)`. Die Antwort
muss zu einem JSON-Schema passen (structured output), damit sie sich sicher auslesen lässt.
Bisher gibt es nur das lokale Modell über Ollama; ein Cloud-Modell kommt als zweite Klasse mit
derselben Schnittstelle dazu.
"""

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass
class Antwort:
    daten: dict
    tokens_ein: int
    tokens_aus: int
    zeit_s: float
    kosten_usd: float


class Ollama:
    """Lokales Modell über den Ollama-Server (vorher `ollama serve` starten)."""

    preis_ein = preis_aus = 0.0   # USD je Million Tokens: lokal kostenlos (nur Strom und Zeit)

    def __init__(self, modell: str = "gemma3:4b", url: str = "http://localhost:11434"):
        self.modell, self.url = modell, url
        self.name = modell

    def json(self, system: str, nutzer: str, schema: dict) -> Antwort:
        anfrage = {
            "model": self.modell,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": nutzer}],
            "format": schema,
            "stream": False,
            "keep_alive": "30m",
            "options": {"temperature": 0, "seed": 0, "num_ctx": 4096},
        }
        start = time.perf_counter()
        for versuch in range(3):
            try:
                antwort = self._post("/api/chat", anfrage)
                break
            except (urllib.error.URLError, ConnectionError):
                # Stürzt der Modellprozess ab (z. B. Speicher voll), startet Ollama ihn beim nächsten Aufruf neu
                if versuch == 2:
                    raise
                time.sleep(10)
        ein, aus = antwort.get("prompt_eval_count", 0), antwort.get("eval_count", 0)
        return Antwort(daten=json.loads(antwort["message"]["content"]), tokens_ein=ein, tokens_aus=aus,
                       zeit_s=time.perf_counter() - start,
                       kosten_usd=(ein * self.preis_ein + aus * self.preis_aus) / 1e6)

    def entladen(self) -> None:
        """Modell aus dem Speicher nehmen. Der Modellprozess legt je Anfrage einen Prompt-Zwischen-
        speicher an (bis 8 GB), WSL hat aber nur rund 7,6 GB; regelmäßiges Entladen leert ihn."""
        self._post("/api/generate", {"model": self.modell, "keep_alive": 0})

    def _post(self, pfad: str, daten: dict) -> dict:
        req = urllib.request.Request(f"{self.url}{pfad}", data=json.dumps(daten).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.load(r)
