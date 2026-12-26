"""Étape 2 : le moteur. Il fait avancer SUMO et sépare strictement deux sorties :

  verite.jsonl        ce qui se passe VRAIMENT (sert uniquement à évaluer)
  observations.jsonl  ce que les capteurs VOIENT (bruit, pannes, retards) : seule entrée du futur modèle
"""
import heapq
import json
import math
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import sumolib

try:                      # libsumo : SUMO dans le même processus, bien plus rapide
    import libsumo as traci
except ImportError:       # repli : SUMO dans un processus séparé
    import traci
from libsumo import constants as tc

RACINE = Path(__file__).resolve().parent.parent
VILLE = RACINE / "data" / "ville"
SORTIES = RACINE / "data" / "executions"
PAS = 0.5       # secondes simulées par pas
MINUTE = 60     # période d'agrégation


class Moteur:
    def __init__(self, graine=42, enregistrer=True, taux_perte=0.02, bruit_kmh=2.0):
        reseau = VILLE / "ville.net.xml"
        if not reseau.exists():
            raise SystemExit("Ville absente. Lance d'abord : python -m simulateur.construire_ville")
        self.graine, self.enregistrer = graine, enregistrer
        self.taux_perte, self.bruit_kmh = taux_perte, bruit_kmh
        self.net = sumolib.net.readNet(str(reseau))
        self.proj = self.net.getGeoProj()
        self.decalage = self.net.getLocationOffset()
        self.rues = [e for e in self.net.getEdges() if e.allows("passenger")]
        self.index_rue = {e.getID(): i for i, e in enumerate(self.rues)}
        self.limites = np.array([e.getSpeed() for e in self.rues])
        self.actif = False
        self.demarrer()

    # ---------- cycle de vie ----------
    def demarrer(self):
        self.arreter()
        traci.start([
            sumolib.checkBinary("sumo"), "-n", str(VILLE / "ville.net.xml"),
            "-r", str(VILLE / "trajets.rou.xml"),
            "-a", f"{VILLE / 'accident.add.xml'},{VILLE / 'capteurs.add.xml'}",
            "--step-length", str(PAS), "--seed", str(self.graine),
            # la moitié des conducteurs a un GPS et contourne les bouchons
            "--device.rerouting.probability", "0.5", "--device.rerouting.period", "60",
            # un véhicule coincé 10 min est déplacé par SUMO : on COMPTE ces cas
            "--time-to-teleport", "600", "--ignore-junction-blocker", "20",
            "--no-step-log", "--no-warnings", "--duration-log.disable",
        ])
        self.actif = True
        self.temps, self.nb_teleports, self.nb_obs, self.demande = 0.0, 0, 0, 1.0
        self.alea = random.Random(self.graine)       # hasard des capteurs, distinct de celui de SUMO
        self.accidents, self.compteur = {}, 0
        self.en_panne = set()
        self.file_attente, self.ordre = [], 0        # observations pas encore "arrivées"
        self.derniere_obs = {}
        self.stations = defaultdict(list)
        for b in traci.inductionloop.getIDList():
            if b.startswith("capteur|"):             # les feux adaptatifs ont aussi leurs boucles, à ignorer
                self.stations[b.split("|", 1)[1].rsplit("_", 1)[0]].append(b)
        self.position_station = {}
        for rue, boucles in self.stations.items():
            x, y = sumolib.geomhelper.positionAtShapeOffset(
                self.net.getLane(boucles[0].split("|", 1)[1]).getShape(), traci.inductionloop.getPosition(boucles[0]))
            self.position_station[rue] = [round(v, 6) for v in self.net.convertXY2LonLat(x, y)]
        self.feux = {}
        for f in traci.trafficlight.getIDList():
            for i, liens in enumerate(traci.trafficlight.getControlledLinks(f)):
                if liens:
                    voie = liens[0][0]
                    x, y = self.net.getLane(voie).getShape()[-1]
                    lon, lat = self.net.convertXY2LonLat(x, y)
                    self.feux.setdefault(f, []).append((i, round(lon, 6), round(lat, 6)))
        n = len(self.rues)
        self.somme_v, self.somme_n = np.zeros(n), np.zeros(n)
        self.instant_v, self.instant_n = np.zeros(n), np.zeros(n)
        self.vehicules = {}
        self.dossier = None
        if self.enregistrer:
            self.dossier = SORTIES / f"{datetime.now():%Y%m%d-%H%M%S-%f}-graine{self.graine}"
            self.dossier.mkdir(parents=True)
            self.f_obs = open(self.dossier / "observations.jsonl", "w", encoding="utf-8")
            self.f_verite = open(self.dossier / "verite.jsonl", "w", encoding="utf-8")
            self.f_evt = open(self.dossier / "evenements.jsonl", "w", encoding="utf-8")
            self.journal("demarrage", graine=self.graine)

    def arreter(self):
        if self.actif:
            traci.close()
            self.actif = False
            if self.dossier:
                for f in (self.f_obs, self.f_verite, self.f_evt):
                    f.close()

    def journal(self, type_, **infos):
        if self.dossier:
            self.f_evt.write(json.dumps({"t": self.temps, "type": type_, **infos}) + "\n")
            self.f_evt.flush()

    # ---------- avancement ----------
    def avancer(self):
        traci.simulationStep()
        self.temps = traci.simulation.getTime()
        self.nb_teleports += traci.simulation.getStartingTeleportNumber()
        for v in traci.simulation.getDepartedIDList():
            traci.vehicle.subscribe(v, [tc.VAR_POSITION, tc.VAR_ANGLE, tc.VAR_SPEED,
                                        tc.VAR_ROAD_ID, tc.VAR_TYPE])
        self.vehicules = traci.vehicle.getAllSubscriptionResults()
        self._mettre_a_jour_accidents()
        if self.temps % 1 == 0:
            self._mesurer_verite()
        if self.temps % MINUTE == 0:
            self._lire_capteurs()
            self._ecrire_verite()
        self._livrer_observations()

    def _mesurer_verite(self):
        v, n = np.zeros(len(self.rues)), np.zeros(len(self.rues))
        for vid, d in self.vehicules.items():
            i = self.index_rue.get(d[tc.VAR_ROAD_ID])
            if i is not None and vid not in self.accidents:
                v[i] += max(0.0, d[tc.VAR_SPEED])
                n[i] += 1
        self.instant_v, self.instant_n = v, n
        self.somme_v += v
        self.somme_n += n

    def _ecrire_verite(self):
        if self.dossier:
            for i in np.nonzero(self.somme_n)[0]:
                self.f_verite.write(json.dumps({
                    "fin_periode": self.temps, "rue": self.rues[i].getID(),
                    "vitesse_kmh": round(self.somme_v[i] / self.somme_n[i] * 3.6, 2),
                    "vehicules_moyens": round(self.somme_n[i] / MINUTE, 2)}) + "\n")
        self.somme_v[:] = 0
        self.somme_n[:] = 0

    def _lire_capteurs(self):
        r = self.alea
        for rue, boucles in self.stations.items():
            # tirages faits dans tous les cas : une panne ne décale pas le hasard des autres capteurs
            perdu, bruit = r.random() < self.taux_perte, r.gauss(0, self.bruit_kmh)
            retard = min(300.0, r.expovariate(1 / 4)) + (r.uniform(30, 180) if r.random() < 0.03 else 0)
            graine_comptage = r.random()
            if rue in self.en_panne or perdu:
                continue
            nb = [traci.inductionloop.getLastIntervalVehicleNumber(b) for b in boucles]
            vit = [traci.inductionloop.getLastIntervalMeanSpeed(b) for b in boucles]
            occ = [traci.inductionloop.getLastIntervalOccupancy(b) for b in boucles]
            total = sum(nb)
            vitesse = None        # aucun passage : la vitesse est inconnue, pas nulle
            if total:
                vitesse = sum(n * v for n, v in zip(nb, vit) if v >= 0) / total * 3.6
                vitesse = round(max(0.0, vitesse + bruit), 1)
            rc = random.Random(graine_comptage)
            vus = sum(rc.random() < 0.97 for _ in range(total))   # 3 % des passages ratés
            obs = {"capteur": rue, "heure_mesure": self.temps,
                   "heure_arrivee": round(self.temps + retard, 1),
                   "vehicules": vus, "vitesse_kmh": vitesse,
                   "occupation_pct": round(sum(occ) / len(occ), 1)}
            self.ordre += 1
            heapq.heappush(self.file_attente, (obs["heure_arrivee"], self.ordre, obs))

    def _livrer_observations(self):
        """Les mesures sortent dans leur ordre d'ARRIVÉE. C'est ici que Kafka sera branché."""
        while self.file_attente and self.file_attente[0][0] <= self.temps:
            obs = heapq.heappop(self.file_attente)[2]
            self.nb_obs += 1
            ancienne = self.derniere_obs.get(obs["capteur"])
            if not ancienne or ancienne["heure_mesure"] < obs["heure_mesure"]:
                self.derniere_obs[obs["capteur"]] = obs
            if self.dossier:
                self.f_obs.write(json.dumps(obs) + "\n")

    # ---------- interventions ----------
    def provoquer_accident(self, lon, lat, duree=600, toutes_voies=False):
        """Immobilise un véhicule au point cliqué. SUMO se charge des conséquences."""
        x, y = self.net.convertLonLat2XY(lon, lat)
        proches = [(d, v) for v, d in self.net.getNeighboringLanes(x, y, 60)
                   if v.allows("passenger") and v.getLength() > 15]
        if not proches:
            return None
        voie = min(proches, key=lambda c: c[0])[1]
        rue = voie.getEdge()
        pos = sumolib.geomhelper.polygonOffsetWithMinimumDistanceToPoint((x, y), voie.getShape())
        voies = [v for v in rue.getLanes() if v.allows("passenger")] if toutes_voies else [voie]
        self.compteur += 1
        groupe = f"accident{self.compteur}"
        traci.route.add(f"r_{groupe}", [rue.getID()])
        for v in voies:
            p = min(max(pos, 6.0), v.getLength() - 3)
            vid = self._immobiliser_voisin(v, p)       # cas courant : un véhicule présent tombe en panne
            capture = vid is not None
            if not capture:                            # rue vide : on y insère un véhicule accidenté
                vid = f"{groupe}_{v.getIndex()}"
                traci.vehicle.add(vid, f"r_{groupe}", typeID="accident", departLane=str(v.getIndex()),
                                  departPos=f"{p:.2f}", departSpeed="0")
                traci.vehicle.setStop(vid, rue.getID(), pos=p + 1, laneIndex=v.getIndex(), duration=1e6)
            px, py = sumolib.geomhelper.positionAtShapeOffset(v.getShape(), p)
            lo, la = self.net.convertXY2LonLat(px, py)
            self.accidents[vid] = {"groupe": groupe, "rue": rue.getID(), "nom": rue.getName() or "rue sans nom",
                                   "lon": lo, "lat": la, "duree": duree, "debut": None,
                                   "capture": capture, "voie": v, "pos": p, "demande": self.temps}
        self.journal("accident_demande", groupe=groupe, rue=rue.getID(), position_m=round(pos, 1),
                     voies=len(voies), duree_s=duree)
        return self.accidents[vid]

    def _immobiliser_voisin(self, voie, pos, rayon=30):
        candidats = []
        for vid in traci.lane.getLastStepVehicleIDs(voie.getID()):
            if vid in self.accidents:
                continue
            p, v = traci.vehicle.getLanePosition(vid), traci.vehicle.getSpeed(vid)
            arret = p + v * v / 6 + v + 1              # distance nécessaire pour s'arrêter
            if abs(arret - pos) <= rayon and arret < voie.getLength():
                candidats.append((abs(arret - pos), vid, arret))
        for _, vid, arret in sorted(candidats):
            try:
                traci.vehicle.setStop(vid, voie.getEdge().getID(), pos=arret,
                                      laneIndex=voie.getIndex(), duration=1e6)
                return vid
            except traci.TraCIException:               # il a déjà prévu de changer de voie, etc.
                continue
        return None

    def _mettre_a_jour_accidents(self):
        for vid, a in list(self.accidents.items()):
            present = vid in self.vehicules
            if a["debut"] is None:
                if present and traci.vehicle.isStopped(vid):
                    a["debut"] = self.temps
                    x, y = self.vehicules[vid][tc.VAR_POSITION]
                    a["lon"], a["lat"] = self.net.convertXY2LonLat(x, y)
                    self.journal("accident_effectif", groupe=a["groupe"], rue=a["rue"])
                elif not present and a["capture"]:     # le véhicule visé a quitté la ville
                    del self.accidents[vid]
                elif not present and self.temps - a["demande"] > 2:
                    # SUMO n'insère que si la place est libre : dans une file, on immobilise un voisin
                    voisin = self._immobiliser_voisin(a["voie"], a["pos"])
                    if voisin:
                        traci.vehicle.remove(vid)
                        self.accidents[voisin] = {**self.accidents.pop(vid), "capture": True}
            elif self.temps - a["debut"] >= a["duree"]:
                self._liberer(vid)

    def _liberer(self, vid):
        a = self.accidents.pop(vid)
        if not a["capture"]:
            traci.vehicle.remove(vid)
            self.vehicules = {k: v for k, v in self.vehicules.items() if k != vid}
        elif vid in self.vehicules:                    # il reprend sa route
            if traci.vehicle.isStopped(vid):
                traci.vehicle.resume(vid)
            else:
                traci.vehicle.replaceStop(vid, 0, "")
        self.journal("accident_fini", groupe=a["groupe"], rue=a["rue"])

    def degager(self):
        for vid in list(self.accidents):
            self._liberer(vid)

    def basculer_capteur(self, rue):
        if rue in self.stations:
            self.en_panne ^= {rue}
            self.journal("capteur_panne" if rue in self.en_panne else "capteur_repare", rue=rue)

    def regler_demande(self, facteur):
        self.demande = min(3.0, max(0.0, float(facteur)))
        traci.simulation.setScale(self.demande)
        self.journal("demande", facteur=self.demande)

    # ---------- vues pour l'interface ----------
    def carte(self):
        def geo(forme):
            return [[round(c, 6) for c in self.net.convertXY2LonLat(x, y)] for x, y in forme]
        bat = VILLE / "batiments.json"
        return {
            "rues": [{"id": e.getID(), "nom": e.getName(), "chemin": geo(e.getShape()),
                      "voies": e.getLaneNumber(), "limite": round(e.getSpeed() * 3.6)} for e in self.rues],
            "carrefours": [geo(c.getShape()) for c in self.net.getNodes() if len(c.getShape()) >= 3],
            "capteurs": [{"rue": r, "p": p} for r, p in self.position_station.items()],
            "batiments": json.loads(bat.read_text()) if bat.exists() else [],
        }

    def statistiques(self):
        total = self.instant_n.sum()
        return {"vehicules": len(self.vehicules),
                "vitesse": round(float(self.instant_v.sum() / total * 3.6), 1) if total else 0,
                "arretes": sum(d[tc.VAR_SPEED] < 0.1 for d in self.vehicules.values()),
                "observations": self.nb_obs, "teleports": self.nb_teleports, "demande": self.demande}

    def image(self):
        """Instantané envoyé au navigateur."""
        ids = list(self.vehicules)
        voitures = []
        if ids:
            xy = np.array([self.vehicules[i][tc.VAR_POSITION] for i in ids]) - self.decalage
            lon, lat = self.proj(xy[:, 0], xy[:, 1], inverse=True)
            for i, lo, la in zip(ids, lon, lat):
                d = self.vehicules[i]
                if math.isfinite(lo) and math.isfinite(la):
                    voitures.append([i, round(lo, 6), round(la, 6), round(d[tc.VAR_ANGLE]),
                                     round(max(0, d[tc.VAR_SPEED]) * 3.6),
                                     "accident" if i in self.accidents else d[tc.VAR_TYPE]])
        n = self.instant_n
        fluidite = np.full(len(n), -1.0)
        m = n > 0
        fluidite[m] = np.clip(self.instant_v[m] / n[m] / self.limites[m], 0, 1)
        feux = [[lon, lat, etat[i]] for f, liens in self.feux.items()
                for etat in [traci.trafficlight.getRedYellowGreenState(f)] for i, lon, lat in liens]
        return {
            "type": "image", "t": self.temps, "voitures": voitures,
            "fluidite": [round(float(x), 2) for x in fluidite], "feux": feux,
            "accidents": [{k: a[k] for k in ("lon", "lat", "nom", "duree", "debut")} for a in self.accidents.values()],
            "capteurs": {r: (o["vitesse_kmh"], o["vehicules"], o["heure_mesure"]) for r, o in self.derniere_obs.items()},
            "en_panne": sorted(self.en_panne),
            "stats": self.statistiques(),
        }
