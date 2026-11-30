# Nos moments (Imene & Amir)

Un seul fichier `index.html`, hébergeable tel quel sur GitHub Pages.

L'en-tête est une scène en 3D dans une pièce en noyer. La fenêtre éditoriale montre votre resto, film ou sortie phare. Les pastilles au-dessus changent de rubrique (flèches ← → du clavier). Le mur de 8 tuiles montre vos envies : cliquer sur une tuile la fait voler vers la carte en avant-plan et l'ouvre dans la fenêtre (Échap pour revenir). La carte en avant-plan, c'est votre prochain moment. La scène suit légèrement le curseur.

Quatre rubriques :

| Onglet | Source | Ce que ça fait |
|---|---|---|
| **Restos** | OpenStreetMap + Mon Resto' Halal (TripAdvisor en option) | Annuaire de tous les restos de Paris et autour : recherche, quartier, « Près de nous », ouvert ce soir, halal, bien notés, terrasse, végé, cuisines. Horaires, note, score halal, site, Instagram, téléphone. Vue carte de notre liste. |
| **Sorties** | BilletReduc (Ticketmaster en option) | Top du moment, ce soir, ce week-end, les mieux notés, moins de 15 €, humour, théâtre, concerts, expos, activités… Note des spectateurs et réduction sur chaque carte. Ajout en un clic. |
| **Ciné** | TMDB (données FR) | Films à l'affiche et prochaines sorties en France, bande-annonce, lien AlloCiné sur chaque film. Wishlist. |
| **Tout droit** | — | Calendrier : on glisse une envie sur un jour. Les dates de sortie des films et des événements apparaissent en pointillés. Export `.ics` (Google Agenda, iPhone). |

En plus : un cœur par personne (« Vous deux » quand vous en avez envie tous les deux), le dé « On fait quoi ? », les notes après coup, le thème sombre, et la reprise automatique de l'ancienne liste `restos-v1`.

## Données automatiques (sans clé dans le site)

Chaque nuit, GitHub Actions lance des scripts Python et enregistre leurs résultats dans `data/` ; le site lit ces fichiers.

| Script | Source | Ce que ça donne |
|---|---|---|
| `scripts/allocine.py` | AlloCiné | Films à l'affiche, sorties de la semaine, films attendus, **séances de vos cinémas** (VO/VF). Dans la fiche d'un film, un horaire touché = planifié dans Tout droit. |
| `scripts/sorties.py` | Ticketmaster (API officielle, si le secret `TM_API_KEY` existe) | Grands concerts, spectacles et sport. L'agenda de la Ville de Paris est désactivé (trop de conférences municipales) ; `"agenda_paris": true` dans `config.json` pour le remettre. |
| `scripts/billetreduc.py` | BilletReduc (pages publiques) | Environ 900 spectacles, concerts, expos et activités à Paris avec la note des spectateurs, le nombre d'avis, la réduction et le prix, les rubriques « Top résa », « Top avis », « Pépites » et « Dernière minute : il reste des places ce soir ». Salle, dates et description pour les 260 plus intéressants. |
| `scripts/restos.py` | OpenStreetMap (API Overpass, sans clé) | Environ 10 800 restos de Paris et de la petite couronne : cuisine, adresse, quartier, horaires, site, téléphone, terrasse, végé, halal… Zone réglable dans `config.json` (`restos.bbox`). |
| `scripts/halal.py` | Mon Resto' Halal (pages publiques) | Environ 1 400 restos halal d'Île-de-France avec photo, note, nombre d'avis, score halal, alcool ou non, horaires et ce qu'en disent les clients. Une fois par semaine seulement (`FORCE=1` pour forcer). |

Le site lit ces fichiers directement sur le dépôt GitHub (`raw.githubusercontent.com`), et les commits de données portent `[skip netlify]` : la mise à jour de nuit ne redéploie donc pas le site sur Netlify, qui ne publie plus que quand le code change. Le dépôt doit rester public.

**Première fois :**
1. Mettre le dossier entier dans le dépôt (avec `.github/`, `scripts/`, `data/`).
2. Dans `scripts/config.json`, mettre vos cinémas. L'identifiant est dans l'adresse de la page du cinéma sur AlloCiné (`…csalle=C0159.html` → `C0159`).
3. Onglet **Actions** du dépôt → « Données (AlloCiné, sorties, restos) » → **Run workflow**. Ensuite, c'est automatique chaque nuit.
4. Facultatif : Settings → Secrets and variables → Actions → nouveau secret `TM_API_KEY` (clé gratuite sur developer.ticketmaster.com) pour ajouter les concerts Ticketmaster. La clé reste chez GitHub, jamais dans le site.

Les restos d'OpenStreetMap sont © les contributeurs d'OpenStreetMap, sous licence ODbL : le crédit est affiché sous l'annuaire.

**Pourquoi pas de script Ticketmaster.fr, Fnac Spectacles ni TripAdvisor ?** Ces sites bloquent les requêtes automatiques (Ticketmaster.fr et Carrefour Spectacles répondent `403`, Fnac Spectacles coupe la connexion, TripAdvisor utilise DataDome). Ticketmaster passe donc par son API officielle, et TripAdvisor par le bouton ci-dessous.

## L'appli sur le téléphone

Le site s'installe comme une appli (PWA) : icône « Nos moments » sur l'écran d'accueil, ouverture en plein écran, et la liste, les restos, les films et les sorties restent consultables sans réseau.

- **iPhone** : ouvrir le site dans Safari → bouton Partager → « Sur l'écran d'accueil ».
- **Android** : le site propose « Installer » (ou menu ⋮ → « Installer l'application »). Ensuite, depuis Google Maps, Instagram, Mon Resto' Halal ou BilletReduc, **Partager → Nos moments** ouvre l'appli avec le lien prêt à ajouter.
- Appui long sur l'icône : raccourcis Ajouter, Restos, Sorties, Tout droit.

Fichiers : `manifest.webmanifest`, `sw.js` (le réseau d'abord, la copie locale hors ligne), `icons/`.

## Ajout en un clic : le bouton « + Nos moments »

Réglages → « Ajout en un clic » → glisser le bouton dans la barre de favoris. Sur une fiche **TripAdvisor, Ticketmaster, Fnac Spectacles ou AlloCiné**, un clic l'ajoute au site avec photo, note, nombre d'avis, cuisine, prix, adresse, GPS ou date. C'est votre navigateur qui lit la page (les infos structurées que ces sites publient), donc rien n'est bloqué.

## Mise en ligne

1. Remplacer l'ancien `index.html` du dépôt par celui-ci → commit → GitHub Pages le sert directement.
2. Ouvrir le site → ⚙️ Réglages → coller les clés (elles restent **dans le navigateur**, jamais dans le dépôt public).
3. Bouton « Copier le lien d'invitation » → l'envoyer à l'autre : son téléphone est configuré en un clic.

## Les clés (facultatives)

Le site fonctionne sans aucune clé grâce aux données automatiques et au bouton « + Nos moments ». Les clés ci-dessous restent possibles pour la recherche en direct.

- **TMDB** : themoviedb.org → compte → Paramètres → API → « Clé d'API » (ou jeton de lecture v4).
- **Ticketmaster** : developer.ticketmaster.com → My Apps → *Consumer Key*.
- **TripAdvisor** : tripadvisor.com/developers → Content API. Quota gratuit mensuel ; TripAdvisor demande une carte bancaire à l'inscription. Si la recherche affiche une erreur « CORS » (TripAdvisor refuse parfois les appels depuis un navigateur), utilisez le proxy ci-dessous. Sans clé, coller un lien TripAdvisor fonctionne quand même (nom + ville extraits).

## Synchro à deux (recommandé)

Sans synchro, chaque téléphone a sa propre liste. Avec Supabase (offre gratuite) :

1. Créer un projet sur supabase.com.
2. SQL Editor → coller `supabase/schema.sql` → Run.
3. Project Settings → API → copier l'URL et la clé publique (`anon` ou `sb_publishable_…`).
4. Dans l'appli → Réglages → Synchro à deux → coller l'URL, la clé, cliquer « Générer » pour le code secret → Enregistrer.
5. « Copier le lien d'invitation » → l'envoyer à l'autre.

Le code secret de l'espace (32 caractères) est la seule clé d'accès à vos données : la table n'est pas lisible directement.

### Proxy TripAdvisor (optionnel)

```bash
supabase functions deploy tripadvisor --no-verify-jwt
supabase secrets set TRIPADVISOR_KEY=votre_cle
# facultatif : limiter aux origines de votre site
supabase secrets set ALLOWED_ORIGINS=https://votre-pseudo.github.io
```

Puis Réglages → URL du proxy : `https://<projet>.supabase.co/functions/v1/tripadvisor`.

## Données

Stockées dans IndexedDB sur chaque appareil (pas de limite de 5 Mo comme avant). Export / import `.json` dans les réglages ; l'import accepte aussi l'ancien `nos-restos.json`.
