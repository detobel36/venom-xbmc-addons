"""Offline contract tests for the Jexflow workflows used by the generic site."""

import base64
import json
import os
import sys
import unittest

ADDON_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), 'plugin.video.vstream'
)
SITES_DIR = os.path.join(
    ADDON_ROOT, 'resources', 'sites', 'generic', 'sites'
)
sys.path.insert(0, ADDON_ROOT)

try:
    from jexflow import Scraper
    from jexflow.config import ConfigLoader
    from jexflow.http import HTTPResponse
except Exception:
    Scraper = None
    ConfigLoader = None
    HTTPResponse = None

from resources.lib.generic_search import (  # noqa: E402
    load_site_configs,
    run_site_workflow,
)


class FixtureHTTPClient:
    def __init__(self, response_data):
        self.response_data = response_data
        self.requests = []

    def send(self, request):
        self.requests.append(request)
        return HTTPResponse(
            status_code=200,
            text=json.dumps(self.response_data),
            headers={'content-type': 'application/json'},
        )

    def close(self):
        pass


class FixtureRouterHTTPClient:
    def __init__(self, routes):
        self.routes = routes
        self.requests = []

    def send(self, request):
        self.requests.append(request)
        for marker, response_data in self.routes:
            if marker in request.url:
                if isinstance(response_data, str):
                    response_text = response_data
                    content_type = 'text/html'
                else:
                    response_text = json.dumps(response_data)
                    content_type = 'application/json'
                return HTTPResponse(
                    status_code=200,
                    text=response_text,
                    headers={'content-type': content_type},
                )
        raise AssertionError('No fixture route for %s' % request.url)

    def close(self):
        pass


@unittest.skipIf(Scraper is None, 'Install Jexflow to run workflow contract tests.')
class GenericJexflowWorkflowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coflix = next(
            site for site in load_site_configs()
            if site.get('id') == 'coflix'
        )
        cls.french_stream = next(
            site for site in load_site_configs()
            if site.get('id') == 'french_stream_clone'
        )

    def run_workflow(self, name, response, variables):
        workflow = self.coflix['workflows'][name]
        workflow = ConfigLoader.load_from_dict(
            workflow, base_dir=SITES_DIR
        )
        workflow['variables'].update(
            (key, str(value)) for key, value in variables.items()
        )
        self.http_client = FixtureHTTPClient(response)
        return Scraper(
            workflow,
            http_client=self.http_client,
        ).run()

    def test_include_fragment_is_not_loaded_as_a_generic_site(self):
        self.assertNotIn(
            '_lecteurvideo',
            [site.get('id') for site in load_site_configs()],
        )

    def test_movie_search_maps_metadata_and_filters_non_title_matches(self):
        results = self.run_workflow(
            'movies',
            [
                {
                    'titles': {'name': 'Inception'},
                    'TMDbId': '27205',
                    '_meta': {'id': 12, 'slug': 'inception'},
                    'link': 'https://example.test/12',
                    'images': {'poster': 'https://example.test/poster.jpg'},
                    'releaseDate': '2010-07-15',
                    'overview': 'A dream heist.',
                },
                {
                    'titles': {'name': 'Close to You'},
                    'TMDbId': '1139467',
                    '_meta': {'id': 13, 'slug': 'close-to-you'},
                    'link': 'https://example.test/13',
                    'images': {'poster': ''},
                    'releaseDate': '2024-08-16',
                    'overview': 'This synopsis mentions Inception.',
                },
            ],
            {'query': 'Inception', 'query_text': 'Inception'},
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['title'], 'Inception')
        self.assertEqual(results[0]['year'], '2010')
        self.assertEqual(results[0]['tmdb_id'], '27205')
        self.assertEqual(results[0]['content_id'], 12)

    def test_movie_provider_workflow_extracts_provider_metadata(self):
        results = self.run_workflow(
            'movie_providers',
            {
                'ok': True,
                'key': 'provider-token',
                'poster': 'https://example.test/poster.jpg',
                'servers': [{'host': 'example-hoster', 'lang': 'VF', 'i': 3}],
            },
            {
                'tmdb_id': '27205',
                'content_id': '12062',
            },
        )

        self.assertEqual(
            self.http_client.requests[0].url,
            'https://coflix.red/wp-json/coflix/v1/resolve?'
            'tmdb=27205&type=movies&pid=12062',
        )
        self.assertEqual(results[0]['key'], 'provider-token')
        self.assertEqual(
            results[0]['servers'],
            [{'host': 'example-hoster', 'lang': 'VF', 'server_index': 3}],
        )

    def test_series_seasons_and_episode_filter_workflows(self):
        seasons = self.run_workflow(
            'series_seasons',
            {'serie': {'seasons': [{'number': 1}, {'number': 2}]}},
            {'series_slug': 'breaking-bad'},
        )
        episodes = self.run_workflow(
            'season_episodes',
            [
                {
                    'id': 101,
                    'name': 'Breaking Bad 1x1',
                    'season_number': 1,
                    'episode_number': 1,
                    'thumbnail_url': '',
                    'description': '',
                },
                {
                    'id': 102,
                    'name': 'Breaking Bad 2x1',
                    'season_number': 2,
                    'episode_number': 1,
                    'thumbnail_url': '',
                    'description': '',
                },
            ],
            {'content_id': '13230', 'season_number': 1},
        )

        self.assertEqual([season['number'] for season in seasons], [1, 2])
        self.assertEqual([episode['episode_id'] for episode in episodes], [101])
        self.assertEqual(episodes[0]['title'], 'Breaking Bad 1x1')

    def test_episode_provider_and_provider_play_workflows(self):
        provider_response = {
            'ok': True,
            'key': 'episode-token',
            'poster': '',
            'servers': [{'host': 'example-hoster', 'lang': 'VOSTFR', 'i': 1}],
        }
        providers = self.run_workflow(
            'episode_providers',
            provider_response,
            {
                'season_number': 1,
                'episode_number': 1,
                'episode_id': 101,
                'title': 'Breaking+Bad',
            },
        )
        self.assertEqual(
            self.http_client.requests[0].url,
            'https://coflix.red/wp-json/coflix/v1/resolve?'
            'title=Breaking+Bad&type=tv&season=1&episode=1&tid=101',
        )
        playback = self.run_workflow(
            'provider_play',
            {'ok': True, 'play': 'https://example.test/video.m3u8'},
            {'key_query': providers[0]['key'], 'server_index': 1},
        )

        self.assertEqual(providers[0]['servers'][0]['host'], 'example-hoster')
        self.assertEqual(playback[0]['play_url'], 'https://example.test/video.m3u8')

    def test_provider_play_includes_only_lecteurvideo_players(self):
        player_urls = (
            'https://uqload.cx/embed-bat0b9dlv6rx.html',
            'https://voesx.example/embed/episode',
        )
        encoded_players = [
            base64.b64encode(url.encode('utf-8')).decode('ascii')
            for url in player_urls
        ]
        html = ''.join(
            "<li onclick=\"showVideo('%s', '2')\">"
            '<span>Player %s</span><p>French - Server</p></li>'
            % (encoded, index)
            for index, encoded in enumerate(encoded_players, start=1)
        )
        lecteurvideo_url = 'https://lecteurvideo.com/embed.php?id=8689&t=token'
        self.http_client = FixtureRouterHTTPClient([
            ('/play?', {
                'ok': True,
                'play': '',
                'url': lecteurvideo_url,
            }),
            ('lecteurvideo.com', html),
        ])

        def fixture_scraper(config):
            return Scraper(config, http_client=self.http_client)

        results = run_site_workflow(
            'coflix',
            'provider_play',
            {'key_query': 'resolver-key', 'server_index': '2'},
            scraper_class=fixture_scraper,
            config_dir=os.path.dirname(SITES_DIR),
        )

        self.assertEqual(
            [result['play_url'] for result in results],
            list(player_urls),
        )
        self.assertEqual(
            [result['host'] for result in results],
            ['uqload.cx', 'voesx.example'],
        )
        self.assertEqual(
            [result['lang'] for result in results],
            ['French', 'French'],
        )
        self.assertEqual(len(self.http_client.requests), 2)

    def test_provider_play_skips_include_for_other_hosts(self):
        direct_url = 'https://uqload.cx/embed/movie'
        self.http_client = FixtureRouterHTTPClient([
            ('/play?', {
                'ok': True,
                'play': direct_url,
                'url': direct_url,
            }),
        ])

        def fixture_scraper(config):
            return Scraper(config, http_client=self.http_client)

        results = run_site_workflow(
            'coflix',
            'provider_play',
            {'key_query': 'resolver-key', 'server_index': '2'},
            scraper_class=fixture_scraper,
            config_dir=os.path.dirname(SITES_DIR),
        )

        self.assertEqual(results[0]['play_url'], direct_url)
        self.assertEqual(len(self.http_client.requests), 1)

    def test_french_stream_movie_provider_workflow_extracts_direct_urls(self):
        workflow = self.french_stream['workflows']['movie_providers']
        workflow['variables']['content_id'] = '1022'
        client = FixtureHTTPClient({
            'players': {
                'vidzy': {
                    'default': 'https://vidzy.example/embed/movie',
                    'vff': 'https://vidzy.example/embed/movie-vf',
                },
            },
        })

        results = Scraper(
            workflow,
            http_client=client,
        ).run()

        self.assertEqual(
            client.requests[0].url,
            'https://french-stream.net/engine/ajax/film_api.php?id=1022',
        )
        self.assertEqual(
            [server['url'] for server in results[0]['servers']],
            [
                'https://vidzy.example/embed/movie',
                'https://vidzy.example/embed/movie-vf',
            ],
        )
        self.assertEqual(
            [server['host'] for server in results[0]['servers']],
            ['vidzy.example', 'vidzy.example'],
        )


if __name__ == '__main__':
    unittest.main()
