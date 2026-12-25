"""Tests for the live Generic-site checker debug output."""

import contextlib
import io
import os
import sys
import unittest
from unittest.mock import patch


ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import check_generic_sites  # noqa: E402


class CheckGenericSitesE2ETest(unittest.TestCase):
    def test_movie_e2e_resolves_http_playback_url(self):
        workflows = {
            'movie_providers': [{
                'key': 'private-provider-key',
                'servers': [{
                    'host': 'example-host',
                    'lang': 'VF',
                    'server_index': 2,
                }],
            }],
            'provider_play': [{
                'play_url': 'https://media.example.test/movie.m3u8',
            }],
        }
        calls = []

        def fake_workflow(site_id, workflow_name, variables, debug=False):
            calls.append((site_id, workflow_name, variables))
            return workflows.get(workflow_name, [])

        output = io.StringIO()
        with patch.object(
            check_generic_sites, '_run_workflow', side_effect=fake_workflow
        ):
            with contextlib.redirect_stdout(output):
                result = check_generic_sites._resolve_video_url(
                    'coflix',
                    'movies',
                    {
                        'title': 'Inception',
                        'url': 'https://coflix.example/movie',
                        'tmdb_id': '27205',
                        'content_id': '12',
                    },
                    debug=True,
                )

        self.assertIn('host=example-host language=VF index=2', output.getvalue())
        self.assertIn(
            'playback URL: https://media.example.test/movie.m3u8',
            output.getvalue(),
        )
        self.assertNotIn('private-provider-key', output.getvalue())
        self.assertEqual(
            [call[1] for call in calls],
            ['movie_providers', 'provider_play'],
        )
        self.assertEqual(
            calls[1][2],
            {'key_query': 'private-provider-key', 'server_index': 2},
        )
        self.assertEqual(result['url'], 'https://media.example.test/movie.m3u8')

    def test_series_e2e_uses_first_season_and_episode(self):
        workflows = {
            'series_seasons': [{'number': 2}, {'number': 1}],
            'season_episodes': [
                {'episode_id': 101, 'episode_number': 1},
            ],
            'episode_providers': [{
                'key': 'episode-key',
                'servers': [{
                    'host': 'episode-host',
                    'server_index': 1,
                }],
            }],
            'provider_play': [{
                'url': 'https://media.example.test/episode.m3u8',
            }],
        }
        calls = []

        def fake_workflow(site_id, workflow_name, variables, debug=False):
            calls.append((site_id, workflow_name, variables))
            return workflows.get(workflow_name, [])

        output = io.StringIO()
        with patch.object(
            check_generic_sites, '_run_workflow', side_effect=fake_workflow
        ):
            with contextlib.redirect_stdout(output):
                result = check_generic_sites._resolve_video_url(
                    'coflix',
                    'series',
                    {
                        'title': 'Breaking Bad',
                        'url': 'https://coflix.example/series',
                        'tmdb_id': '1396',
                        'content_id': '13230',
                        'slug': 'breaking-bad',
                    },
                    debug=True,
                )

        self.assertIn('host=episode-host index=1', output.getvalue())
        self.assertIn(
            'playback URL: https://media.example.test/episode.m3u8',
            output.getvalue(),
        )
        self.assertEqual(
            [call[1] for call in calls],
            [
                'series_seasons',
                'season_episodes',
                'episode_providers',
                'provider_play',
            ],
        )
        self.assertEqual(calls[1][2]['season_number'], 1)
        self.assertEqual(calls[2][2]['episode_id'], 101)
        self.assertEqual(
            result['url'],
            'https://media.example.test/episode.m3u8',
        )

    def test_non_http_playback_values_are_rejected(self):
        workflows = {
            'movie_providers': [{
                'key': 'private-provider-key',
                'servers': [{'host': 'example-host', 'server_index': 2}],
            }],
            'provider_play': [{'play_url': 'not-a-video-url'}],
        }

        with patch.object(
            check_generic_sites,
            '_run_workflow',
            side_effect=lambda _site, workflow, _variables, _debug: workflows.get(
                workflow, []
            ),
        ):
            result = check_generic_sites._resolve_video_url(
                'coflix',
                'movies',
                {'title': 'Inception', 'tmdb_id': '27205', 'content_id': '12'},
            )

        self.assertIsNone(result)


if __name__ == '__main__':
    unittest.main()
