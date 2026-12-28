"""Tests for rendering the public Generic-site health page."""

import os
import sys
import unittest


ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import render_generic_report  # noqa: E402


class GenericReportRenderTest(unittest.TestCase):
    def test_renders_metadata_and_escapes_provider_values(self):
        page = render_generic_report.render({
            'generated_at': '2026-01-02T03:04:00+00:00',
            'providers': {
                'sample': {
                    'label': '<Provider>',
                    'media': {
                        'movies': {
                            'search': 'passed',
                            'playback': 'passed',
                            'metadata': {
                                'title': 'A Movie',
                                'year': '2024',
                                'language': 'VF',
                                'quality': '1080p',
                            },
                        },
                        'series': {
                            'search': 'failed',
                            'playback': 'not_tested',
                            'change': 'regression',
                            'failure_since': '2026-01-02',
                            'search_change': 'regression',
                            'search_failure_since': '2026-01-02',
                            'metadata': {},
                        },
                    },
                },
            },
        })

        self.assertIn('&lt;Provider&gt;', page)
        self.assertIn('A Movie', page)
        self.assertIn('1080p', page)
        self.assertIn('Saison : — · Épisode : —', page)
        self.assertIn(
            'Recherche : nouvel échec depuis le 2026-01-02',
            page,
        )
        self.assertNotIn('<Provider>', page)


if __name__ == '__main__':
    unittest.main()
