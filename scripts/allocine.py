"""Récupère les films à l'affiche, les sorties et les séances depuis AlloCiné.

Écrit data/cine.json, lu ensuite par le site. Lancé chaque nuit par GitHub Actions
(.github/workflows/donnees.yml) ; on peut aussi le lancer à la main :

    pip install -r scripts/requirements.txt
    python scripts/allocine.py

Usage personnel, à faible volume (une requête par seconde, une fois par jour).
"""
from __future__ import annotations

import base64
import json
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "scripts" / "config.json").read_text(encoding="utf-8"))
OUT = ROOT / "data" / "cine.json"
BASE = "https://www.allocine.fr"
DELAI = 1.0  # secondes entre deux requêtes

MOIS = {m: i for i, m in enumerate(
    ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
     "septembre", "octobre", "novembre", "décembre"], 1)}

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (compatible; NosMoments/1.0; usage personnel)",
    "Accept-Language": "fr-FR,fr;q=0.9",
})


def get(path: str, **kw) -> requests.Response:
    time.sleep(DELAI)
    r = session.get(BASE + path, timeout=30, **kw)
    r.raise_for_status()
    return r


# ───────── Outils de lecture ─────────
def date_fr(txt: str) -> str:
    """« 28 octobre 2026 » → « 2026-10-28 »."""
    m = re.search(r"(\d{1,2})(?:er)?\s+([a-zéû]+)\s+(\d{4})", (txt or "").lower())
    if not m or m.group(2) not in MOIS:
        return ""
    return f"{int(m.group(3)):04d}-{MOIS[m.group(2)]:02d}-{int(m.group(1)):02d}"


def duree_min(txt: str) -> int:
    m = re.search(r"(\d+)\s*h\s*(\d+)?", txt or "")
    return int(m.group(1)) * 60 + int(m.group(2) or 0) if m else 0


def note(txt: str) -> float | None:
    try:
        return float((txt or "").strip().replace(",", "."))
    except ValueError:
        return None


def lien(el) -> str:
    """AlloCiné masque parfois ses liens dans une classe encodée (« ACrL3BACrL… »)."""
    if el is None:
        return ""
    if el.get("href"):
        return el["href"]
    for c in el.get("class", []):
        if c.startswith("ACr"):
            try:
                brut = c.replace("ACr", "")
                return base64.b64decode(brut + "=" * (-len(brut) % 4)).decode("utf-8", "ignore")
            except Exception:  # noqa: BLE001
                pass
    return ""


def image_hd(url: str) -> str:
    """Retire le recadrage miniature (/c_310_420/) pour obtenir l'affiche en grand."""
    return re.sub(r"/c_\d+_\d+/", "/", url or "")


def texte(el) -> str:
    return re.sub(r"\s+([,.])", r"\1", re.sub(r"\s+", " ", el.get_text(" ", strip=True))).strip() if el else ""


# ───────── Listes de films ─────────
def lire_cartes(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    films = []
    for card in soup.select(".card.entity-card"):
        titre_el = card.select_one(".meta-title-link")
        if not titre_el:
            continue
        href = lien(titre_el)
        m = re.search(r"cfilm=(\d+)", href)
        img = card.select_one("img.thumbnail-img")
        src = (img.get("data-src") or img.get("src") or "") if img else ""
        if src.startswith("data:"):
            src = ""
        info = card.select_one(".meta-body-info")
        parts = [p.strip() for p in texte(info).split("|")] if info else []
        genres = parts[-1] if len(parts) >= 3 else ""
        notes = {}
        for item in card.select(".rating-item"):
            t = texte(item.select_one(".rating-title")).lower()
            n = note(texte(item.select_one(".stareval-note")))
            if n is not None:
                notes["presse" if "presse" in t else "spectateurs" if "spectateur" in t else t] = n
        films.append({
            "id": m.group(1) if m else "",
            "title": texte(titre_el),
            "poster": image_hd(src),
            "date": date_fr(texte(card.select_one(".meta-body-info .date"))),
            "runtime": duree_min(" ".join(parts)),
            "genres": genres if not re.search(r"\d{4}|min", genres) else "",
            "director": re.sub(r"^De\s+", "", texte(card.select_one(".meta-body-direction"))),
            "cast": re.sub(r"^Avec\s+", "", texte(card.select_one(".meta-body-actor"))),
            "press": notes.get("presse"),
            "spectators": notes.get("spectateurs"),
            "synopsis": texte(card.select_one(".content-txt"))[:600],
            "url": BASE + href if href.startswith("/") else (href or ""),
        })
    return [f for f in films if f["id"] and f["title"]]


def liste(path: str, pages: int = 1) -> list[dict]:
    out: list[dict] = []
    for p in range(1, pages + 1):
        try:
            out += lire_cartes(get(path, params={"page": p} if p > 1 else None).text)
        except requests.RequestException as e:
            print(f"  ! {path} page {p} : {e}", file=sys.stderr)
            break
    vus, uniques = set(), []
    for f in out:
        if f["id"] not in vus:
            vus.add(f["id"])
            uniques.append(f)
    return uniques


# ───────── Séances ─────────
VERSIONS = {"ORIGINAL": "VO", "DUBBED": "VF", "LOCAL": "VF"}


def seances(cinema: dict, jours: int) -> tuple[dict, list[dict]]:
    """Retourne {id_film: [séances]} et les films vus dans ce cinéma."""
    par_film: dict[str, list] = {}
    films: dict[str, dict] = {}
    for j in range(jours):
        jour = (date.today() + timedelta(days=j)).isoformat()
        page = 1
        while True:
            try:
                data = get(f"/_/showtimes/theater-{cinema['id']}/d-{jour}/p-{page}/").json()
            except (requests.RequestException, ValueError) as e:
                print(f"  ! séances {cinema['id']} {jour} : {e}", file=sys.stderr)
                break
            for res in data.get("results") or []:
                mv = res.get("movie") or {}
                fid = str(mv.get("internalId") or "")
                if not fid:
                    continue
                stats = mv.get("stats") or {}
                films.setdefault(fid, {
                    "id": fid, "title": mv.get("title") or "",
                    "poster": ((mv.get("poster") or {}).get("url") or ""),
                    "runtime": duree_min(mv.get("runtime") or ""),
                    "genres": ", ".join(g.get("translate", "") for g in (mv.get("genres") or [])[:2]),
                    "spectators": ((stats.get("userRating") or {}).get("score")),
                    "press": ((stats.get("pressReview") or {}).get("score")),
                    "synopsis": re.sub(r"<[^>]+>", "", mv.get("synopsis") or "")[:600],
                    "url": f"{BASE}/film/fichefilm_gen_cfilm={fid}.html",
                })
                for groupe in (res.get("showtimes") or {}).values():
                    for st in groupe or []:
                        debut = st.get("startsAt")
                        if not debut:
                            continue
                        tickets = ((st.get("data") or {}).get("ticketing") or [{}])
                        urls = (tickets[0] or {}).get("urls") or []
                        par_film.setdefault(fid, []).append({
                            "cinema": cinema.get("nom") or cinema["id"],
                            "cinemaId": cinema["id"],
                            "start": debut[:16],
                            "version": VERSIONS.get(st.get("diffusionVersion") or "", ""),
                            "resa": urls[0] if urls else "",
                        })
            pag = data.get("pagination") or {}
            if int(pag.get("page") or 1) >= int(pag.get("totalPages") or 1):
                break
            page += 1
    return par_film, list(films.values())


def main() -> int:
    print("AlloCiné : à l'affiche…")
    affiche = liste("/film/aucinema/", CONFIG.get("pages_affiche", 3))
    print(f"  {len(affiche)} films")
    semaine = liste("/film/sorties-semaine/")
    attendus = liste("/film/attendus/")
    agenda = liste("/film/agenda/")
    print(f"  {len(semaine)} sorties de la semaine, {len(attendus) + len(agenda)} à venir")

    toutes: dict[str, list] = {}
    for cinema in CONFIG.get("cinemas", []):
        print(f"Séances : {cinema.get('nom', cinema['id'])}…")
        par_film, films = seances(cinema, CONFIG.get("jours_seances", 7))
        for fid, sts in par_film.items():
            toutes.setdefault(fid, []).extend(sts)
        connus = {f["id"] for f in affiche}
        affiche += [f for f in films if f["id"] not in connus]
    for sts in toutes.values():
        sts.sort(key=lambda s: s["start"])

    aujourd_hui = date.today().isoformat()
    a_venir, vus = [], set()
    for f in attendus + agenda:
        if f["id"] not in vus and f["date"] > aujourd_hui:
            vus.add(f["id"])
            a_venir.append(f)
    a_venir.sort(key=lambda f: f["date"])

    if not affiche and not a_venir:
        print("Aucune donnée récupérée : on garde l'ancien fichier.", file=sys.stderr)
        return 1
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({
        "updated": datetime.now().isoformat(timespec="minutes"),
        "source": "AlloCiné",
        "cinemas": CONFIG.get("cinemas", []),
        "affiche": affiche,
        "semaine": semaine,
        "a_venir": a_venir,
        "seances": toutes,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK → {OUT.relative_to(ROOT)} ({sum(len(v) for v in toutes.values())} séances)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
