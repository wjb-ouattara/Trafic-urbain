"""Génère un jeu de données sans interface, aussi vite que la machine le permet.

    python -m simulateur.generer --minutes 60 --graine 1
    python -m simulateur.generer --minutes 60 --graine 1 --accidents 3
"""
import argparse
import random
import time

import sumolib

from .moteur import Moteur, PAS


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--minutes", type=int, default=60)
    p.add_argument("--graine", type=int, default=42)
    p.add_argument("--accidents", type=int, default=0, help="nombre d'accidents placés au hasard")
    a = p.parse_args()

    m = Moteur(graine=a.graine)
    rng = random.Random(a.graine + 1000)
    longues = [e for e in m.rues if e.getLength() > 80]
    plan = []
    for _ in range(a.accidents):
        rue = rng.choice(longues)
        x, y = sumolib.geomhelper.positionAtShapeOffset(rue.getShape(), rue.getLength() / 2)
        plan.append((rng.uniform(0.15, 0.7) * a.minutes * 60, *m.net.convertXY2LonLat(x, y)))
    plan.sort()

    debut = time.time()
    for _ in range(int(a.minutes * 60 / PAS)):
        while plan and plan[0][0] <= m.temps:
            _, lon, lat = plan.pop(0)
            m.provoquer_accident(lon, lat, duree=900, toutes_voies=True)
        m.avancer()
    print(f"{a.minutes} min simulées en {time.time() - debut:.1f} s, {m.nb_obs} observations, "
          f"{len(m.vehicules)} véhicules présents, {m.nb_teleports} téléportations")
    print("Dossier :", m.dossier)
    m.arreter()


if __name__ == "__main__":
    main()
