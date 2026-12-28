"""Tests for the live Generic-site checker debug output."""

import contextlib
import io
import json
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
                    'quality': '1080p',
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
            'playback HTTP(S)=yes URL-host=media.example.test',
            output.getvalue(),
        )
        self.assertNotIn(
            'https://media.example.test/movie.m3u8',
            output.getvalue(),
        )
        self.assertNotIn('private-provider-key', output.getvalue())
        self.assertEqual(
            [call[1] for call in calls],
            ['movie_providers', 'provider_play'],
        )
        self.assertEqual(
            calls[0][2],
            {
                'content_id': '12',
                'title': 'Inception',
                'year': None,
            },
        )
        self.assertEqual(
            calls[1][2],
            {'key_query': 'private-provider-key', 'server_index': 2},
        )
        self.assertEqual(result['url'], 'https://media.example.test/movie.m3u8')
        self.assertEqual(result['language'], 'VF')
        self.assertEqual(result['quality'], '1080p')

    def test_movie_e2e_accepts_direct_provider_urls(self):
        workflows = {
            'movie_providers': [{
                'servers': [{
                    'host': 'vidzy.example',
                    'url': 'https://vidzy.example/embed/movie',
                }],
            }],
        }

        with patch.object(
            check_generic_sites,
            '_run_workflow',
            side_effect=lambda _site, workflow, _variables, _debug: workflows.get(
                workflow, []
            ),
        ) as run_workflow:
            result = check_generic_sites._resolve_video_url(
                'french_stream_clone',
                'movies',
                {
                    'title': 'Inception',
                    'year': '2010',
                    'content_id': '1022',
                },
            )

        self.assertEqual(result['url'], 'https://vidzy.example/embed/movie')
        self.assertEqual(result['host'], 'vidzy.example')
        run_workflow.assert_called_once()

    def test_series_e2e_uses_first_season_and_episode(self):
        workflows = {
            'series_seasons': [{'number': 2}, {'number': 1}],
            'season_episodes': [
                {
                    'episode_id': 101,
                    'episode_number': 1,
                    'title': 'Pilot',
                },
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
            'playback HTTP(S)=yes URL-host=media.example.test',
            output.getvalue(),
        )
        self.assertNotIn(
            'https://media.example.test/episode.m3u8',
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
        self.assertEqual(calls[2][2]['title'], 'Breaking+Bad')
        self.assertEqual(
            result['url'],
            'https://media.example.test/episode.m3u8',
        )
        self.assertEqual(result['season'], 1)
        self.assertEqual(result['episode'], 1)
        self.assertEqual(result['episode_title'], 'Pilot')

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

    def test_candidate_resolution_tries_next_item_after_a_failure(self):
        candidates = [
            {'title': 'Inception', 'content_id': 'broken'},
            {'title': 'Inception', 'content_id': 'working'},
        ]
        playable = {
            'url': 'https://media.example.test/movie.m3u8',
            'host': 'working-host',
        }
        with contextlib.redirect_stdout(io.StringIO()):
            with patch.object(
                check_generic_sites,
                '_resolve_video_url',
                side_effect=[None, playable],
            ) as resolve:
                video, item, _metadata, attempts = (
                    check_generic_sites._resolve_candidate_items(
                        'coflix', 'movies', candidates
                    )
                )

        self.assertIs(video, playable)
        self.assertEqual(item['content_id'], 'working')
        self.assertEqual(attempts, 2)
        self.assertEqual(resolve.call_count, 2)

    def test_host_filter_can_target_vidmoly_server(self):
        workflows = {
            'movie_providers': [{
                'key': 'private-provider-key',
                'servers': [
                    {'host': 'Vidzy', 'server_index': 0},
                    {'host': 'Vidmoly', 'server_index': 9, 'lang': 'VF'},
                ],
            }],
            'provider_play': [{
                'play_url': 'https://vidmoly.example/video',
            }],
        }
        calls = []

        def fake_workflow(site_id, workflow_name, variables, debug=False):
            calls.append((site_id, workflow_name, variables))
            return workflows.get(workflow_name, [])

        with patch.object(
            check_generic_sites, '_run_workflow', side_effect=fake_workflow
        ):
            result = check_generic_sites._resolve_video_url(
                'coflix',
                'movies',
                {
                    'title': 'Le Chat Chapeauté',
                    'year': '2026',
                    'content_id': '62509',
                },
                host_filter='Vidmoly',
            )

        self.assertEqual(result['host'], 'Vidmoly')
        self.assertEqual(calls[-1][2]['server_index'], 9)

    def test_custom_title_matching_accepts_accents(self):
        self.assertTrue(
            check_generic_sites._matches_expected_title(
                'Le Chat Chapeauté',
                {'le chat chapeaute'},
                allow_contains=True,
            )
        )

    def test_debug_error_redacts_playback_key(self):
        error = (
            'HTTP request to https://coflix.test/play?k=secret-key&i=9 '
            'failed with status 404'
        )
        safe = check_generic_sites._safe_error(error)
        self.assertNotIn('secret-key', safe)
        self.assertIn('k=[redacted]', safe)

    def test_debug_provider_results_hide_key_and_playback_url(self):
        provider_result = check_generic_sites._debug_result_summary(
            'movie_providers',
            {
                'key': 'private-resolver-key',
                'servers': [{
                    'host': 'Vidmoly',
                    'lang': 'VF',
                    'server_index': 9,
                }],
            },
        )
        playback_result = check_generic_sites._debug_result_summary(
            'provider_play',
            {
                'ok': True,
                'play_url': 'https://vidmoly.example/private/path',
            },
        )

        self.assertIn('host=Vidmoly lang=VF index=9', provider_result)
        self.assertNotIn('private-resolver-key', provider_result)
        self.assertIn("url_host='vidmoly.example'", playback_result)
        self.assertNotIn('/private/path', playback_result)

    def test_candidate_report_marks_each_movie_stage(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            check_generic_sites._print_candidate_report(
                'coflix',
                'movies',
                {'title': 'Le Chat Chapeauté', 'year': 2026},
                {
                    'search_found': True,
                    'providers_found': True,
                    'provider_count': 1,
                    'server_count': 2,
                    'provider_url_found': True,
                    'year': 2026,
                    'language': 'VF',
                },
                {'url': 'https://vidmoly.example/video', 'host': 'Vidmoly'},
            )
        report = output.getvalue()
        self.assertIn('✓ Film trouvé', report)
        self.assertIn('✓ Liste des providers trouvée', report)
        self.assertIn('✓ URL provider trouvée (Vidmoly)', report)
        self.assertIn('✓ année : 2026', report)
        self.assertIn('✓ langue : VF', report)
        self.assertIn('URL de lecture : https://vidmoly.example/video', report)

    def test_candidate_report_marks_skipped_series_stages_as_not_tested(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            check_generic_sites._print_candidate_report(
                'coflix',
                'series',
                {'title': 'Breaking Bad'},
                {
                    'search_found': True,
                    'seasons_found': False,
                    'episodes_found': None,
                    'providers_found': None,
                    'provider_url_found': None,
                },
                None,
            )
        report = output.getvalue()
        self.assertIn('✓ Série trouvée', report)
        self.assertIn('✗ Saisons trouvées', report)
        self.assertIn('— Épisodes non testés', report)
        self.assertIn('— Liste des providers non testée', report)
        self.assertIn('— URL provider non testée', report)

    def test_report_preserves_the_start_of_an_existing_failure(self):
        stats = {
            'coflix': {
                'label': 'Coflix',
                'media': {'movies': {'checks': 1, 'hits': 0, 'errors': 0}},
            },
        }
        report = check_generic_sites._make_report(
            stats,
            {'coflix': {}},
            {},
            {
                'generated_at': '2026-01-02T00:00:00+00:00',
                'providers': {
                    'coflix': {
                        'media': {
                            'movies': {
                                'ok': False,
                                'failure_since': '2026-01-01',
                            },
                        },
                    },
                },
            },
        )
        movie = report['providers']['coflix']['media']['movies']
        self.assertEqual(movie['failure_since'], '2026-01-01')
        self.assertEqual(movie['change'], 'still_failed')

    def test_report_marks_recovered_provider(self):
        stats = {
            'coflix': {
                'label': 'Coflix',
                'media': {'movies': {'checks': 1, 'hits': 1, 'errors': 0}},
            },
        }
        report = check_generic_sites._make_report(
            stats,
            {'coflix': {'movies': {'title': 'Inception'}}},
            {
                ('coflix', 'movies'): {
                    'title': 'Inception',
                    'host': 'example-host',
                },
            },
            {
                'providers': {
                    'coflix': {
                        'media': {
                            'movies': {
                                'ok': False,
                                'failure_since': '2026-01-01',
                            },
                        },
                    },
                },
            },
        )
        movie = report['providers']['coflix']['media']['movies']
        self.assertTrue(movie['ok'])
        self.assertEqual(movie['change'], 'recovered')
        self.assertIsNone(movie['failure_since'])

    def test_failed_series_report_keeps_episode_metadata_without_playback_url(self):
        stats = {
            'coflix': {
                'label': 'Coflix',
                'media': {'series': {'checks': 1, 'hits': 1, 'errors': 0}},
            },
        }
        report = check_generic_sites._make_report(
            stats,
            {'coflix': {'series': {'title': 'Breaking Bad'}}},
            {},
            {},
            {
                ('coflix', 'series'): {
                    'title': 'Breaking Bad',
                    'season': 1,
                    'episode': 1,
                    'episode_title': 'Pilot',
                },
            },
        )
        series = report['providers']['coflix']['media']['series']
        self.assertEqual(series['metadata']['season'], 1)
        self.assertEqual(series['metadata']['episode_title'], 'Pilot')
        self.assertNotIn('url', json.dumps(report))


if __name__ == '__main__':
    unittest.main()
