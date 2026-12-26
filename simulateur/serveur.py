"""Étape 3 : interface en direct.   python -m simulateur.serveur   puis http://localhost:8000"""
import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .moteur import PAS, Moteur

CADENCE = 0.1    # une image envoyée au plus toutes les 100 ms
WEB = Path(__file__).resolve().parent.parent / "web"


class Regie:
    """Une seule boucle pilote SUMO : les commandes y passent entre deux pas, jamais en parallèle."""

    def __init__(self):
        self.moteur = Moteur(graine=int(os.environ.get("GRAINE", 42)))
        self.carte = self.moteur.carte()
        self.clients, self.commandes = set(), asyncio.Queue()
        self.vitesse, self.pause = 1, False

    async def boucle(self):
        retard, precedent, forcer = 0.0, time.perf_counter(), True
        mesure_t, mesure_reel, reelle = 0.0, precedent, 0.0
        while True:
            while not self.commandes.empty():
                await self.executer(*self.commandes.get_nowait())
                forcer = True
            maintenant = time.perf_counter()
            if not self.pause:
                retard += (maintenant - precedent) * self.vitesse
            precedent = maintenant
            pas = 0
            while retard >= PAS and time.perf_counter() - maintenant < 0.25:
                self.moteur.avancer()
                retard -= PAS
                pas += 1
            retard = min(retard, PAS * 2)     # machine trop lente : on ralentit, on ne s'emballe pas
            if self.moteur.temps < mesure_t:  # la simulation a été relancée
                mesure_t, mesure_reel = 0.0, maintenant
            if maintenant - mesure_reel >= 1:
                reelle = (self.moteur.temps - mesure_t) / (maintenant - mesure_reel)
                mesure_t, mesure_reel = self.moteur.temps, maintenant
            if (pas or forcer) and self.clients:
                image = self.moteur.image()
                image.update(vitesse=self.vitesse, reelle=round(reelle, 1), pause=self.pause)
                await self.diffuser(image)
                forcer = False
            await asyncio.sleep(max(0.005, CADENCE - (time.perf_counter() - maintenant)))

    async def diffuser(self, message):
        texte = json.dumps(message, separators=(",", ":"))
        for ws in list(self.clients):
            try:
                await asyncio.wait_for(ws.send_text(texte), 1)
            except Exception:
                self.clients.discard(ws)

    async def executer(self, ws, c):
        action = c.get("action")
        try:
            if action == "accident":
                a = self.moteur.provoquer_accident(float(c["lon"]), float(c["lat"]),
                                                   duree=min(3600, max(60, float(c.get("duree", 600)))),
                                                   toutes_voies=bool(c.get("toutes_voies")))
                texte = f"Accident demandé : {a['nom']}" if a else "Aucune rue à moins de 60 m de ce point"
                await ws.send_json({"type": "message", "texte": texte})
            elif action == "degager":
                self.moteur.degager()
            elif action == "capteur":
                self.moteur.basculer_capteur(str(c["rue"]))
            elif action == "demande":
                self.moteur.regler_demande(c["facteur"])
            elif action == "vitesse":
                self.vitesse = min(20, max(1, int(c["valeur"])))
            elif action == "pause":
                self.pause = not self.pause
            elif action == "relancer":
                self.moteur.demarrer()
        except (KeyError, TypeError, ValueError) as e:
            print("Commande ignorée :", c, repr(e))
        except WebSocketDisconnect:
            self.clients.discard(ws)


@asynccontextmanager
async def vie(app):
    app.state.regie = Regie()
    tache = asyncio.create_task(app.state.regie.boucle())
    tache.add_done_callback(lambda t: None if t.cancelled() or not t.exception()
                            else print("ARRÊT DE LA SIMULATION :", repr(t.exception())))
    yield
    tache.cancel()
    app.state.regie.moteur.arreter()


app = FastAPI(title="Trafic urbain", lifespan=vie)


@app.get("/api/carte")
async def carte():
    return JSONResponse(app.state.regie.carte)


@app.websocket("/ws")
async def ws(socket: WebSocket):
    await socket.accept()
    regie = app.state.regie
    regie.clients.add(socket)
    try:
        while True:
            commande = await socket.receive_json()
            if isinstance(commande, dict):
                await regie.commandes.put((socket, commande))
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        regie.clients.discard(socket)


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8000)), log_level="warning",
                ws_ping_interval=None)
