# Nos moments (Imene & Amir)

Un seul fichier `index.html`, hébergeable tel quel sur GitHub Pages.

L'en-tête est une scène en 3D dans une pièce en noyer. La fenêtre éditoriale montre votre resto, film ou sortie phare. Les pastilles au-dessus changent de rubrique (flèches ← → du clavier). Le mur de 8 tuiles montre vos envies : cliquer sur une tuile la fait voler vers la carte en avant-plan et l'ouvre dans la fenêtre (Échap pour revenir). La carte en avant-plan, c'est votre prochain moment. La scène suit légèrement le curseur.

Quatre rubriques :

| Onglet | Source | Ce que ça fait |
|---|---|---|
| **Restos** | TripAdvisor Content API | On tape un nom → photo, note, nombre d'avis, prix, cuisine et adresse se remplissent. Bouton « Autour de nous ». Vue carte. |
| **Sorties** | Ticketmaster Discovery API | Top du moment, ce week-end, ce mois-ci, concerts, spectacles, humour, sport… dans votre ville. Ajout en un clic. |
| **Ciné** | TMDB (données FR) | Films à l'affiche et prochaines sorties en France, bande-annonce, lien AlloCiné sur chaque film. Wishlist. |
| **Tout droit** | — | Calendrier : on glisse une envie sur un jour. Les dates de sortie des films et des événements apparaissent en pointillés. Export `.ics` (Google Agenda, iPhone). |

En plus : un cœur par personne (« Vous deux » quand vous en avez envie tous les deux), le dé « On fait quoi ? », les notes après coup, le thème sombre, et la reprise automatique de l'ancienne liste `restos-v1`.

> **Fnac Spectacles et AlloCiné n'ont pas d'API publique.** Pour Fnac : on colle le lien de l'événement (le titre est extrait du lien) et chaque sortie a un bouton « Chercher sur Fnac Spectacles ». Pour AlloCiné : les données viennent de TMDB et chaque film a un lien « AlloCiné & séances ».

## Mise en ligne

1. Remplacer l'ancien `index.html` du dépôt par celui-ci → commit → GitHub Pages le sert directement.
2. Ouvrir le site → ⚙️ Réglages → coller les clés (elles restent **dans le navigateur**, jamais dans le dépôt public).
3. Bouton « Copier le lien d'invitation » → l'envoyer à l'autre : son téléphone est configuré en un clic.

## Les clés (toutes gratuites)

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
