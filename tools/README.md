# Outils de test des sites Generic

Ces outils valident et testent les workflows Jexflow des sites Generic dans un
environnement Python isolé. Ils ne modifient pas l'environnement de Kodi et
n'installent pas de paquets dans le Python du système.

## Démarrage rapide

Depuis la racine du dépôt, initialisez l'environnement une première fois :

```bash
bash tools/setup_generic_env.sh
```

Puis lancez un diagnostic lisible sur un titre précis :

```bash
tools/.venv/bin/python tools/check_generic_sites.py \
  --site coflix --media movies --title "Le Chat Chapeauté" --host Vidmoly
```

Sans `--debug`, le résultat indique pour chaque candidat essayé si le titre,
les saisons/épisodes (pour une série), les providers et une URL de lecture ont
été trouvés. La dernière ligne affiche aussi les métadonnées disponibles
(titre, année, langue VF/VO, qualité). L'URL du candidat trouvé est affichée
dans le terminal pour permettre de la tester manuellement. Les URL ne sont pas
ajoutées au rapport JSON ou au rapport public.

Ajoutez `--debug` pour voir les résultats retournés à chaque étape : titres
trouvés, saisons, épisodes, serveurs/providers et résultat de la résolution.
Les clés restent masquées. L'URL de lecture du candidat retenu est affichée à
la fin du diagnostic, mais elle n'est pas incluse dans les rapports enregistrés.

## Prérequis

- Python 3.12 ou plus récent
- Git
- Une connexion internet pour installer les dépendances

Jexflow nécessite Python 3.12 ou plus récent. La version des dépendances est
fixée dans `requirements-generic.txt`.

## Initialiser l'environnement

La commande suivante crée `tools/.venv/`, ignoré par Git :

```bash
bash tools/setup_generic_env.sh
```

Si plusieurs versions de Python sont installées, vous pouvez en choisir une :

```bash
PYTHON=python3.12 bash tools/setup_generic_env.sh
```

## Lancer les contrôles

Vous pouvez activer l'environnement depuis la racine :

```bash
source tools/.venv/bin/activate
```

Valider la configuration de tous les workflows (sans requêtes réseau) :

```bash
python tools/validate_generic_configs.py
```

Lancer les tests unitaires (sans appel aux API des sites) :

```bash
python -m unittest discover -s tests
```

Lancer les tests en direct sur tous les sites Generic activés :

```bash
python tools/check_generic_sites.py
```

Pour diagnostiquer un provider, un type de média, un titre et éventuellement
un serveur en particulier :

```bash
python tools/check_generic_sites.py \
  --site coflix --media movies \
  --title "Le Chat Chapeauté" --host Vidmoly --debug
```

`--site` évite les requêtes vers les autres providers. `--title` remplace la
liste de titres de référence et nécessite `--media movies` ou `--media series`.
`--host` ne teste que les serveurs dont le nom contient la valeur fournie.

Le test effectue de vraies requêtes à partir des titres de
`plugin.video.vstream/resources/sites/generic/tests/search_cases.json`. Pour
chaque site activé avec un workflow de recherche film/série, il vérifie les
titres de référence, puis essaie les candidats distincts jusqu'à obtenir une
URL HTTP(S) via la résolution du provider et `provider_play`. Les URL sont
découvertes dans les réponses des sites, elles ne sont pas codées en dur.

Une connexion internet est nécessaire. Le test peut échouer si un site est
indisponible, modifie son API/catalogue ou bloque la résolution. Un résultat
positif confirme que le parcours testé a retourné une URL, mais ne garantit pas
que le lecteur pourra diffuser la vidéo ni que tous les providers fonctionnent.

## Rapport quotidien des providers

Le workflow GitHub Actions `Generic sites daily health report` lance ces tests
chaque jour à 05:17 UTC (et peut aussi être lancé manuellement). Il conserve le
dernier état dans `reports/latest.json`, compare chaque exécution à celui-ci et
publie le tableau sur GitHub Pages à l’adresse `/health/`.

Le tableau distingue la recherche et la résolution de lecture, montre le titre,
la saison et l’épisode testés, ainsi que la langue, la qualité et l’année quand
elles sont fournies par le site. Il suit séparément les régressions et la date
de début d’échec pour la recherche et la résolution de lecture. Les providers
sans workflow film ou série sont affichés comme « Non configuré ». Le rapport
public ne contient pas les URL de lecture, seulement le résultat et l’hôte
retourné.

La publication quotidienne reconstruit également la partie dépôt Kodi de Pages
à partir de la dernière release publiée, pour ne pas remplacer le dépôt par le
seul rapport. La génération du rapport ne fait pas échouer le workflow parce
qu’un provider ne répond pas : ces échecs sont justement ce que le tableau doit
documenter.

Vous pouvez aussi lancer les commandes sans activer l'environnement :

```bash
tools/.venv/bin/python tools/validate_generic_configs.py
tools/.venv/bin/python tools/check_generic_sites.py
tools/.venv/bin/python tools/check_generic_sites.py --debug
tools/.venv/bin/python tools/check_generic_sites.py --site coflix --media movies --title "Le Chat Chapeauté" --host Vidmoly --debug
```

Pour quitter l'environnement activé :

```bash
deactivate
```
