---
name: Add site
description: Add a site that provide movies or series links for generic
---

The goal is to create or improve the parsing of a website located in the folder `plugin.video.vstream/resources/sites/generic/sites/`
This folder contains JSON files describing the Jexflow workflow (`https://github.com/detobel36/Jexflow/`) used to retrieve links to movies or TV shows.
Each file corresponds to a website.

The `structure.json` file specifies the structure that must be followed for each website.

For each website, you must be able to:
- search for a movie (`movies` workflow)
- search for a TV series (`series` workflow)
- display a movie’s providers (`movie_providers` workflow)
- display the seasons of an available TV series (`series_seasons` workflow)
- display the episodes of a TV series season (`season_episodes` workflow)
- display the providers for a TV series episode (`episode_providers` workflow)
- play a video from a provider (`provider_play` workflow)

A provider may offer only movies or only TV shows. In that case, it ignores the workflows it is unable to handle.

Some sites have already been integrated using Python code (check the `plugin.video.vstream/resources/site/*.py` and `plugin.video.vstream/resources/site/trash/*.py` folders).
That's the old method. You can use that workflow as a guide, but you should only use JSON.

To test that the integration is working properly, you can use the tools in `tools` (specifically, run `tools/.venv/bin/python tools/check_generic_sites.py`).

For each result, try to fill in the following fields (they will be displayed by the Kodi plugin):
- title
- season_number (TV series)
- episode_number (TV series)
- poster
- lang
- year
- tmdb_id
