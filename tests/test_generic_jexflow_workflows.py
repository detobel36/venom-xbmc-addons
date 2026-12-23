"""Offline contract tests for the Jexflow workflows used by the generic site."""

import json
import os
import sys
import unittest

ADDON_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), 'plugin.video.vstream'
)
sys.path.insert(0, ADDON_ROOT)

try:
    from jexflow import Scraper
    from jexflow.http import HTTPResponse
except Exception:
    Scraper = None
    HTTPResponse = None

from resources.lib.generic_search import load_site_configs  # noqa: E402


class FixtureHTTPClient:
    def __init__(self, response_data):
        self.response_data = response_data

    def send(self, _request):
        return HTTPResponse(
            status_code=200,
            text=json.dumps(self.response_data),
            headers={'content-type': 'application/json'},
        )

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

    def run_workflow(self, name, response, variables):
        workflow = self.coflix['workflows'][name]
        workflow['variables'].update(
            (key, str(value)) for key, value in variables.items()
        )
        return Scraper(
            workflow,
            http_client=FixtureHTTPClient(response),
        ).run()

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
            {'tmdb_id': '27205', 'content_id': '12'},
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
                'tmdb_id': '1396',
                'season_number': 1,
                'episode_number': 1,
                'episode_id': 101,
                'lookup_query': 'tmdb=1396',
            },
        )
        playback = self.run_workflow(
            'provider_play',
            {'ok': True, 'play': 'https://example.test/video.m3u8'},
            {'key_query': providers[0]['key'], 'server_index': 1},
        )

        self.assertEqual(providers[0]['servers'][0]['host'], 'example-hoster')
        self.assertEqual(playback[0]['play_url'], 'https://example.test/video.m3u8')


if __name__ == '__main__':
    unittest.main()
