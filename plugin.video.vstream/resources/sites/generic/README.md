# Site Generic (Jexflow)

`generic.py` est un site vStream qui délègue ses recherches de films et de séries à des workflows Jexflow.

**Un fichier JSON par site** est stocké dans `sites/`. Le fichier contient les informations du site et tous ses workflows (films, séries, etc.) : il n'y a pas de manifeste global à maintenir. Le premier fichier, `sites/coflix.json`, interroge l'API JSON Coflix (`/wp-json/coflix/v1/content`) et extrait les champs employés par le site vStream actuel : titre, lien, affiche, année, synopsis et identifiant TMDb. La forme de la réponse a été vérifiée sur l'API en direct ; le site peut bien sûr la modifier.

## Ajouter une autre configuration

1. Créer `sites/mon_site.json`.
2. Ajouter ses informations (`id`, `label`, `enabled`) et ses workflows Jexflow dans `workflows.movies` et/ou `workflows.series`.
3. Faire retourner par la dernière étape des objets avec `title` et `url`. `poster`, `year`, `description` et `tmdb_id` sont facultatifs.
4. Le placeholder `{{query}}` reçoit le texte de recherche encodé pour une URL ; `{{query_text}}` contient le texte brut pour filtrer les résultats si l'API renvoie des correspondances trop larges.

Exemple de structure (les workflows sont des configurations Jexflow normales) :

```json
{
  "id": "mon_site",
  "label": "Mon site",
  "enabled": true,
  "workflows": {
    "movies": {
      "name": "mon_site_movie_search",
      "steps": [
        {
          "id": "search",
          "request": {"url": "https://example.com/search?q={{query}}"}
        }
      ]
    },
    "series": {
      "name": "mon_site_series_search",
      "steps": [
        {
          "id": "search",
          "request": {"url": "https://example.com/series?q={{query}}"}
        }
      ]
    }
  }
}
```

Le moteur découvre automatiquement chaque fichier `sites/*.json` et le recharge à chaque recherche. Une erreur dans un fichier est journalisée sans interrompre les autres sites.

## Workflows pour naviguer dans un site

En plus des recherches `movies` et `series`, le site peut déclarer des workflows optionnels pour les étapes suivantes :

| Clé du workflow | Retour attendu |
| --- | --- |
| `movie_providers` | Un objet avec `key`, `poster` et `servers` (`host`, `lang`, `server_index`). |
| `series_seasons` | Une liste de saisons avec `number`. |
| `season_episodes` | Une liste d'épisodes avec `episode_id`, `title`, `season_number` et `episode_number`. |
| `episode_providers` | Même format que `movie_providers`. |
| `provider_play` | Un objet avec `play_url` ou `url`, utilisé par le lecteur vStream. |

Les paramètres de contexte sont fournis au workflow par le moteur : `tmdb_id`, `content_id`, `series_slug`, `season_number`, `episode_number`, `episode_id`, `key_query` et `server_index`. `lookup_query` est aussi fourni pour les fournisseurs d'épisodes (il contient soit `tmdb=…`, soit un titre URL-encodé). Les sites qui n'ont pas encore une étape donnée peuvent omettre le workflow correspondant. Coflix sert de configuration de référence pour l'enchaînement recherche → saisons/épisodes → fournisseurs.

## Vérifier les configurations et les sources

Installer Jexflow dans l'environnement Python de développement :

```bash
python -m pip install "jexflow @ git+https://github.com/detobel36/Jexflow.git"
```

Depuis la racine du dépôt Venom, valider le schéma de tous les workflows, sans Kodi ni réseau :

```bash
python tools/validate_generic_configs.py
```

Les tests unitaires du chargeur et de l'orchestration n'importent pas Kodi et n'effectuent pas de requêtes réseau :

```bash
python3 -m unittest discover -s tests -p "test_generic*.py"
```

Le fichier `tests/search_cases.json` contient des titres de référence courants :

- Films : Inception, Matrix, The Dark Knight.
- Séries : Breaking Bad, Game of Thrones, Stranger Things.

Pour tester en direct chaque configuration activée, avec des appels réseau réels :

```bash
python tools/check_generic_sites.py
```

Cette commande nécessite une connexion réseau. Elle vérifie les titres de référence, puis suit un film et un épisode jusqu'au workflow `provider_play`. Elle réussit uniquement si le site renvoie une URL vidéo HTTP(S) pour chacun. `--debug` affiche aussi les résultats intermédiaires, les hosts et les URL trouvées :

```bash
python tools/check_generic_sites.py --debug
```

Le parcours utilise le premier épisode de la première saison trouvée. Une URL HTTP(S) reçue ne garantit pas que le lecteur pourra diffuser la vidéo, et les sites peuvent limiter la résolution des fournisseurs.

## Étapes envisagées

1. Ajouter des réponses JSON/HTML capturées aux tests pour reproduire les échecs de sélecteurs hors ligne.
2. Vérifier les workflows de fournisseurs de Coflix sur Kodi ; l'API de résolution est actuellement protégée/limitée lors des tests externes.
3. Enrichir les cas de référence et documenter les alias pour les catalogues localisés.
4. Ajouter progressivement des configurations par site en suivant les contrats de workflow ci-dessus.
5. Vérifier la compatibilité de Jexflow avec les versions Python embarquées par Kodi et décider comment fournir cette dépendance. Jexflow demande Python 3.12 ou plus récent.

L'interface de recherche → fournisseurs/saisons/épisodes est implémentée. Les tests de lecture Kodi, les fixtures hors ligne et l'intégration de Jexflow au déploiement restent à faire.
