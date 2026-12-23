"""Tests for the Kodi-independent generic search runner."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(
    0,
    os.path.join(os.path.dirname(os.path.dirname(__file__)), 'plugin.video.vstream'),
)

from resources.lib.generic_search import run_site_workflow, search  # noqa: E402


class GenericSearchTest(unittest.TestCase):
    def setUp(self):
        self.config_dir = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.config_dir, 'sites'))

    def tearDown(self):
        for root, dirs, files in os.walk(self.config_dir, topdown=False):
            for filename in files:
                os.remove(os.path.join(root, filename))
            for dirname in dirs:
                os.rmdir(os.path.join(root, dirname))
        os.rmdir(self.config_dir)

    def write_json(self, relative_path, value):
        path = os.path.join(self.config_dir, relative_path)
        with open(path, 'w') as json_file:
            json.dump(value, json_file)

    def write_site(self, filename, site):
        self.write_json(os.path.join('sites', filename + '.json'), site)

    def test_runs_enabled_workflows_with_encoded_query(self):
        self.write_site('demo', {
            'id': 'demo',
            'label': 'Demo',
            'enabled': True,
            'workflows': {
                'movies': {
                    'name': 'demo',
                    'variables': {'query': ''},
                    'steps': [],
                },
            },
        })

        captured = []

        class FakeScraper:
            def __init__(self, config):
                captured.append(config)

            def run(self):
                return [{'title': 'A film', 'url': 'https://example.test/a-film'}]

        results = search(
            'movies', 'A film & more',
            scraper_class=FakeScraper,
            config_dir=self.config_dir,
        )

        self.assertEqual(captured[0]['variables']['query'], 'A+film+%26+more')
        self.assertEqual(captured[0]['variables']['query_text'], 'A film & more')
        self.assertEqual(results[0]['source_id'], 'demo')
        self.assertEqual(results[0]['item']['title'], 'A film')

    def test_disabled_workflows_are_not_loaded_or_run(self):
        self.write_site('disabled', {
            'id': 'disabled',
            'enabled': False,
            'workflows': {'movies': {'name': 'not_loaded', 'steps': []}},
        })

        self.assertEqual(search('movies', 'query', config_dir=self.config_dir), [])

    def test_runs_a_named_provider_workflow_for_one_site(self):
        self.write_site('demo', {
            'id': 'demo',
            'enabled': True,
            'workflows': {
                'movie_providers': {
                    'name': 'demo_providers',
                    'variables': {'content_id': ''},
                    'steps': [],
                },
            },
        })
        captured = []

        class FakeScraper:
            def __init__(self, config):
                captured.append(config)

            def run(self):
                return [{'servers': [{'host': 'example'}]}]

        results = run_site_workflow(
            'demo',
            'movie_providers',
            {'content_id': 123},
            scraper_class=FakeScraper,
            config_dir=self.config_dir,
        )

        self.assertEqual(captured[0]['variables']['content_id'], '123')
        self.assertEqual(results[0]['servers'][0]['host'], 'example')

    def test_malformed_unrelated_site_does_not_block_named_workflow(self):
        self.write_site('demo', {
            'id': 'demo',
            'enabled': True,
            'workflows': {
                'series_seasons': {
                    'name': 'demo_seasons',
                    'steps': [],
                },
            },
        })
        with open(os.path.join(self.config_dir, 'sites', 'broken.json'), 'w') as site_file:
            site_file.write('{invalid json')

        class FakeScraper:
            def __init__(self, _config):
                pass

            def run(self):
                return [{'number': 1}]

        errors = []
        results = run_site_workflow(
            'demo',
            'series_seasons',
            scraper_class=FakeScraper,
            config_dir=self.config_dir,
            on_error=lambda source, error: errors.append(source['id']),
        )

        self.assertEqual(results, [{'number': 1}])
        self.assertEqual(errors, ['broken'])

    def test_one_failed_site_does_not_stop_other_sites(self):
        self.write_site('broken', {
            'id': 'broken',
            'enabled': True,
            'workflows': {
                'movies': {'name': 'broken', 'steps': []},
            },
        })
        self.write_site('working', {
            'id': 'working',
            'enabled': True,
            'workflows': {
                'movies': {'name': 'working', 'steps': []},
            },
        })
        errors = []

        class FakeScraper:
            def __init__(self, config):
                self.name = config['name']

            def run(self):
                if self.name == 'broken':
                    raise RuntimeError('source unavailable')
                return [{'title': 'A series', 'url': 'https://example.test/series'}]

        results = search(
            'movies', 'query',
            scraper_class=FakeScraper,
            config_dir=self.config_dir,
            on_error=lambda source, error: errors.append((source['id'], str(error))),
        )

        self.assertEqual([result['source_id'] for result in results], ['working'])
        self.assertEqual(errors, [('broken', 'source unavailable')])


if __name__ == '__main__':
    unittest.main()
