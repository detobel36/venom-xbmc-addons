#!/usr/bin/env python3
"""Run live known-title smoke checks against enabled generic Jexflow configs."""

import json
import os
import re
import sys
import unicodedata


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON_ROOT = os.path.join(ROOT, 'plugin.video.vstream')
CONFIG_DIR = os.path.join(ADDON_ROOT, 'resources', 'sites', 'generic')
CASES_PATH = os.path.join(CONFIG_DIR, 'tests', 'search_cases.json')

sys.path.insert(0, ADDON_ROOT)

from resources.lib.generic_search import load_site_configs, search  # noqa: E402


def _normalize(value):
    value = unicodedata.normalize('NFKD', value or '')
    value = value.encode('ascii', 'ignore').decode('ascii').lower()
    return re.sub(r'[^a-z0-9]+', ' ', value).strip()


def main():
    with open(CASES_PATH, 'r') as cases_file:
        cases = json.load(cases_file)['cases']

    sources = [
        source for source in load_site_configs(CONFIG_DIR)
        if source.get('enabled', False)
    ]
    stats = {}
    for source in sources:
        stats[source['id']] = {
            'label': source.get('label', source['id']),
            'media': {},
        }
        for media_type in ('movies', 'series'):
            if source.get('workflows', {}).get(media_type):
                stats[source['id']]['media'][media_type] = {
                    'checks': 0,
                    'hits': 0,
                    'errors': 0,
                }

    for case in cases:
        media_type = case['media']
        available_sources = [
            source for source in sources
            if source.get('workflows', {}).get(media_type)
        ]
        for source in available_sources:
            stats[source['id']]['media'][media_type]['checks'] += 1

        errors = []
        results = search(
            media_type,
            case['query'],
            on_error=lambda source, error: errors.append((source.get('id'), error)),
        )
        expected = {_normalize(title) for title in case['expected_titles']}
        hits = {
            result['source_id']
            for result in results
            if _normalize(result['item'].get('title')) in expected
        }

        for source_id, _error in errors:
            if source_id in stats and media_type in stats[source_id]['media']:
                stats[source_id]['media'][media_type]['errors'] += 1
        for source_id in hits:
            if source_id in stats and media_type in stats[source_id]['media']:
                stats[source_id]['media'][media_type]['hits'] += 1

    failed = []
    for source_id, source_stats in stats.items():
        total_hits = 0
        for media_type, result in source_stats['media'].items():
            total_hits += result['hits']
            if result['checks']:
                print(
                    '%s.%s: %s/%s titres trouvés, %s erreur(s)'
                    % (
                        source_id,
                        media_type,
                        result['hits'],
                        result['checks'],
                        result['errors'],
                    )
                )
        if not source_stats['media']:
            print('%s: aucun workflow de recherche activé' % source_id)
        elif not total_hits:
            failed.append(source_id)

    if not stats:
        print('Aucun fichier de site Generic activé.')
        return 2
    if failed:
        print('Aucun titre de référence trouvé pour : %s' % ', '.join(failed))
        return 1
    print('Au moins un titre de référence a été trouvé pour chaque source testée.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print('Échec des smoke tests Generic : %s' % error, file=sys.stderr)
        sys.exit(2)
