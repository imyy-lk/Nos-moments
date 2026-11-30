#!/usr/bin/env python3
"""Restos halal depuis Mon Resto' Halal (mon-resto-halal.com).

Lit les pages ville publiques (autorisées par leur robots.txt), qui embarquent
les données de chaque resto : photo, note Google, score halal, alcool,
horaires, adresse, position. Rafraîchi une fois par semaine (les listes
bougent peu) : mettre FORCE=1 pour forcer.

Écrit data/halal.json, un resto par ligne.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "scripts" / "config.json").read_text(encoding="utf-8"))
OUT = ROOT / "data" / "halal.json"
CONF = CONFIG.get("halal", {})
VILLES = CONF.get("villes", ["75056-paris"])
MAX_PAGES = CONF.get("pages_max", 80)
BASE = "https://mon-resto-halal.com"
UA = "Mozilla/5.0 (compatible; NosMoments/1.0; site perso, une fois par semaine)"
NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def frais():
    if os.environ.get("FORCE") or not OUT.exists():
        return False
    try:
        upd = json.loads(OUT.read_text(encoding="utf-8")).get("updated", "")
        d = datetime.strptime(upd, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - d < timedelta(days=6)
    except Exception:
        return False


def page(ville, n, s):
    url = f"{BASE}/restaurants/ville/{ville}" + (f"?page={n}" if n > 1 else "")
    for essai in range(3):
        try:
            r = s.get(url, timeout=40)
            if r.status_code == 200:
                m = NEXT.search(r.text)
                if not m:
                    return None, 0
                d = json.loads(m.group(1))
                for q in d["props"]["pageProps"]["dehydratedState"]["queries"]:
                    if q["queryKey"][0] == "restaurants":
                        data = q["state"]["data"] or {}
                        return data.get("restaurants") or [], data.get("totalCount") or 0
                return [], 0
            print(f"  {url} → HTTP {r.status_code}", file=sys.stderr)
        except Exception as e:
            print(f"  {url} → {e}", file=sys.stderr)
        time.sleep(5 * (essai + 1))
    return None, 0


def arrondissement(cp):
    m = re.fullmatch(r"75(0\d\d|116)", cp or "")
    if not m:
        return ""
    n = 16 if m.group(1) == "116" else int(m.group(1))
    return "1er" if n == 1 else f"{n}e" if 1 <= n <= 20 else ""


def photo(u):
    return "" if not u or "placeholder" in u else u


def ligne(r):
    loc = r.get("location") or {}
    if not (loc.get("lat") and loc.get("lng") and r.get("slug")):
        return None
    if r.get("businessStatus") == "CLOSED_PERMANENTLY" or r.get("active") is False:
        return None
    nom = re.split(r"\s+[|–]\s+", (r.get("name") or "").strip())[0].strip()
    adr = (r.get("formattedAddress") or "").replace(", France", "")
    m = re.search(r"\b(\d{5})\b", adr)
    cp = m.group(1) if m else ""
    rue = adr.split(",")[0].strip() if "," in adr else adr
    ville = re.sub(r"^\d{5}\s+", "", adr.split(",")[-1].strip()) if "," in adr else (r.get("cityName") or "")
    zone = arrondissement(cp) or ville
    tags = [t.get("name") for t in (r.get("tags") or []) if t.get("name") and t.get("slug") != "halal"]
    return [
        r["slug"], nom, round(loc["lat"], 5), round(loc["lng"], 5), ", ".join(tags[:4]), rue, cp, zone,
        r.get("rating") or 0, r.get("ratingCount") or 0, r.get("budget") or 0, r.get("halalGrade") or "",
        r.get("halalScore") or 0, 1 if r.get("alcohol") else 0, r.get("simpleOpeningHours") or "",
        photo(r.get("mainPictureUrl")), r.get("phoneNumber") or "", r.get("gmapUrl") or "",
        (r.get("feedbackPositive") or [])[:3], (r.get("feedbackNegative") or [])[:2],
        1 if r.get("businessStatus") == "CLOSED_TEMPORARILY" else 0,
    ]


def main():
    if frais():
        print("Restos halal : données de moins de 6 jours, rien à faire (FORCE=1 pour forcer).")
        return
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9"})
    rows, seen = [], set()
    for ville in VILLES:
        n, total = 1, None
        while n <= MAX_PAGES:
            res, tot = page(ville, n, s)
            if res is None:
                print(f"  {ville} page {n} : échec, on s'arrête là.", file=sys.stderr)
                break
            total = total or tot
            for r in res:
                x = ligne(r)
                if x and x[0] not in seen:
                    seen.add(x[0])
                    rows.append(x)
            print(f"  {ville} page {n} : {len(res)} restos (total annoncé {total})")
            if not res or n * 30 >= (total or 0):
                break
            n += 1
            time.sleep(1.5)
    if len(rows) < 50:
        raise SystemExit(f"Seulement {len(rows)} restos halal : fichier conservé.")
    rows.sort(key=lambda r: r[0])
    head = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "villes": VILLES,
        "source": "Mon Resto' Halal (mon-resto-halal.com)",
        "fields": ["slug", "nom", "lat", "lng", "tags", "adresse", "cp", "quartier", "note", "avis", "budget",
                   "halalGrade", "halalScore", "alcool", "horaires", "photo", "tel", "gmaps", "plus", "moins", "fermeTemp"],
    }
    body = ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows)
    txt = json.dumps(head, ensure_ascii=False)[:-1] + ',"restos":[\n' + body + "\n]}\n"
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(txt, encoding="utf-8")
    print(f"{len(rows)} restos halal → {OUT.relative_to(ROOT)} ({len(txt) // 1024} Ko)")


if __name__ == "__main__":
    main()
