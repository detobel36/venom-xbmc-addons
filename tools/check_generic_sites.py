#!/usr/bin/env python3
"""Run live known-title smoke checks against enabled generic Jexflow configs."""

import argparse
from datetime import datetime, timezone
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


def _safe_error(error):
    """Redact resolver keys and tokens embedded in Jexflow's request URLs."""
    return re.sub(
        r'([?&](?:k|key|token|api_key)=)[^&\s]+',
        r'\1[redacted]',
        str(error),
        flags=re.IGNORECASE,
    )


def _run_workflow(site_id, workflow_name, variables, debug=False):
    errors = []
    results = run_site_workflow(
        site_id,
        workflow_name,
        variables,
        on_error=lambda _source, error: errors.append(error),
    )
    for error in errors:
        if debug:
            print(
                '[DEBUG] %s.%s error: %s'
                % (site_id, workflow_name, _safe_error(error))
            )
    if debug:
        print(
            '[DEBUG] %s.%s returned %s item(s)'
            % (site_id, workflow_name, len(results))
        )
        for index, result in enumerate(results, start=1):
            print(
                '[DEBUG] %s.%s #%s %s'
                % (
                    site_id,
                    workflow_name,
                    index,
                    _debug_result_summary(workflow_name, result),
                )
            )
    return results


def _debug_result_summary(workflow_name, result):
    """Summarize workflow results without resolver keys or playback URLs."""
    if not isinstance(result, dict):
        return repr(result)

    if workflow_name in ('movies', 'series'):
        fields = (
            ('title', 'title'),
            ('year', 'year'),
            ('content_id', 'content_id'),
            ('tmdb_id', 'tmdb_id'),
        )
        return ', '.join(
            '%s=%r' % (label, result.get(key))
            for key, label in fields
            if result.get(key) not in (None, '')
        ) or '(no metadata)'

    if workflow_name == 'series_seasons':
        return 'number=%r title=%r' % (
            result.get('number'),
            result.get('title') or result.get('name'),
        )

    if workflow_name == 'season_episodes':
        return 'episode=%r title=%r episode_id=%r' % (
            result.get('episode_number'),
            result.get('title'),
            result.get('episode_id'),
        )

    if workflow_name in ('movie_providers', 'episode_providers'):
        servers = result.get('servers') or []
        details = [
            'host=%s lang=%s index=%s quality=%s'
            % (
                server.get('host') or '(unknown)',
                server.get('lang') or server.get('language') or '(unknown)',
                server.get('server_index', '(unknown)'),
                server.get('quality') or server.get('resolution') or '(unknown)',
            )
            for server in servers
        ]
        return 'key_present=%s servers=[%s]' % (
            bool(result.get('key')),
            '; '.join(details),
        )

    if workflow_name == 'provider_play':
        playback_url = result.get('play_url') or result.get('url')
        host = urlparse(playback_url).netloc if _is_http_url(playback_url) else None
        return 'ok=%r stale=%r error=%r url_host=%r' % (
            result.get('ok'),
            result.get('stale'),
            _safe_error(result.get('error') or ''),
            host,
        )

    safe_result = {
        key: value
        for key, value in result.items()
        if key.lower() not in ('key', 'token', 'api_key', 'url', 'play_url', 'href')
    }
    if any(key.lower() in ('url', 'play_url', 'href') for key in result):
        playback_url = (
            result.get('play_url') or result.get('url') or result.get('href')
        )
        safe_result['url_host'] = (
            urlparse(playback_url).netloc
            if _is_http_url(playback_url) else None
        )
    return repr(safe_result)


def _is_http_url(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return False
    return parsed.scheme.lower() in ('http', 'https') and bool(parsed.netloc)


def _first_value(*objects, keys):
    """Return the first non-empty value among aliases in result objects."""
    for obj in objects:
        if not isinstance(obj, dict):
            continue
        for key in keys:
            value = obj.get(key)
            if value not in (None, ''):
                return value
    return None


def _workflow_options(source_id):
    for source in load_site_configs(CONFIG_DIR):
        if source.get('id') == source_id:
            return source.get('workflow_options', {})
    return {}


def _resolve_video_url(
    source_id, media_type, item, debug=False, metadata_out=None, host_filter=None
):
    title = item.get('title') or '(untitled)'
    season_number = None
    episode = None
    metadata_out = metadata_out if metadata_out is not None else {}
    metadata_out.update({
        'title': title,
        'year': item.get('year'),
        'search_found': True,
        'seasons_found': None,
        'season_count': None,
        'episodes_found': None,
        'episode_count': None,
        'providers_found': None,
        'provider_count': 0,
        'server_count': 0,
        'provider_url_found': None,
        'languages': [],
    })
    if debug:
        print(
            '[DEBUG] %s.%s matched title=%r year=%s content_id=%s tmdb_id=%s'
            % (
                source_id,
                media_type,
                title,
                item.get('year') or '(unknown)',
                item.get('content_id') or '(none)',
                item.get('tmdb_id') or '(none)',
            )
        )

    if media_type == 'movies':
        provider_results = _run_workflow(
            source_id,
            'movie_providers',
            {
                'tmdb_id': item.get('tmdb_id'),
                'content_id': item.get('content_id'),
                'title': encode_query(title),
                'year': item.get('year'),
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
        metadata_out.update({
            'seasons_found': bool(seasons),
            'season_count': len(seasons),
        })
        if not seasons:
            return None

        season = min(
            seasons,
            key=lambda value: _sort_number(value.get('number')),
        )
        season_number = season.get('number')
        metadata_out['season'] = season_number
        if debug:
            print('[DEBUG] %s: testing season %s' % (source_id, season_number))
        episodes = _run_workflow(
            source_id,
            'season_episodes',
            {
                'content_id': item.get('content_id'),
                'season_number': season_number,
                'season_id': season.get('season_id'),
                'season_url': season.get('url'),
            },
            debug,
        )
        metadata_out.update({
            'episodes_found': bool(episodes),
            'episode_count': len(episodes),
        })
        if not episodes:
            return None

        episode = min(
            episodes,
            key=lambda value: _sort_number(value.get('episode_number')),
        )
        episode_number = episode.get('episode_number')
        # Some sites expose episode metadata keyed by number but omit that key
        # from their extracted record; these workflows target episode one.
        if episode_number in (None, ''):
            episode_number = 1
        metadata_out.update({
            'episode': episode_number,
            'episode_title': episode.get('title'),
        })
        if debug:
            print(
                '[DEBUG] %s: testing episode S%sE%s (%s)'
                % (
                    source_id,
                    season_number,
                    episode_number,
                    episode.get('title') or '(untitled)',
                )
            )
        provider_results = _run_workflow(
            source_id,
            'episode_providers',
            {
                'season_number': season_number,
                'episode_number': episode_number,
                'episode_id': episode.get('episode_id'),
                'season_id': season.get('season_id'),
                'season_url': season.get('url'),
                'title': encode_query(title),
            },
            debug,
        )
        workflow_options = _workflow_options(source_id)
        if (
            workflow_options.get('episode_providers')
            == 'indexed_by_episode_number'
        ):
            episode_index = _sort_number(episode_number) - 1
            provider_results = (
                [provider_results[episode_index]]
                if 0 <= episode_index < len(provider_results)
                else []
            )

    if not provider_results:
        metadata_out['providers_found'] = False
        metadata_out['provider_url_found'] = False
        if debug:
            print(
                '[DEBUG] %s.%s provider resolution returned no records'
                % (source_id, media_type)
            )
        return None

    workflow_options = _workflow_options(source_id)
    unsupported_hosts = workflow_options.get('unsupported_hosts', [])
    servers = [
        server
        for provider in provider_results
        for server in (provider.get('servers') or [])
        if not any(
            unsupported.lower() in (
                str(server.get('host') or server.get('url') or '').lower()
            )
            for unsupported in unsupported_hosts
        )
    ]
    languages = []
    for server in servers:
        language = _first_value(server, keys=('lang', 'language'))
        if language and language not in languages:
            languages.append(language)
    metadata_out.update({
        'provider_count': len(provider_results),
        'server_count': len(servers),
        'providers_found': True,
        'provider_url_found': False,
        'languages': languages,
    })

    first_valid = None
    for provider in provider_results:
        for server in provider.get('servers') or []:
            host = server.get('host') or '(unknown host)'
            direct_url = server.get('play_url') or server.get('url') or ''
            if any(
                unsupported.lower()
                in (host + ' ' + str(direct_url)).lower()
                for unsupported in unsupported_hosts
            ):
                continue
            if (
                host_filter
                and host_filter.lower() not in host.lower()
            ):
                if debug:
                    print(
                        '[DEBUG] skip host=%s (does not match --host %r)'
                        % (host, host_filter)
                    )
                continue
            language = server.get('lang') or ''
            metadata_out.update({
                'host': host,
                'language': _first_value(
                    server, provider, keys=('lang', 'language')
                ),
                'quality': _first_value(
                    server, provider,
                    keys=('quality', 'resolution', 'video_quality')
                ),
            })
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
            if _is_http_url(direct_url):
                # Some sites expose each hoster's embed URL in the provider
                # response instead of requiring a second key/index lookup.
                playback_results = [{'play_url': direct_url}]
            else:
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
                    playback_host = (
                        urlparse(playback_url).netloc
                        if _is_http_url(playback_url) else '(none)'
                    )
                    print(
                        '[DEBUG] %s host=%s playback HTTP(S)=%s URL-host=%s'
                        % (
                            source_id,
                            host,
                            'yes' if valid_url else 'no',
                            playback_host,
                        )
                    )
                if valid_url and first_valid is None:
                    first_valid = {
                        'host': host,
                        'url': valid_url,
                        'title': title,
                        'year': _first_value(item, keys=('year',)),
                        'season': season_number,
                        'episode': episode_number if episode else None,
                        'episode_title': episode.get('title') if episode else None,
                        'language': _first_value(
                            server, provider, playback,
                            keys=('lang', 'language'),
                        ),
                        'quality': _first_value(
                            playback, server, provider,
                            keys=('quality', 'resolution', 'video_quality'),
                        ),
                    }
                    metadata_out.update({
                        key: value
                        for key, value in first_valid.items()
                        if key != 'url'
                    })
                    metadata_out['provider_url_found'] = True
                    return first_valid
    return first_valid


def _item_identity(item):
    for key in ('content_id', 'url', 'slug'):
        value = item.get(key)
        if value not in (None, ''):
            return key, str(value)
    return 'title', _normalize(item.get('title'))


def _check_label(ok):
    if ok is None:
        return '—'
    return '✓' if ok else '✗'


def _print_candidate_report(source_id, media_type, item, details, video):
    title = item.get('title') or '(sans titre)'
    media_label = 'Film' if media_type == 'movies' else 'Série'
    found_verb = 'trouvé' if media_type == 'movies' else 'trouvée'
    print('[%s] %s — %s' % (source_id, media_label, title))
    print(
        '  %s %s %s'
        % (
            _check_label(details.get('search_found')),
            media_label,
            found_verb,
        )
    )
    if media_type == 'series':
        seasons = details.get('seasons_found')
        episodes = details.get('episodes_found')
        season_info = (
            ' (%s)' % details.get('season_count')
            if seasons else ''
        )
        episode_info = ''
        if episodes:
            episode_info = ' (S%sE%s)' % (
                details.get('season') or '?',
                details.get('episode') or '?',
            )
        print(
            '  %s Saisons trouvées%s'
            % (_check_label(seasons), season_info)
        )
        print(
            '  %s Épisodes %s%s'
            % (
                _check_label(episodes),
                'trouvés' if episodes is not None else 'non testés',
                episode_info,
            )
        )

    providers_found = details.get('providers_found', False)
    provider_info = ''
    if providers_found:
        provider_count = details.get('provider_count', 0)
        server_count = details.get('server_count', 0)
        provider_word = 'provider' if provider_count == 1 else 'providers'
        server_word = 'serveur' if server_count == 1 else 'serveurs'
        provider_info = ' (%s %s, %s %s)' % (
            provider_count,
            provider_word,
            server_count,
            server_word,
        )
    print(
        '  %s Liste des providers %s%s'
        % (
            _check_label(providers_found),
            'trouvée' if providers_found is not None else 'non testée',
            provider_info,
        )
    )
    url_found = details.get('provider_url_found')
    if video and _is_http_url(video.get('url')):
        url_found = True
    url_info = ' (%s)' % video.get('host') if url_found else ''
    print(
        '  %s URL provider %s%s'
        % (
            _check_label(url_found),
            'trouvée' if url_found is not None else 'non testée',
            url_info,
        )
    )
    if url_found and video and video.get('url'):
        print('  URL de lecture : %s' % video['url'])

    metadata = [
        '%s titre : %s'
        % (
            _check_label(bool(title and title != '(sans titre)')),
            title,
        ),
    ]
    year = details.get('year') or item.get('year')
    metadata.append(
        '%s année : %s' % (_check_label(bool(year)), year or 'non fournie')
    )
    if media_type == 'series':
        season = details.get('season')
        episode = details.get('episode')
        metadata.append(
            '%s saison/épisode : %s'
            % (
                _check_label(season is not None and episode is not None),
                (
                    'S%sE%s' % (season, episode)
                    if season is not None and episode is not None
                    else 'non fournis'
                ),
            )
        )

    language = details.get('language')
    languages = details.get('languages') or []
    if language:
        languages = [language]
    metadata.append(
        '%s langue : %s'
        % (
            _check_label(bool(languages)),
            ', '.join(str(value) for value in languages) or 'non fournie',
        )
    )
    quality = details.get('quality')
    metadata.append(
        '%s qualité : %s'
        % (
            _check_label(bool(quality) if quality else None),
            quality or 'non fournie',
        )
    )
    print('  Métadonnées : %s' % ' | '.join(metadata))


def _print_no_candidate_report(source_id, media_type, query):
    media_label = 'Film' if media_type == 'movies' else 'Série'
    found_verb = 'trouvé' if media_type == 'movies' else 'trouvée'
    print('[%s] %s — %s' % (source_id, media_label, query))
    print('  ✗ %s %s' % (media_label, found_verb))
    if media_type == 'series':
        print('  — Saisons non testées')
        print('  — Épisodes non testés')
    print('  — Liste des providers non testée')
    print('  — URL provider non testée')


def _resolve_candidate_items(
    source_id, media_type, candidates, debug=False, host_filter=None
):
    last_item = None
    last_metadata = {}
    for index, item in enumerate(candidates, start=1):
        title = item.get('title') or '(untitled)'
        if debug:
            print(
                '[DEBUG] %s.%s: candidate %s/%s %r'
                % (source_id, media_type, index, len(candidates), title)
            )
        metadata = {}
        video = _resolve_video_url(
            source_id,
            media_type,
            item,
            debug=debug,
            metadata_out=metadata,
            host_filter=host_filter,
        )
        _print_candidate_report(
            source_id, media_type, item, metadata, video
        )
        last_item = item
        last_metadata = metadata
        if video:
            return video, item, metadata, index
    return None, last_item, last_metadata, len(candidates)


def _search_one_site(source, media_type, query, debug=False):
    errors = []
    items = run_site_workflow(
        source['id'],
        media_type,
        {
            'query': encode_query(query),
            'query_form': query,
            'query_text': query,
        },
        on_error=lambda _source, error: errors.append(error),
    )
    if debug:
        print(
            '[DEBUG] %s.%s search query=%r returned %s item(s)'
            % (source['id'], media_type, query, len(items))
        )
    return [
        {
            'source_id': source['id'],
            'source_name': source.get('label', source['id']),
            'item': item,
        }
        for item in items
        if isinstance(item, dict)
    ], errors


def _matches_expected_title(title, expected, allow_contains=False):
    normalized = _normalize(title)
    if normalized in expected:
        return True
    return allow_contains and any(value in normalized for value in expected)


def _sort_number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _read_previous_report(path):
    if not path or not os.path.isfile(path):
        return {}
    with open(path, 'r') as report_file:
        return json.load(report_file)


def _feature_status(current, previous, previous_failure_since, run_date):
    if current is None:
        return {
            'status': 'not_tested',
            'change': 'not_tested',
            'failure_since': None,
        }
    if current:
        return {
            'status': 'passed',
            'change': (
                'recovered' if previous == 'failed'
                else ('unchanged' if previous == 'passed' else 'new')
            ),
            'failure_since': None,
        }
    return {
        'status': 'failed',
        'change': (
            'still_failed' if previous == 'failed'
            else ('regression' if previous == 'passed' else 'new')
        ),
        'failure_since': (
            previous_failure_since if previous == 'failed' else run_date
        ),
    }


def _make_report(
    stats, matched_items, resolved_items, previous_report, metadata_items=None
):
    metadata_items = metadata_items or {}
    generated_at = datetime.now(timezone.utc).replace(microsecond=0)
    run_date = generated_at.date().isoformat()
    previous_providers = previous_report.get('providers', {})
    providers = {}

    for source_id, source_stats in stats.items():
        media_report = {}
        previous_media = previous_providers.get(source_id, {}).get('media', {})
        for media_type in ('movies', 'series'):
            if media_type not in source_stats['media']:
                media_report[media_type] = {
                    'status': 'not_configured',
                    'search': 'not_configured',
                    'playback': 'not_configured',
                    'ok': None,
                    'metadata': {},
                    'failure_since': None,
                }
                continue

            item = matched_items[source_id].get(media_type)
            resolved = resolved_items.get((source_id, media_type))
            search_ok = item is not None
            playback_ok = resolved is not None
            ok = search_ok and playback_ok
            old_result = previous_media.get(media_type, {})
            old_generated_at = previous_report.get('generated_at') or run_date
            old_failure_since = (
                old_result.get('failure_since') or old_generated_at[:10]
            )
            previous_search = old_result.get('search')
            previous_playback = old_result.get('playback')
            if previous_search not in ('passed', 'failed'):
                previous_search = (
                    'passed' if old_result.get('ok') is True else
                    ('failed' if old_result.get('ok') is False else None)
                )
            if previous_playback == 'not_tested':
                previous_playback = None
            elif previous_playback not in ('passed', 'failed'):
                previous_playback = (
                    'passed' if old_result.get('ok') is True else
                    ('failed' if old_result.get('ok') is False else None)
                )
            search_tracking = _feature_status(
                search_ok,
                previous_search,
                old_result.get('search_failure_since') or old_failure_since,
                run_date,
            )
            playback_tracking = _feature_status(
                playback_ok if search_ok else None,
                previous_playback,
                old_result.get('playback_failure_since') or old_failure_since,
                run_date,
            )
            failure_since = None
            if not ok:
                if old_result.get('ok') is False:
                    failure_since = (
                        old_result.get('failure_since') or old_generated_at[:10]
                    )
                else:
                    failure_since = run_date
            if old_result.get('ok') is False and ok:
                change = 'recovered'
            elif old_result.get('ok') is True and not ok:
                change = 'regression'
            elif old_result.get('ok') is False and not ok:
                change = 'still_failed'
            elif old_result.get('ok') is True and ok:
                change = 'unchanged'
            else:
                change = 'new'

            metadata_source = resolved or metadata_items.get(
                (source_id, media_type), {}
            )
            if metadata_source:
                metadata = {
                    key: metadata_source.get(key)
                    for key in (
                        'title', 'year', 'season', 'episode',
                        'episode_title', 'language', 'quality', 'host',
                    )
                    if metadata_source.get(key) not in (None, '')
                }
            elif item:
                metadata = {
                    key: item.get(key)
                    for key in ('title', 'year')
                    if item.get(key) not in (None, '')
                }
            else:
                metadata = {}

            media_report[media_type] = {
                'status': 'passed' if ok else 'failed',
                'search': 'passed' if search_ok else 'failed',
                'playback': (
                    'passed' if playback_ok
                    else ('failed' if search_ok else 'not_tested')
                ),
                'ok': ok,
                'change': change,
                'metadata': metadata,
                'failure_since': failure_since,
                'search_change': search_tracking['change'],
                'search_failure_since': search_tracking['failure_since'],
                'playback_change': playback_tracking['change'],
                'playback_failure_since': playback_tracking['failure_since'],
            }

        providers[source_id] = {
            'label': source_stats['label'],
            'media': media_report,
        }

    return {
        'generated_at': generated_at.isoformat(),
        'providers': providers,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Teste les recherches et les résolutions vidéo des sites Generic.'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help=(
            'affiche les résultats intermédiaires; masque les clés'
        ),
    )
    parser.add_argument(
        '--report-json',
        help='écrit le rapport JSON complet à cet emplacement',
    )
    parser.add_argument(
        '--previous-report',
        help='compare avec le rapport précédent pour suivre la date de début des échecs',
    )
    parser.add_argument(
        '--site',
        help='limite les tests à un provider, par exemple coflix',
    )
    parser.add_argument(
        '--media',
        choices=('movies', 'series'),
        help='limite les tests aux films ou aux séries',
    )
    parser.add_argument(
        '--title',
        help='teste ce titre au lieu de la liste de référence (nécessite --media)',
    )
    parser.add_argument(
        '--host',
        help='ne teste que les serveurs dont le nom contient cette valeur, ex. Vidmoly',
    )
    args = parser.parse_args(argv)
    if args.title and not args.media:
        parser.error('--title requires --media movies or --media series')
    if args.report_json and (args.site or args.media or args.title or args.host):
        parser.error(
            '--report-json is only supported for a full, unfiltered run'
        )
    previous_report = _read_previous_report(args.previous_report)

    if args.title:
        cases = [{
            'media': args.media,
            'query': args.title,
            'expected_titles': [args.title],
            'match_contains': True,
        }]
    else:
        with open(CASES_PATH, 'r') as cases_file:
            cases = json.load(cases_file)['cases']
        if args.media:
            cases = [case for case in cases if case['media'] == args.media]

    sources = [
        source for source in load_site_configs(CONFIG_DIR)
        if source.get('enabled', False)
    ]
    if args.site:
        sources = [source for source in sources if source.get('id') == args.site]
        if not sources:
            available = ', '.join(
                source.get('id', '(unknown)')
                for source in load_site_configs(CONFIG_DIR)
                if source.get('enabled', False)
            )
            print(
                'Provider inconnu ou désactivé : %s (disponibles : %s)'
                % (args.site, available or '(aucun)')
            )
            return 2
        if args.media and not sources[0].get('workflows', {}).get(args.media):
            print(
                '%s: workflow %s non configuré'
                % (args.site, args.media)
            )
            return 2
    stats = {}
    matched_items = {}
    report_items = {}
    resolved_items = {}
    metadata_items = {}
    for source in sources:
        matched_items[source['id']] = {}
        report_items[source['id']] = {}
        stats[source['id']] = {
            'label': source.get('label', source['id']),
            'media': {},
        }
        for media_type in ('movies', 'series'):
            if (
                (not args.media or media_type == args.media)
                and source.get('workflows', {}).get(media_type)
            ):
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
        if args.site:
            results = []
            for source in available_sources:
                site_results, site_errors = _search_one_site(
                    source,
                    media_type,
                    case['query'],
                    debug=args.debug,
                )
                results.extend(site_results)
                errors.extend(
                    (source['id'], error) for error in site_errors
                )
        else:
            results = search(
                media_type,
                case['query'],
                on_error=lambda source, error: errors.append(
                    (source.get('id'), error)
                ),
            )
        if args.debug:
            for source_id, error in errors:
                print(
                    '[DEBUG] %s.%s search error: %s'
                    % (source_id, media_type, _safe_error(error))
                )
            for index, result in enumerate(results, start=1):
                print(
                    '[DEBUG] %s.%s search result #%s: %s'
                    % (
                        result['source_id'],
                        media_type,
                        index,
                        _debug_result_summary(media_type, result['item']),
                    )
                )
        expected = {_normalize(title) for title in case['expected_titles']}
        hits = {
            result['source_id']
            for result in results
            if _matches_expected_title(
                result['item'].get('title'),
                expected,
                allow_contains=case.get('match_contains', False),
            )
        }
        for result in results:
            result_title = result['item'].get('title')
            if _matches_expected_title(
                result_title,
                expected,
                allow_contains=case.get('match_contains', False),
            ):
                candidates = matched_items[result['source_id']].setdefault(
                    media_type, []
                )
                identity = _item_identity(result['item'])
                if all(
                    _item_identity(candidate) != identity
                    for candidate in candidates
                ):
                    candidates.append(result['item'])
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
            if result['checks'] and args.debug:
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
            if args.media and media_type != args.media:
                continue
            candidates = matched_items[source_id].get(media_type, [])
            if not candidates:
                messages = []
                for case in cases:
                    if case['media'] == media_type:
                        _print_no_candidate_report(
                            source_id, media_type, case['query']
                        )
                        messages.append(case['query'])
                message = (
                    'no known-title match; cannot check playback (%s)'
                    % ', '.join(messages)
                )
                e2e_failures.append((source_id, media_type, message))
                continue

            video, item, metadata, attempts = _resolve_candidate_items(
                source_id,
                media_type,
                candidates,
                debug=args.debug,
                host_filter=args.host,
            )
            report_items[source_id][media_type] = item
            metadata_items[(source_id, media_type)] = metadata
            if video:
                resolved_items[(source_id, media_type)] = video
            else:
                message = (
                    'no HTTP(S) playback URL returned after trying %s '
                    'candidate(s)' % attempts
                )
                e2e_failures.append((source_id, media_type, message))

    report = _make_report(
        stats,
        report_items,
        resolved_items,
        previous_report,
        metadata_items,
    )
    if args.report_json:
        report_directory = os.path.dirname(os.path.abspath(args.report_json))
        if not os.path.isdir(report_directory):
            os.makedirs(report_directory)
        with open(args.report_json, 'w') as report_file:
            json.dump(report, report_file, indent=2, ensure_ascii=False)
            report_file.write('\n')
        print('Rapport JSON écrit dans %s' % args.report_json)

    if not stats:
        print('Aucun fichier de site Generic activé.')
        if args.report_json:
            return 0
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
        if args.report_json:
            return 0
        return 1
    if args.title:
        scope = args.site or 'all providers'
        print(
            'Recherche et résolution vidéo réussies pour %s (%s : %s).'
            % (scope, args.media, args.title)
        )
    elif args.site or args.media or args.host:
        print('Recherche et résolution vidéo réussies pour les filtres sélectionnés.')
    else:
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
