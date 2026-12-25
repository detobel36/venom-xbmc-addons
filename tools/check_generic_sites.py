#!/usr/bin/env python3
"""Run live known-title smoke checks against enabled generic Jexflow configs."""

import argparse
import json
import os
import re
import sys
import unicodedata
from urllib.parse import urlparse


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON_ROOT = os.path.join(ROOT, 'plugin.video.vstream')
CONFIG_DIR = os.path.join(ADDON_ROOT, 'resources', 'sites', 'generic')
CASES_PATH = os.path.join(CONFIG_DIR, 'tests', 'search_cases.json')

sys.path.insert(0, ADDON_ROOT)

from resources.lib.generic_search import (  # noqa: E402
    encode_query,
    load_site_configs,
    run_site_workflow,
    search,
)


def _normalize(value):
    value = unicodedata.normalize('NFKD', value or '')
    value = value.encode('ascii', 'ignore').decode('ascii').lower()
    return re.sub(r'[^a-z0-9]+', ' ', value).strip()


def _run_workflow(site_id, workflow_name, variables, debug=False):
    errors = []
    results = run_site_workflow(
        site_id,
        workflow_name,
        variables,
        on_error=lambda _source, error: errors.append(error),
    )
    for error in errors:
        print(
            '[E2E] %s.%s failed: %s'
            % (site_id, workflow_name, error)
        )
    if debug:
        print(
            '[DEBUG] %s.%s returned %s item(s)'
            % (site_id, workflow_name, len(results))
        )
    return results


def _is_http_url(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return False
    return parsed.scheme.lower() in ('http', 'https') and bool(parsed.netloc)


def _resolve_video_url(source_id, media_type, item, debug=False):
    title = item.get('title') or '(untitled)'
    if debug:
        print(
            '[DEBUG] %s.%s matched %r (content URL: %s)'
            % (source_id, media_type, title, item.get('url') or '(none)')
        )

    if media_type == 'movies':
        provider_results = _run_workflow(
            source_id,
            'movie_providers',
            {
                'tmdb_id': item.get('tmdb_id'),
                'content_id': item.get('content_id'),
            },
            debug,
        )
    else:
        seasons = _run_workflow(
            source_id,
            'series_seasons',
            {'series_slug': item.get('slug')},
            debug,
        )
        if not seasons:
            return None

        season = min(
            seasons,
            key=lambda value: _sort_number(value.get('number')),
        )
        season_number = season.get('number')
        if debug:
            print('[DEBUG] %s: testing season %s' % (source_id, season_number))
        episodes = _run_workflow(
            source_id,
            'season_episodes',
            {
                'content_id': item.get('content_id'),
                'season_number': season_number,
            },
            debug,
        )
        if not episodes:
            return None

        episode = min(
            episodes,
            key=lambda value: _sort_number(value.get('episode_number')),
        )
        if debug:
            print(
                '[DEBUG] %s: testing episode S%sE%s (%s)'
                % (
                    source_id,
                    season_number,
                    episode.get('episode_number'),
                    episode.get('title') or '(untitled)',
                )
            )
        tmdb_id = item.get('tmdb_id')
        lookup_query = (
            'tmdb=%s' % tmdb_id
            if tmdb_id
            else 'title=%s' % encode_query(title)
        )
        provider_results = _run_workflow(
            source_id,
            'episode_providers',
            {
                'tmdb_id': tmdb_id,
                'season_number': season_number,
                'episode_number': episode.get('episode_number'),
                'episode_id': episode.get('episode_id'),
                'lookup_query': lookup_query,
            },
            debug,
        )

    if not provider_results:
        return None

    provider = provider_results[0]
    servers = provider.get('servers') or []
    if not servers:
        return None

    first_valid = None
    for server in servers:
        host = server.get('host') or '(unknown host)'
        language = server.get('lang') or ''
        server_index = server.get('server_index')
        if debug:
            print(
                '[DEBUG] %s host=%s%s index=%s'
                % (
                    source_id,
                    host,
                    (' language=' + language) if language else '',
                    server_index,
                )
            )
        playback_results = _run_workflow(
            source_id,
            'provider_play',
            {
                'key_query': encode_query(provider.get('key') or ''),
                'server_index': server_index,
            },
            debug,
        )
        for playback in playback_results:
            playback_url = playback.get('play_url') or playback.get('url')
            valid_url = playback_url if _is_http_url(playback_url) else None
            if debug:
                print(
                    '[DEBUG] %s host=%s playback URL: %s'
                    % (source_id, host, playback_url or '(none)')
                )
            if valid_url and first_valid is None:
                first_valid = {
                    'host': host,
                    'url': valid_url,
                    'title': title,
                }
                if not debug:
                    return first_valid
    return first_valid


def _sort_number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Run live known-title smoke checks against Generic sites.'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help=(
            'show content URLs and detailed provider/playback results; the '
            'end-to-end playback checks also run without this option'
        ),
    )
    args = parser.parse_args(argv)

    with open(CASES_PATH, 'r') as cases_file:
        cases = json.load(cases_file)['cases']

    sources = [
        source for source in load_site_configs(CONFIG_DIR)
        if source.get('enabled', False)
    ]
    stats = {}
    matched_items = {}
    for source in sources:
        matched_items[source['id']] = {}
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
        for result in results:
            result_title = _normalize(result['item'].get('title'))
            if result_title in expected:
                matched_items[result['source_id']].setdefault(
                    media_type, result['item']
                )
        if args.debug:
            seen = set()
            for result in results:
                result_title = _normalize(result['item'].get('title'))
                key = (result['source_id'], result_title)
                if result_title in expected and key not in seen:
                    print(
                        '[DEBUG] %s.%s query=%r matched title=%r, content URL=%s'
                        % (
                            result['source_id'],
                            media_type,
                            case['query'],
                            result['item'].get('title') or '(untitled)',
                            result['item'].get('url') or '(none)',
                        )
                    )
                    seen.add(key)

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

    e2e_failures = []
    for source in sources:
        source_id = source['id']
        for media_type in ('movies', 'series'):
            if not source.get('workflows', {}).get(media_type):
                continue
            item = matched_items[source_id].get(media_type)
            if not item:
                message = 'no known-title match; cannot check playback'
                print('[E2E] %s.%s FAIL: %s' % (source_id, media_type, message))
                e2e_failures.append((source_id, media_type, message))
                continue

            title = item.get('title') or '(untitled)'
            print(
                '[E2E] %s.%s: resolving a real playback URL for %r'
                % (source_id, media_type, title)
            )
            video = _resolve_video_url(
                source_id,
                media_type,
                item,
                debug=args.debug,
            )
            if video:
                print(
                    '[E2E] %s.%s PASS: host=%s, HTTP(S) video URL=%s'
                    % (source_id, media_type, video['host'], video['url'])
                )
            else:
                message = 'no HTTP(S) playback URL returned by provider_play'
                print('[E2E] %s.%s FAIL: %s' % (source_id, media_type, message))
                e2e_failures.append((source_id, media_type, message))

    if not stats:
        print('Aucun fichier de site Generic activé.')
        return 2
    if failed or e2e_failures:
        if failed:
            print('Aucun titre de référence trouvé pour : %s' % ', '.join(failed))
        if e2e_failures:
            failed_e2e = ', '.join(
                '%s.%s' % (source_id, media_type)
                for source_id, media_type, _message in e2e_failures
            )
            print('Échec du test E2E vidéo pour : %s' % failed_e2e)
        return 1
    print(
        'Les recherches et les résolutions vidéo E2E ont réussi pour '
        'chaque workflow de recherche activé.'
    )
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print('Échec des smoke tests Generic : %s' % error, file=sys.stderr)
        sys.exit(2)
