#!/usr/bin/env python3
"""Restos depuis OpenStreetMap (API Overpass), sans clé.

Écrit data/restos.json : un resto par ligne (diffs git légers), format compact
pensé pour être chargé par le site à la demande.

Données © les contributeurs d'OpenStreetMap, licence ODbL.
"""
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "scripts" / "config.json").read_text(encoding="utf-8"))
OUT = ROOT / "data" / "restos.json"

CONF = CONFIG.get("restos", {})
ZONE = CONF.get("nom", "Paris")
# sud, ouest, nord, est — Paris intra-muros et la petite couronne proche
BBOX = CONF.get("bbox", [48.815, 2.224, 48.902, 2.470])

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
UA = "NosMoments/1.0 (site perso, mise a jour nocturne; github.com/imyy-lk/Nos-moments)"

CUISINES = {
    "french": "Français", "italian": "Italien", "japanese": "Japonais", "pizza": "Pizza", "italian_pizza": "Pizza",
    "asian": "Asiatique", "chinese": "Chinois", "vietnamese": "Vietnamien", "indian": "Indien", "thai": "Thaï",
    "korean": "Coréen", "sushi": "Sushi", "lebanese": "Libanais", "crepe": "Crêperie", "pancake": "Crêperie",
    "burger": "Burger", "regional": "Cuisine régionale", "african": "Africain", "turkish": "Turc",
    "mediterranean": "Méditerranéen", "seafood": "Fruits de mer", "fish": "Poisson", "ramen": "Ramen",
    "pasta": "Pâtes", "moroccan": "Marocain", "fine_dining": "Gastronomique", "kebab": "Kebab",
    "mexican": "Mexicain", "couscous": "Couscous", "greek": "Grec", "coffee_shop": "Café", "sandwich": "Sandwichs",
    "brasserie": "Brasserie", "portuguese": "Portugais", "noodle": "Nouilles", "tapas": "Tapas",
    "chicken": "Poulet", "salad": "Salades", "steak_house": "Grill", "bistro": "Bistrot", "peruvian": "Péruvien",
    "american": "Américain", "international": "International", "argentinian": "Argentin", "tibetan": "Tibétain",
    "barbecue": "Barbecue", "arab": "Arabe", "oriental": "Oriental", "spanish": "Espagnol", "brunch": "Brunch",
    "breakfast": "Petit-déjeuner", "vegan": "Vegan", "vegetarian": "Végétarien", "ethiopian": "Éthiopien",
    "senegalese": "Sénégalais", "israeli": "Israélien", "georgian": "Géorgien", "russian": "Russe",
    "polish": "Polonais", "cambodian": "Cambodgien", "laotian": "Laotien", "taiwanese": "Taïwanais",
    "poke": "Poké", "hawaiian": "Poké", "cantonese": "Cantonais", "sichuan": "Sichuanais", "dumpling": "Raviolis",
    "hot_pot": "Fondue asiatique", "savoyard": "Savoyard", "alsatian": "Alsacien", "basque": "Basque",
    "syrian": "Syrien", "iranian": "Iranien", "persian": "Iranien", "afghan": "Afghan", "pakistani": "Pakistanais",
    "sri_lankan": "Sri-lankais", "brazilian": "Brésilien", "colombian": "Colombien", "caribbean": "Antillais",
    "creole": "Créole", "tunisian": "Tunisien", "algerian": "Algérien", "ivorian": "Ivoirien", "malian": "Malien",
    "cameroonian": "Camerounais", "west_african": "Africain", "north_african": "Maghrébin", "maghreb": "Maghrébin",
    "middle_eastern": "Moyen-Orient", "armenian": "Arménien", "ukrainian": "Ukrainien", "german": "Allemand",
    "belgian": "Belge", "british": "Britannique", "irish": "Irlandais", "scandinavian": "Scandinave",
    "nepalese": "Népalais", "bangladeshi": "Bangladais", "filipino": "Philippin", "indonesian": "Indonésien",
    "malaysian": "Malaisien", "singaporean": "Singapourien", "burmese": "Birman", "mongolian": "Mongol",
    "uzbek": "Ouzbek", "cuban": "Cubain", "venezuelan": "Vénézuélien", "chilean": "Chilien",
    "uruguayan": "Uruguayen", "tex-mex": "Tex-Mex", "bagel": "Bagels", "falafel": "Falafel", "fondue": "Fondue",
    "raclette": "Raclette", "galette": "Crêperie", "wine_bar": "Bar à vin", "steak": "Grill", "meat": "Viande",
    "grill": "Grill", "yakitori": "Yakitori", "udon": "Udon", "izakaya": "Izakaya", "bao": "Bao", "dim_sum": "Dim sum",
    "tea": "Salon de thé", "cake": "Pâtisserie", "pastry": "Pâtisserie", "ice_cream": "Glacier",
    "local": "Cuisine locale", "fusion": "Fusion", "healthy": "Healthy", "organic": "Bio",
}
# Bits : terrasse, végétarien, vegan, halal, sans gluten, réservation, livraison, à emporter, chaîne, casher
FLAGS = [
    ("outdoor_seating", ("yes",)), ("diet:vegetarian", ("yes", "only")), ("diet:vegan", ("yes", "only")),
    ("diet:halal", ("yes", "only")), ("diet:gluten_free", ("yes", "only")),
    ("reservation", ("yes", "recommended", "required")), ("delivery", ("yes",)), ("takeaway", ("yes", "only")),
    ("brand", None), ("diet:kosher", ("yes", "only")),
]


def overpass(query):
    last = None
    for url in ENDPOINTS:
        for essai in range(2):
            try:
                r = requests.post(url, data={"data": query}, headers={"User-Agent": UA}, timeout=200)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    return r.json()
                last = f"{url} → HTTP {r.status_code}"
            except Exception as e:  # réseau, JSON…
                last = f"{url} → {e}"
            print("  essai raté :", last, file=sys.stderr)
            time.sleep(10 * (essai + 1))
    raise RuntimeError(last or "Overpass injoignable")


def tag(t, *keys):
    for k in keys:
        v = (t.get(k) or "").strip()
        if v:
            return v
    return ""


def cuisine_fr(raw):
    out = []
    for c in re.split(r"[;,]", raw.lower()):
        c = c.strip().replace(" ", "_")
        if not c:
            continue
        lab = CUISINES.get(c) or c.replace("_", " ").capitalize()
        if lab not in out:
            out.append(lab)
    return ", ".join(out[:3])


def arrondissement(cp):
    m = re.fullmatch(r"75(0\d\d|116)", cp or "")
    if not m:
        return ""
    n = 16 if m.group(1) == "116" else int(m.group(1))
    return "1er" if n == 1 else f"{n}e" if 1 <= n <= 20 else ""


def zone_of(t):
    cp = tag(t, "addr:postcode", "contact:postcode")
    a = arrondissement(cp)
    if a:
        return a
    city = tag(t, "addr:city", "contact:city")
    if city and city.lower() != "paris":
        return city
    return ""


def main():
    s, w, n, e = BBOX
    q = f'[out:json][timeout:180];nwr["amenity"="restaurant"]["name"]({s},{w},{n},{e});out center tags;'
    print(f"Overpass : restos {ZONE} {BBOX}…")
    data = overpass(q)
    rows, labeled = [], []
    for el in data.get("elements", []):
        t = el.get("tags", {})
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lng = el.get("lon") or (el.get("center") or {}).get("lon")
        name = re.sub(r"\s+", " ", t.get("name", "")).strip()
        if not (lat and lng and name):
            continue
        if t.get("disused:amenity") or t.get("was:amenity"):
            continue
        num = tag(t, "addr:housenumber", "contact:housenumber")
        street = tag(t, "addr:street", "contact:street")
        cp = tag(t, "addr:postcode", "contact:postcode")
        addr = " ".join(x for x in (num, street) if x)
        flags = 0
        for bit, (k, ok) in enumerate(FLAGS):
            v = (t.get(k) or "").lower()
            if v and (ok is None or v in ok):
                flags |= 1 << bit
        insta = tag(t, "contact:instagram", "instagram")
        if insta and not insta.startswith("http"):
            insta = "https://www.instagram.com/" + insta.lstrip("@").strip("/") + "/"
        row = [
            el["type"][0] + str(el["id"]), name, round(lat, 5), round(lng, 5), cuisine_fr(t.get("cuisine", "")),
            addr, cp, zone_of(t), tag(t, "website", "contact:website", "url"), tag(t, "phone", "contact:phone"),
            tag(t, "opening_hours"), flags, insta,
        ]
        rows.append(row)
        if row[7]:
            labeled.append(row)

    # Quartier manquant : vote des 7 restos voisins dont on connaît le quartier
    cell = 0.004
    grid = defaultdict(list)
    for r in labeled:
        grid[(int(r[2] / cell), int(r[3] / cell))].append(r)
    for r in rows:
        if r[7]:
            continue
        gx, gy = int(r[2] / cell), int(r[3] / cell)
        near = []
        for rad in (1, 2, 4):
            near = [x for dx in range(-rad, rad + 1) for dy in range(-rad, rad + 1) for x in grid.get((gx + dx, gy + dy), [])]
            if len(near) >= 7:
                break
        near.sort(key=lambda x: (x[2] - r[2]) ** 2 + ((x[3] - r[3]) * math.cos(math.radians(r[2]))) ** 2)
        votes = Counter(x[7] for x in near[:7])
        if votes:
            r[7] = votes.most_common(1)[0][0]

    rows.sort(key=lambda r: r[0])
    if len(rows) < 500:
        raise SystemExit(f"Seulement {len(rows)} restos : réponse incomplète, fichier conservé.")
    head = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "osm": data.get("osm3s", {}).get("timestamp_osm_base", ""),
        "zone": ZONE,
        "source": "© les contributeurs d’OpenStreetMap (ODbL)",
        "fields": ["id", "nom", "lat", "lng", "cuisine", "adresse", "cp", "quartier", "site", "tel", "horaires", "flags", "instagram"],
        "flags": ["terrasse", "végétarien", "vegan", "halal", "sans gluten", "réservation", "livraison", "à emporter", "chaîne", "casher"],
    }
    body = ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows)
    txt = json.dumps(head, ensure_ascii=False)[:-1] + ',"restos":[\n' + body + "\n]}\n"
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(txt, encoding="utf-8")
    zones = Counter(r[7] for r in rows)
    print(f"{len(rows)} restos → {OUT.relative_to(ROOT)} ({len(txt) // 1024} Ko) ; sans quartier : {zones.get('', 0)}")


if __name__ == "__main__":
    main()
