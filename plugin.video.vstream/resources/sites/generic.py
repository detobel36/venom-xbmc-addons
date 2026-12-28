# -*- coding: utf-8 -*-
# Jexflow-backed generic search provider.

from resources.lib.comaddon import VSlog, window
from resources.lib.generic_search import (
    encode_query,
    load_site_configs,
    run_site_workflow,
    search,
)
from resources.lib.gui.gui import cGui
from resources.lib.gui.hoster import cHosterGui
from resources.lib.handler.inputParameterHandler import cInputParameterHandler
from resources.lib.handler.outputParameterHandler import cOutputParameterHandler
from resources.lib.util import Unquote


SITE_IDENTIFIER = 'generic'
SITE_NAME = 'Generic (Jexflow)'
SITE_DESC = 'Recherche de films et séries depuis des configurations Jexflow'
URL_MAIN = ''

# Le moteur de recherche global appelle ces fonctions avec le texte recherché.
URL_SEARCH_MOVIES = ('', 'showMovies')
URL_SEARCH_SERIES = ('', 'showSeries')
FUNCTION_SEARCH = 'showMovies'
MOVIE_MOVIE = (True, 'showMenuMovies')
SERIE_SERIES = (True, 'showMenuSeries')


def showMenuMovies():
    _show_search_menu('films')


def showMenuSeries():
    _show_search_menu('séries')


def _show_search_menu(media_label):
    gui = cGui()
    gui.addText(
        SITE_IDENTIFIER,
        'Generic utilise la recherche globale vStream pour chercher des %s.'
        % media_label,
    )
    gui.setEndOfDirectory()


def showMovies(sSearch=''):
    _show_search(sSearch, 'movies')


def showSeries(sSearch=''):
    _show_search(sSearch, 'series')


def _show_search(search_text, media_type):
    gui = cGui()

    def end_directory_if_needed():
        # During global search, cSearch owns the Kodi directory handle and
        # closes it after all providers have finished.
        if window(10101).getProperty('search') != 'true':
            gui.setEndOfDirectory()

    def log_source_error(source, error):
        VSlog('Generic / %s: search failed (%s)' % (source.get('id', 'unknown'), error))

    try:
        # vStream passes a URL-escaped query to each site search function.
        results = search(
            media_type, Unquote(search_text), on_error=log_source_error
        )
    except Exception as error:
        VSlog('Generic: unable to load search configurations (%s)' % error)
        end_directory_if_needed()
        return

    for result in results:
        item = result['item']
        title = item.get('title')
        site_url = item.get('url')
        if not title or not site_url:
            VSlog(
                'Generic / %s: ignored a result without title or url'
                % result['source_id']
            )
            continue

        source_name = result['source_name']
        display_title = '[%s] %s' % (source_name, title)
        poster = item.get('poster', '')
        description = item.get('description', '')
        year = item.get('year', '')

        output = cOutputParameterHandler()
        output.addParameter('siteUrl', site_url)
        output.addParameter('genericTitle', title)
        output.addParameter('genericSource', source_name)
        output.addParameter('genericMediaType', media_type)
        output.addParameter('genericYear', year)
        output.addParameter('genericDescription', description)
        output.addParameter('genericSiteId', result['source_id'])
        output.addParameter('genericSlug', item.get('slug', ''))
        output.addParameter('genericContentId', item.get('content_id', ''))
        output.addParameter('genericTmdbId', item.get('tmdb_id', ''))
        output.addParameter('genericPoster', poster)
        output.addParameter('sMovieTitle', title)
        output.addParameter('sDesc', description)
        output.addParameter('sThumb', poster)
        output.addParameter('sTmdbId', item.get('tmdb_id', ''))
        output.addParameter('sYear', year)

        if media_type == 'movies':
            gui.addMovie(
                SITE_IDENTIFIER, 'showDetails', display_title, poster, poster,
                description, output,
            )
        else:
            gui.addTV(
                SITE_IDENTIFIER, 'showDetails', display_title, poster, poster,
                description, output,
            )
    end_directory_if_needed()


def _read_context():
    params = cInputParameterHandler()
    names = (
        'siteUrl', 'genericSiteId', 'genericTitle', 'genericSource',
        'genericMediaType',
        'genericDescription', 'genericPoster', 'genericYear', 'genericSlug',
        'genericContentId', 'genericTmdbId', 'genericSeasonNumber',
        'genericSeasonId', 'genericSeasonUrl', 'genericEpisodeId',
        'genericEpisodeNumber', 'genericEpisodeTitle', 'genericKey',
        'genericServerIndex',
        'genericDirectUrl',
    )
    return dict((name, params.getValue(name)) for name in names)


def _run_site_workflow(context, workflow_name, variables):
    def log_workflow_error(source, error):
        VSlog(
            'Generic / %s / %s: workflow failed (%s)'
            % (source.get('id', 'unknown'), workflow_name, error)
        )

    return run_site_workflow(
        context.get('genericSiteId'),
        workflow_name,
        variables,
        on_error=log_workflow_error,
    )


def _new_output(context):
    output = cOutputParameterHandler()
    for name, value in context.items():
        output.addParameter(name, value)
    display_title = (
        context.get('genericEpisodeTitle') or context.get('genericTitle')
    )
    output.addParameter('sMovieTitle', display_title)
    output.addParameter('sDesc', context.get('genericDescription'))
    output.addParameter('sThumb', context.get('genericPoster'))
    output.addParameter('sTmdbId', context.get('genericTmdbId'))
    output.addParameter('sYear', context.get('genericYear'))
    output.addParameter('sSeason', context.get('genericSeasonNumber'))
    output.addParameter('sEpisode', context.get('genericEpisodeNumber'))
    output.addParameter(
        'sCat',
        '8' if context.get('genericMediaType') == 'series' else '5',
    )
    return output


def _show_message(message):
    gui = cGui()
    gui.addText(SITE_IDENTIFIER, message)
    gui.setEndOfDirectory()


def showDetails():
    """Open movie providers or the season list for a series result."""
    context = _read_context()
    if context.get('genericMediaType') == 'movies':
        showMovieProviders(context)
    else:
        showSeriesSeasons(context)


def showMovieProviders(context=None):
    context = context or _read_context()
    results = _run_site_workflow(
        context,
        'movie_providers',
        {
            'tmdb_id': context.get('genericTmdbId'),
            'content_id': context.get('genericContentId'),
        },
    )
    _display_providers(results, context)


def showSeriesSeasons(context=None):
    context = context or _read_context()
    results = _run_site_workflow(
        context,
        'series_seasons',
        {'series_slug': context.get('genericSlug')},
    )

    if not results:
        return _show_message(
            '[COLOR olive]Aucune saison trouvée (ou workflow non configuré).[/COLOR]'
        )

    gui = cGui()
    results.sort(key=lambda season: _sort_number(season.get('number')))
    for season in results:
        season_number = season.get('number')
        output_context = dict(context)
        output_context['genericSeasonNumber'] = season_number
        output_context['genericSeasonId'] = season.get('season_id')
        output_context['genericSeasonUrl'] = season.get('url')
        output = _new_output(output_context)
        output.addParameter(
            'siteUrl',
            season.get('url') or context.get('siteUrl'),
        )
        title = context.get('genericTitle') or ''
        label = '%s - Saison %s' % (title, season_number)
        gui.addSeason(
            SITE_IDENTIFIER, 'showEpisodes', label,
            context.get('genericPoster', ''), context.get('genericPoster', ''),
            context.get('genericDescription', ''), output,
        )
    gui.setEndOfDirectory()


def showEpisodes():
    context = _read_context()
    results = _run_site_workflow(
        context,
        'season_episodes',
        {
            'content_id': context.get('genericContentId'),
            'season_number': context.get('genericSeasonNumber'),
            'season_id': context.get('genericSeasonId'),
            'season_url': context.get('genericSeasonUrl'),
        },
    )

    if not results:
        return _show_message(
            '[COLOR olive]Aucun épisode trouvé (ou workflow non configuré).[/COLOR]'
        )

    gui = cGui()
    results.sort(key=lambda episode: _sort_number(episode.get('episode_number')))
    for episode_index, episode in enumerate(results, start=1):
        episode_number = episode.get('episode_number')
        if episode_number in (None, ''):
            episode_number = episode_index
        output_context = dict(context)
        output_context['genericEpisodeId'] = episode.get('episode_id')
        output_context['genericEpisodeNumber'] = episode_number
        title = episode.get('title') or '%s S%02dE%02d' % (
            context.get('genericTitle') or '',
            _sort_number(context.get('genericSeasonNumber')),
            _sort_number(episode_number),
        )
        output_context['genericEpisodeTitle'] = title
        thumbnail = episode.get('poster') or context.get('genericPoster', '')
        description = episode.get('description') or ''
        output_context['genericPoster'] = thumbnail
        output_context['genericDescription'] = description
        output = _new_output(output_context)
        gui.addEpisode(
            SITE_IDENTIFIER, 'showEpisodeProviders', title,
            thumbnail, thumbnail, description, output,
        )
    gui.setEndOfDirectory()


def showEpisodeProviders():
    context = _read_context()
    results = _run_site_workflow(
        context,
        'episode_providers',
        {
            'tmdb_id': context.get('genericTmdbId'),
            'season_number': context.get('genericSeasonNumber'),
            'season_id': context.get('genericSeasonId'),
            'season_url': context.get('genericSeasonUrl'),
            'episode_number': context.get('genericEpisodeNumber'),
            'episode_id': context.get('genericEpisodeId'),
            'lookup_query': (
                'tmdb=%s' % context.get('genericTmdbId')
                if context.get('genericTmdbId')
                else 'title=%s' % encode_query(context.get('genericTitle') or '')
            ),
        },
    )
    workflow_options = _get_workflow_options(context.get('genericSiteId'))
    if workflow_options.get('episode_providers') == 'indexed_by_episode_number':
        episode_index = _sort_number(context.get('genericEpisodeNumber')) - 1
        results = (
            [results[episode_index]]
            if 0 <= episode_index < len(results)
            else []
        )
    _display_providers(results, context)


def _display_providers(results, context):
    if not results:
        return _show_message(
            '[COLOR olive]Aucun fournisseur trouvé (ou workflow non configuré).[/COLOR]'
        )

    resolution = results[0]
    servers = resolution.get('servers') or []
    if not servers:
        return _show_message('[COLOR olive]Aucun fournisseur trouvé.[/COLOR]')

    gui = cGui()
    title = (
        context.get('genericEpisodeTitle') or context.get('genericTitle') or ''
    )
    poster = resolution.get('poster') or context.get('genericPoster', '')
    hoster_gui = cHosterGui()
    displayed = 0
    displayed_direct_hosts = set()
    workflow_options = _get_workflow_options(
        context.get('genericSiteId')
    )
    unsupported_hosts = workflow_options.get('unsupported_hosts', [])

    for server in servers:
        host = server.get('host')
        direct_url = server.get('play_url')
        # A provider entry without a URL needs one additional API/workflow
        # request to obtain the player URL. Do this before creating the
        # playable vStream item, rather than trying to resolve it in a second
        # Generic directory invocation.
        if not direct_url and not server.get('url'):
            play_results = _run_site_workflow(
                context,
                'provider_play',
                {
                    'key_query': encode_query(
                        resolution.get('key') or context.get('genericKey') or ''
                    ),
                    'server_index': server.get('server_index'),
                },
            )
            if play_results:
                provider = play_results[0]
                if not host:
                    host = provider.get('host')
                direct_url = (
                    provider.get('play_url')
                    or provider.get('url')
                    or direct_url
                )
        if not direct_url:
            direct_url = server.get('url')
        if not direct_url:
            continue
        if direct_url and not direct_url.startswith(('http://', 'https://')):
            continue
        server_identity = (host or direct_url or '').lower()
        if any(
            unsupported.lower() in server_identity
            for unsupported in unsupported_hosts
        ):
            continue
        hoster = hoster_gui.checkHoster(host) if host else None
        if not hoster and direct_url:
            hoster = hoster_gui.checkHoster(direct_url)
        if not hoster:
            continue
        if direct_url:
            host = host or hoster.getDisplayName()
            normalized_host = str(host).lower()
            if normalized_host in displayed_direct_hosts:
                continue
            displayed_direct_hosts.add(normalized_host)
        language = server.get('lang')
        label = '%s - %s' % (title, host)
        if language:
            label = '%s [%s] - %s' % (title, language, host)

        hoster.setDisplayName(label)
        hoster.setFileName(title)
        hoster_gui.showHoster(gui, hoster, direct_url, poster)
        displayed += 1
    if not displayed:
        return _show_message(
            '[COLOR olive]Aucun fournisseur compatible avec vStream trouvé.[/COLOR]'
        )
    gui.setEndOfDirectory()


def showProvider():
    context = _read_context()
    url = context.get('genericDirectUrl')
    if not url:
        results = _run_site_workflow(
            context,
            'provider_play',
            {
                'key_query': encode_query(context.get('genericKey') or ''),
                'server_index': context.get('genericServerIndex'),
            },
        )
        if not results:
            return _show_message(
                '[COLOR olive]Impossible de récupérer ce fournisseur.[/COLOR]'
            )
        provider = results[0]
        url = provider.get('play_url') or provider.get('url')
    if not url:
        return _show_message('[COLOR olive]Aucun lien disponible pour ce fournisseur.[/COLOR]')

    title = (
        context.get('genericEpisodeTitle') or context.get('genericTitle') or ''
    )
    media_type = context.get('genericMediaType')
    return cHosterGui().playUrlNow(
        url,
        title,
        context.get('genericPoster', ''),
        context.get('siteUrl', ''),
        context.get('genericTmdbId', ''),
        context.get('genericYear', ''),
        context.get('genericSeasonNumber', ''),
        context.get('genericEpisodeNumber', ''),
        context.get('genericDescription', ''),
        '8' if media_type == 'series' else '5',
    )


def _get_workflow_options(site_id):
    for site in load_site_configs():
        if site.get('id') == site_id:
            return site.get('workflow_options', {})
    return {}


def _sort_number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
