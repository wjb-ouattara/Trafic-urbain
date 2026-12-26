"""Étape 1 : transformer un quartier OpenStreetMap en ville simulable par SUMO.

Exemples
    python -m simulateur.construire_ville
    python -m simulateur.construire_ville --bbox 33.578,-7.642,33.594,-7.622
    python -m simulateur.construire_ville --osm mon_export.osm
"""
import argparse
import json
import subprocess
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import sumo
import sumolib

RACINE = Path(__file__).resolve().parent.parent
VILLE = RACINE / "data" / "ville"
SUMO = Path(sumo.SUMO_HOME)

# sud, ouest, nord, est : environ 1,8 km de côté, Casablanca (secteur Twin Center / Maârif)
BBOX_DEFAUT = "33.578,-7.642,33.594,-7.622"
ROUTES = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street"
SERVEURS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

TYPES = """<additional>
  <vTypeDistribution id="mix">
    <vType id="voiture" vClass="passenger" probability="0.78" sigma="0.5" speedFactor="normc(1.0,0.1,0.6,1.4)"/>
    <vType id="utilitaire" vClass="delivery" probability="0.12" length="6" sigma="0.5"/>
    <vType id="moto" vClass="motorcycle" probability="0.07" sigma="0.6"/>
    <vType id="camion" vClass="truck" probability="0.03" length="8" sigma="0.4"/>
  </vTypeDistribution>
</additional>
"""

ACCIDENT = """<additional>
  <vType id="accident" vClass="passenger" length="5" color="1,0,0">
    <param key="has.rerouting.device" value="false"/>
  </vType>
</additional>
"""


def lancer(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"Échec de {Path(str(cmd[0])).name} :\n{r.stderr[-2000:]}")


def telecharger(bbox, cible):
    requete = f"""[out:xml][timeout:120];
(way[highway~"^({ROUTES})(_link)?$"]({bbox});
 way[building]({bbox}););
(._;>;);
out body;"""
    corps = urllib.parse.urlencode({"data": requete}).encode()
    for url in SERVEURS:
        try:
            print("Téléchargement OpenStreetMap :", url)
            req = urllib.request.Request(url, corps, {"User-Agent": "trafic-urbain-etudiant/0.1"})
            with urllib.request.urlopen(req, timeout=180) as r:
                contenu = r.read()
            if b"<way" not in contenu:
                raise ValueError("réponse sans aucune route")
            cible.write_bytes(contenu)
            return
        except Exception as e:  # serveur saturé, coupure réseau...
            print("  échec :", e)
    sys.exit("OpenStreetMap injoignable. Réessaie plus tard, ou exporte la zone depuis "
             "openstreetmap.org (bouton Exporter) et utilise --osm fichier.osm")


def nombre(texte):
    try:
        return float(str(texte).replace(",", ".").split()[0])
    except (ValueError, IndexError):
        return None


def extraire_batiments(osm, cible):
    """Empreintes des bâtiments + hauteur (3 m par étage, 9 m si OSM ne dit rien)."""
    noeuds, batiments = {}, []
    for _, el in ET.iterparse(osm):
        if el.tag == "node":
            noeuds[el.get("id")] = [round(float(el.get("lon")), 6), round(float(el.get("lat")), 6)]
            el.clear()
        elif el.tag == "way":
            tags = {t.get("k"): t.get("v") for t in el.iter("tag")}
            if "building" in tags:
                contour = [noeuds[n.get("ref")] for n in el.iter("nd") if n.get("ref") in noeuds]
                if len(contour) >= 4:
                    niveaux = nombre(tags.get("building:levels"))
                    h = nombre(tags.get("height")) or (niveaux * 3 if niveaux else 9)
                    batiments.append({"p": contour, "h": h})
            el.clear()
    cible.write_text(json.dumps(batiments))
    return len(batiments)


def placer_capteurs(net, cible, couverture, graine):
    """Boucles de comptage sur une PARTIE des rues : une vraie ville n'est jamais couverte à 100 %."""
    import random
    rng = random.Random(graine)
    rues = [e for e in net.getEdges() if e.getLength() >= 60 and e.allows("passenger")]
    choisies = rng.sample(rues, max(1, round(len(rues) * couverture)))
    lignes = ["<additional>"]
    for e in choisies:
        for voie in e.getLanes():
            if voie.allows("passenger"):
                lignes.append(f'  <inductionLoop id="capteur|{voie.getID()}" lane="{voie.getID()}" '
                              f'pos="{voie.getLength() * 0.6:.1f}" period="60" file="NUL"/>')
    lignes.append("</additional>")
    cible.write_text("\n".join(lignes))
    return len(choisies)


def part_arretee(minutes=60):
    """Pire part de véhicules immobiles, en moyenne sur 10 min, pendant une heure sans accident."""
    from .moteur import PAS, Moteur
    m, pire, somme = Moteur(enregistrer=False), 0.0, []
    for pas in range(int(minutes * 60 / PAS)):
        m.avancer()
        if pas % 60 == 0 and m.vehicules:
            s = m.statistiques()
            somme.append(s["arretes"] / max(1, s["vehicules"]))
        if pas % int(600 / PAS) == int(600 / PAS) - 1:
            pire, somme = max(pire, sum(somme) / max(1, len(somme))), []
            if pire > 0.4:      # inutile d'aller au bout, c'est saturé
                break
    m.arreter()
    return pire


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bbox", default=BBOX_DEFAUT, help="sud,ouest,nord,est")
    p.add_argument("--osm", type=Path, help="fichier .osm déjà téléchargé")
    p.add_argument("--debit", type=int, default=3000, help="véhicules par heure, réduit automatiquement si la ville sature")
    p.add_argument("--heures", type=float, default=4, help="durée de la demande générée")
    p.add_argument("--couverture", type=float, default=0.4, help="part des rues équipées d'un capteur")
    p.add_argument("--graine", type=int, default=42)
    a = p.parse_args()

    VILLE.mkdir(parents=True, exist_ok=True)
    osm = a.osm or VILLE / "zone.osm"
    if not a.osm:
        telecharger(a.bbox, osm)

    print("Construction du réseau routier")
    reseau = VILLE / "ville.net.xml"
    lancer([sumolib.checkBinary("netconvert"), "--osm-files", osm, "-o", reseau,
            "--type-files", SUMO / "data" / "typemap" / "osmNetconvert.typ.xml",
            "--keep-edges.by-vclass", "passenger", "--keep-edges.components", "1",
            "--geometry.remove", "--ramps.guess", "--junctions.join",
            "--tls.guess-signals", "--tls.discard-simple", "--tls.join",
            "--tls.default-type", "actuated", "--output.street-names"])
    net = sumolib.net.readNet(str(reseau))

    print("Placement des capteurs")
    nb_capteurs = placer_capteurs(net, VILLE / "capteurs.add.xml", a.couverture, a.graine)
    (VILLE / "types.add.xml").write_text(TYPES)
    (VILLE / "accident.add.xml").write_text(ACCIDENT)

    # Trop de demande bloquerait la ville sans aucun accident : on cherche le débit qu'elle supporte.
    debit = a.debit
    for essai in range(8):
        print(f"Trajets : essai à {debit} véhicules/h")
        lancer([sys.executable, SUMO / "tools" / "randomTrips.py", "-n", reseau,
                "-o", VILLE / "trajets.trips.xml", "-r", VILLE / "trajets.rou.xml",
                "-e", int(a.heures * 3600), "--insertion-rate", debit,
                "--fringe-factor", 5, "--min-distance", 300, "--seed", a.graine, "--validate",
                "--additional-files", VILLE / "types.add.xml",
                "--trip-attributes", 'type="mix" departLane="best" departSpeed="max"'])
        arretes = part_arretee()
        print(f"  {arretes:.0%} des véhicules à l'arrêt")
        if arretes < 0.25:
            break
        debit = round(debit * 0.8)
    else:
        print("  ATTENTION : la ville sature encore, relance avec un --debit plus faible")

    nb_bat = extraire_batiments(osm, VILLE / "batiments.json")
    print(f"\nVille prête : {len(net.getEdges())} tronçons, {len(net.getTrafficLights())} feux, "
          f"{nb_capteurs} rues équipées de capteurs, {nb_bat} bâtiments, "
          f"{debit} véhicules/h")


if __name__ == "__main__":
    main()
