#!/usr/bin/env python3
"""Spectacles, concerts, expos et activités à Paris depuis BilletReduc.

1. Lit les pages catégorie (humour, théâtre, concerts, expos, activités,
   enfants) : chaque spectacle y a sa note spectateurs, son nombre d'avis,
   sa réduction et son prix, rangés dans des rubriques choisies par le site
   (« Top résa », « Top avis », « Les pépites », « Dernière minute »…).
2. Ouvre la fiche des spectacles qui comptent (rubriques phares, bien notés)
   pour avoir la salle, l'adresse, les dates et la description. Les fiches
   déjà lues il y a moins de 10 jours sont reprises du fichier précédent.

Écrit data/billetreduc.json. 1 requête par seconde, pages autorisées par
leur robots.txt. Les affiches ne sont pas reprises : BilletReduc n'autorise
pas leur affichage sur un autre site.
"""
import html
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "billetreduc.json"
CONFIG = json.loads((ROOT / "scripts" / "config.json").read_text(encoding="utf-8"))
CONF = CONFIG.get("billetreduc", {})
BASE = "https://www.billetreduc.com"
CATS = CONF.get("categories", {
    "humour": "comedy", "theatre": "arts", "concerts": "music", "musees-et-expos": "expo",
    "activites": "activity", "spectacles-enfants": "family",
})
MAX_FICHES = CONF.get("fiches_max", 260)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MOIS = {m: i + 1 for i, m in enumerate(["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
                                         "septembre", "octobre", "novembre", "décembre"])}
MOIS.update({"fevrier": 2, "aout": 8, "decembre": 12})

# Rubriques du site → étiquette courte
RAILS = [
    (r"top r[ée]sa", "top"), (r"top avis", "avis"), (r"p[ée]pites", "pepite"),
    (r"derni[èe]re minute|ce soir", "ce_soir"), (r"moins de 10", "petit_prix"), (r"offres du jour", "offre"),
]


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def get(s, url):
    for essai in range(3):
        try:
            r = s.get(url, timeout=40, allow_redirects=True)
            if r.status_code == 200:
                return r.text
            print(f"  {url} → HTTP {r.status_code}", file=sys.stderr)
            if r.status_code in (403, 404):
                return None
        except Exception as e:
            print(f"  {url} → {e}", file=sys.stderr)
        time.sleep(4 * (essai + 1))
    return None


def prix(s):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*€", s or "")
    return float(m.group(1).replace(",", ".")) if m else None


def cartes(page, cat):
    """Toutes les cartes de la page catégorie, avec la rubrique où elles apparaissent."""
    body = page[page.rfind("megamenu-event"):]  # on saute le méga-menu commun à toutes les pages
    out = {}
    # Découpe par titre de rubrique
    parts = re.split(r"(<h2[^>]*>.*?</h2>)", body, flags=re.S)
    rubrique = ""
    for part in parts:
        if part.startswith("<h2"):
            rubrique = txt(part)
            continue
        for m in re.finditer(r'<div class="event_(vertical|horizontal)_card[^"]*" id="event_(\d+)">(.*?)</div>\s*</div>\s*(?:</div>\s*)?</li>', part, re.S):
            sens, eid, c = m.groups()
            lien = re.search(r'href="(https://www\.billetreduc\.com/spectacle/[^"]+)"', c)
            titre = re.search(r'class="event_card_name"[^>]*title="([^"]*)"', c)
            if not (lien and titre):
                continue
            img = re.search(r'class="event_card_image"[^>]*src="([^"?]+)', c)
            note = re.search(r'event_card_rating">\s*(\d+(?:[.,]\d)?)/10\s*\((\d[\d\s]*) avis\)', c)
            rem = re.search(r'event_card_discount">\s*-?(\d+)%', c)
            pr = re.search(r'event_card_price">([^<]+)<', c)
            salle = re.search(r'event_horizontal_card_venue">([^<]+)<', c)
            heure = re.search(r'event_next_dates_container_date">\s*(\d{1,2})h(\d{2})?', c)
            rang = re.search(r'event_card_position_number">\s*(\d+)', c)
            e = out.setdefault(eid, {
                "id": eid, "url": lien.group(1), "title": html.unescape(titre.group(1)).strip(),
                "image": (img.group(1) + "?im=Resize,width=600") if img and "default-event" not in img.group(1) else "",
                "cat": cat, "rating": 0, "reviews": 0, "discount": 0, "price": None, "rails": [], "venue": "", "tonight": "", "rub": "",
            })
            if note:
                e["rating"] = float(note.group(1).replace(",", "."))
                e["reviews"] = int(re.sub(r"\D", "", note.group(2)))
            if rem:
                e["discount"] = int(rem.group(1))
            if pr and e["price"] is None:
                e["price"] = prix(pr.group(1))
            if salle and not e["venue"]:
                e["venue"] = html.unescape(salle.group(1)).strip()
            generique = False
            for pat, tag in RAILS:
                if re.search(pat, rubrique, re.I):
                    generique = True
                    if tag == "top" and rang and int(rang.group(1)) > 20:
                        continue
                    if tag not in e["rails"]:
                        e["rails"].append(tag)
            nom = re.sub(r"[^\w\s'’,-]", "", rubrique).strip()
            if not generique and not e["rub"] and nom and not re.search(r"d[ée]couvrir|projecteur|propos|s[ée]lection|incontournables", nom, re.I):
                e["rub"] = nom
            if heure and re.search(r"derni[èe]re minute|ce soir", rubrique, re.I):
                e["tonight"] = f"{int(heure.group(1)):02d}:{heure.group(2) or '00'}"
    return out


def dates_fr(s):
    """« 29 janvier au 28 février 2027 », « Jusqu'au 3 janvier 2027 », « Le 12 décembre 2026 »…"""
    s = (s or "").lower().replace("1er", "1")
    m = re.search(r"du\s+(\d{1,2})\s+au\s+(\d{1,2})\s+([a-zéûè]+)(?:\s+(\d{4}))?", s)
    if m and MOIS.get(m.group(3)):
        y = m.group(4) or ""
        s = f"{m.group(1)} {m.group(3)} {y} au {m.group(2)} {m.group(3)} {y}"
    toks = [(int(d), MOIS.get(m), int(y) if y else None) for d, m, y in
            re.findall(r"(\d{1,2})\s+(janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre)(?:\s+(\d{4}))?", s)]
    toks = [t for t in toks if t[1]]
    if not toks:
        return "", ""
    today = date.today()
    last = toks[-1]
    y_last = last[2] or (today.year if (last[1], last[0]) >= (today.month, today.day) else today.year + 1)
    try:
        fin = date(y_last, last[1], last[0])
        if len(toks) == 1:
            return ("", fin.isoformat()) if "jusqu" in s else (fin.isoformat(), fin.isoformat())
        d, mo, y = toks[0]
        deb = date(y or (y_last if mo <= last[1] else y_last - 1), mo, d)
        return deb.isoformat(), fin.isoformat()
    except ValueError:
        return "", ""


def fiche(page):
    body = page[page.rfind("megamenu-event"):]
    g = lambda pat: (lambda m: txt(m.group(1)) if m else "")(re.search(pat, body, re.S))
    tags = list(dict.fromkeys(txt(t) for t in re.findall(r'<span class="tag">(.*?)</span>', body.split('class="event-actions"')[0])))[:3]
    desc = g(r'class="event-description-text[^"]*"[^>]*>(.*?)</div>\s*(?:<button|</section)')
    du, au = dates_fr(g(r'class="event-dates">(.*?)</span>'))
    return {
        "venue": g(r'class="event-venue-name"[^>]*>(.*?)</a>'),
        "address": g(r'class="event-venue-address">(.*?)</span>'),
        "dates": g(r'class="event-dates">(.*?)</span>'),
        "du": du, "au": au, "genre": ", ".join(tags),
        "desc": (desc[:420].rsplit(" ", 1)[0] + "…") if len(desc) > 420 else desc,
        "fetched": date.today().isoformat(),
    }


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9", "Accept": "text/html,application/xhtml+xml"})
    evts = {}
    for slug, cat in CATS.items():
        page = get(s, f"{BASE}/{slug}")
        time.sleep(1)
        if not page:
            continue
        cs = cartes(page, cat)
        for eid, e in cs.items():
            if eid in evts:
                for r in e["rails"]:
                    if r not in evts[eid]["rails"]:
                        evts[eid]["rails"].append(r)
                evts[eid]["tonight"] = evts[eid]["tonight"] or e["tonight"]
                evts[eid]["venue"] = evts[eid]["venue"] or e["venue"]
            else:
                evts[eid] = e
        print(f"  {slug} : {len(cs)} spectacles")
    if len(evts) < 50:
        raise SystemExit(f"Seulement {len(evts)} spectacles : fichier conservé.")

    # Fiches déjà lues récemment
    old = {}
    if OUT.exists():
        try:
            for e in json.loads(OUT.read_text(encoding="utf-8")).get("events", []):
                old[e["id"]] = e
        except Exception:
            pass
    limite = (date.today() - timedelta(days=10)).isoformat()

    def interet(e):
        bonus = 3 * ("top" in e["rails"]) + 3 * ("avis" in e["rails"]) + 2 * ("pepite" in e["rails"]) + 2 * bool(e["tonight"])
        return bonus + (e["rating"] * min(e["reviews"], 3000) ** 0.5 / 20)

    a_lire = sorted(evts.values(), key=interet, reverse=True)[:MAX_FICHES]
    lues = 0
    for e in a_lire:
        o = old.get(e["id"])
        if o and o.get("fetched", "") >= limite and o.get("venue"):
            e.update({k: o.get(k, "") for k in ("venue", "address", "dates", "du", "au", "genre", "desc", "fetched")})
            continue
        page = get(s, e["url"])
        time.sleep(1)
        if page:
            f = fiche(page)
            f["venue"] = f["venue"] or e["venue"]
            e.update(f)
            lues += 1
    detail = {e["id"] for e in a_lire}
    today = date.today().isoformat()
    out = []
    for e in evts.values():
        if e.get("au") and e["au"] < today:
            continue
        m = re.search(r"\b(75\d{3}|9[1-5]\d{3})\b", e.get("address", ""))
        ville = "Paris" if (m and m.group(1).startswith("75")) or not m else re.sub(r".*\d{5}\s*", "", e["address"]).strip()
        out.append({
            "id": "br" + e["id"], "source": "billetreduc", "title": e["title"], "url": e["url"],
            "cat": e["cat"], "genre": e.get("genre", "") or e["rub"], "rating": e["rating"], "reviews": e["reviews"],
            "discount": e["discount"], "price": e["price"], "venue": e.get("venue", ""), "address": e.get("address", ""),
            "city": ville, "du": e.get("du", ""), "au": e.get("au", ""), "tonight": e["tonight"],
            "rails": e["rails"], "desc": e.get("desc", ""), "fetched": e.get("fetched", "") if e["id"] in detail else "",
        })
    out.sort(key=lambda e: e["id"])
    head = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "day": today, "source": "BilletReduc (billetreduc.com)"}
    body = ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in out)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(head, ensure_ascii=False)[:-1] + ',"events":[\n' + body + "\n]}\n", encoding="utf-8")
    print(f"{len(out)} spectacles → {OUT.relative_to(ROOT)} ; {lues} fiches lues, {len(detail) - lues} reprises")


if __name__ == "__main__":
    main()
