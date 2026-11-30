"""Récupère les idées de sorties et écrit data/sorties.json pour le site.

Source : Ticketmaster, API Discovery officielle, si le secret GitHub TM_API_KEY
existe (le site ticketmaster.fr bloque les robots ; l'API, elle, est faite pour ça).
Les spectacles BilletReduc viennent de scripts/billetreduc.py.

L'agenda de la Ville de Paris (« Que faire à Paris ») est désactivé : trop de
conférences et d'animations municipales. Pour le remettre : "agenda_paris": true
dans scripts/config.json.

    pip install -r scripts/requirements.txt
    TM_API_KEY=xxxx python scripts/sorties.py     # TM_API_KEY facultatif
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "scripts" / "config.json").read_text(encoding="utf-8"))
OUT = ROOT / "data" / "sorties.json"
PARIS = ZoneInfo("Europe/Paris")
UA = {"User-Agent": "Mozilla/5.0 (compatible; NosMoments/1.0; usage personnel)"}

# Catégories du site : music, arts, comedy, sport, family, expo
CAT_PARIS = [
    ("comedy", r"humour|stand-?up|one man"),
    ("music", r"concert|musique|festival|jazz|rap|électro"),
    ("arts", r"théâtre|spectacle|danse|opéra|cirque|cinéma|ecrans"),
    ("expo", r"expo|art contemporain|peinture|photo|musée"),
    ("sport", r"sport"),
    ("family", r"enfants|famille"),
]
CAT_TM = {"Music": "music", "Arts & Theatre": "arts", "Sports": "sport", "Family": "family", "Comedy": "comedy"}
TM_FR = {"Music": "Concert", "Arts & Theatre": "Spectacle", "Sports": "Sport", "Family": "En famille", "Comedy": "Humour",
         "Theatre": "Théâtre", "Hip-Hop/Rap": "Rap", "Pop": "Pop", "Rock": "Rock", "Dance/Electronic": "Électro",
         "Classical": "Classique", "Jazz": "Jazz", "Musical": "Comédie musicale", "Soccer": "Football", "Basketball": "Basket",
         "Circus & Specialty Acts": "Cirque", "Opera": "Opéra", "Dance": "Danse", "Undefined": ""}


def propre(s: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def local(iso: str | None) -> datetime | None:
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(PARIS)


# ───────── Que faire à Paris ─────────
def paris(jours: int) -> list[dict]:
    url = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/que-faire-a-paris-/records"
    maintenant = datetime.now(PARIS)
    fin = maintenant + timedelta(days=jours)
    where = f"date_end >= '{maintenant:%Y-%m-%d}' and date_start <= '{fin:%Y-%m-%d}'"
    out, offset = [], 0
    while offset < 1500:
        r = requests.get(url, params={"where": where, "order_by": "date_start", "limit": 100, "offset": offset}, headers=UA, timeout=40)
        r.raise_for_status()
        res = r.json().get("results") or []
        for e in res:
            debut, fin_e = local(e.get("date_start")), local(e.get("date_end"))
            # Prochaine occurrence si la liste existe (« début_fin;début_fin… »)
            brut = [o.split("_")[0] for o in (e.get("occurrences") or "").split(";") if o]
            occ = sorted((local(o), o) for o in brut if local(o))
            occ = [(o, r) for o, r in occ if o >= maintenant - timedelta(hours=3)]
            prochaine, brut_p = occ[0] if occ else ((debut, e.get("date_start") or "") if debut and debut >= maintenant else (None, ""))
            # Heure inconnue : l'agenda stocke minuit UTC (00:00+00:00), soit 01:00 ou 02:00 à Paris
            sans_heure = not brut_p or "T00:00:00" in brut_p
            duree = (fin_e - debut).days if debut and fin_e else 0
            tags = e.get("qfap_tags") or ""
            cat = next((c for c, rx in CAT_PARIS if re.search(rx, tags, re.I)), "")
            ll = e.get("lat_lon") or {}
            out.append({
                "id": f"paris-{e.get('id') or e.get('event_id')}",
                "source": "paris",
                "title": propre(e.get("title")),
                "image": e.get("cover_url") or "",
                "url": e.get("url") or e.get("access_link") or "",
                "date": (prochaine or debut or maintenant).strftime("%Y-%m-%d") if (prochaine or debut) else "",
                "time": prochaine.strftime("%H:%M") if prochaine and not sans_heure and prochaine.strftime("%H:%M") != "00:00" else "",
                "until": (e.get("date_end") or "")[:10] if fin_e and duree > 1 and (e.get("date_end") or "")[:10] != (prochaine or debut or maintenant).strftime("%Y-%m-%d") else "",
                "venue": propre(e.get("address_name")),
                "city": e.get("address_city") or "Paris",
                "address": ", ".join(x for x in [propre(e.get("address_street")), e.get("address_zipcode"), e.get("address_city")] if x),
                "lat": ll.get("lat"), "lng": ll.get("lon"),
                "genre": tags.split(";")[0] if tags else "",
                "cat": cat,
                "free": (e.get("price_type") or "").startswith("gratuit"),
                "price": "Gratuit" if (e.get("price_type") or "").startswith("gratuit") else "",
                "desc": propre(e.get("lead_text"))[:400],
                # Les événements ponctuels passent avant les expos permanentes
                "score": float(e.get("rank") or 0) / (1 + max(duree, 0) / 30),
            })
        if len(res) < 100:
            break
        offset += 100
        time.sleep(0.5)
    return out


# ───────── Ticketmaster (API officielle) ─────────
def ticketmaster(cle: str, ville: str, jours: int) -> list[dict]:
    maintenant = datetime.now(timezone.utc).replace(microsecond=0)
    out = []
    for page in range(3):
        r = requests.get("https://app.ticketmaster.com/discovery/v2/events.json", params={
            "apikey": cle, "countryCode": "FR", "city": ville or None, "locale": "*", "size": 100, "page": page,
            "sort": "relevance,desc", "startDateTime": maintenant.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "endDateTime": (maintenant + timedelta(days=jours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }, timeout=40)
        r.raise_for_status()
        evs = (r.json().get("_embedded") or {}).get("events") or []
        for rang, e in enumerate(evs, start=page * 100):
            v = ((e.get("_embedded") or {}).get("venues") or [{}])[0]
            imgs = sorted([i for i in e.get("images") or [] if i.get("ratio") == "16_9"], key=lambda i: -i.get("width", 0))
            img = next((i["url"] for i in imgs if i.get("width", 0) <= 1100), imgs[0]["url"] if imgs else "")
            c = (e.get("classifications") or [{}])[0]
            seg, gen = (c.get("segment") or {}).get("name", ""), (c.get("genre") or {}).get("name", "")
            pr = (e.get("priceRanges") or [{}])[0]
            st = (e.get("dates") or {}).get("start") or {}
            out.append({
                "id": f"tm-{e['id']}", "source": "ticketmaster", "title": e.get("name", ""), "image": img, "url": e.get("url", ""),
                "date": st.get("localDate", ""), "time": (st.get("localTime") or "")[:5], "until": "",
                "venue": v.get("name", ""), "city": (v.get("city") or {}).get("name", ""),
                "address": ", ".join(x for x in [(v.get("address") or {}).get("line1"), v.get("postalCode"), (v.get("city") or {}).get("name")] if x),
                "lat": float((v.get("location") or {}).get("latitude") or 0) or None,
                "lng": float((v.get("location") or {}).get("longitude") or 0) or None,
                "genre": TM_FR.get(gen, gen) or TM_FR.get(seg, seg),
                "cat": "comedy" if gen == "Comedy" else CAT_TM.get(seg, ""),
                "free": False, "price": f"dès {round(pr['min'])} €" if pr.get("min") else "",
                "desc": "", "score": 1000 - rang,
            })
        if len(evs) < 100:
            break
        time.sleep(0.3)
    return out


def main() -> int:
    jours = CONFIG.get("jours_sorties", 60)
    evenements: list[dict] = []
    if CONFIG.get("agenda_paris"):
        try:
            p = paris(jours)
            print(f"Que faire à Paris : {len(p)} événements")
            evenements += p
        except requests.RequestException as e:
            print(f"! Que faire à Paris : {e}", file=sys.stderr)
    cle = os.environ.get("TM_API_KEY", "").strip()
    if cle:
        try:
            t = ticketmaster(cle, CONFIG.get("ville", "Paris"), jours)
            print(f"Ticketmaster : {len(t)} événements")
            evenements += t
        except requests.RequestException as e:
            print(f"! Ticketmaster : {e}", file=sys.stderr)
    else:
        print("Ticketmaster : pas de secret TM_API_KEY, ignoré.")

    if not evenements and (cle or CONFIG.get("agenda_paris")):
        print("Aucune donnée : on garde l'ancien fichier.", file=sys.stderr)
        return 1
    # Doublons (même titre, même jour)
    vus, uniques = set(), []
    for e in sorted(evenements, key=lambda e: -e["score"]):
        cle_d = (re.sub(r"\W+", "", e["title"].lower())[:40], e["date"])
        if cle_d not in vus and e["title"]:
            vus.add(cle_d)
            uniques.append(e)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"updated": datetime.now(PARIS).isoformat(timespec="minutes"), "ville": CONFIG.get("ville", "Paris"),
                               "events": uniques}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK → {OUT.relative_to(ROOT)} ({len(uniques)} événements)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
