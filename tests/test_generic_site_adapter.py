"""Regression tests for the Kodi-facing Generic site adapter."""

import importlib.util
import os
import sys
import types
import unittest
from unittest.mock import patch


ROOT = os.path.dirname(os.path.dirname(__file__))
ADDON_ROOT = os.path.join(ROOT, 'plugin.video.vstream')
SITE_PATH = os.path.join(
    ADDON_ROOT, 'resources', 'sites', 'generic.py'
)
sys.path.insert(0, ADDON_ROOT)


def _stub_module(name, **attributes):
    module = types.ModuleType(name)
    for key, value in attributes.items():
        setattr(module, key, value)
    return module


class GenericSiteAdapterTest(unittest.TestCase):
    def test_search_uses_media_type_before_query_and_exposes_menu_constants(self):
        class FakeGui:
            def __init__(self):
                self.ended = False

            def setEndOfDirectory(self):
                self.ended = True

        fake_gui = FakeGui()
        fake_window = types.SimpleNamespace(getProperty=lambda _name: '')
        calls = []

        def fake_search(*args, **kwargs):
            calls.append(args)
            return []

        stubs = {
            'resources.lib.comaddon': _stub_module(
                'resources.lib.comaddon',
                VSlog=lambda *_args: None,
                window=lambda _window_id: fake_window,
            ),
            'resources.lib.gui.gui': _stub_module(
                'resources.lib.gui.gui', cGui=lambda: fake_gui
            ),
            'resources.lib.gui.hoster': _stub_module(
                'resources.lib.gui.hoster', cHosterGui=object
            ),
            'resources.lib.handler.inputParameterHandler': _stub_module(
                'resources.lib.handler.inputParameterHandler',
                cInputParameterHandler=object,
            ),
            'resources.lib.handler.outputParameterHandler': _stub_module(
                'resources.lib.handler.outputParameterHandler',
                cOutputParameterHandler=object,
            ),
            'resources.lib.util': _stub_module(
                'resources.lib.util', Unquote=lambda value: value
            ),
        }

        with patch.dict(sys.modules, stubs):
            spec = importlib.util.spec_from_file_location(
                '_generic_site_adapter_test', SITE_PATH
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.search = fake_search

            module.showMovies('Inception')
            module.cInputParameterHandler = lambda: types.SimpleNamespace(
                getValue=lambda name: (
                    'https://example.test/movie'
                    if name == 'siteUrl' else ''
                )
            )
            context = module._read_context()

        self.assertEqual(calls, [('movies', 'Inception')])
        self.assertTrue(fake_gui.ended)
        self.assertEqual(context['siteUrl'], 'https://example.test/movie')
        self.assertEqual(module.MOVIE_MOVIE[1], 'showMenuMovies')
        self.assertEqual(module.SERIE_SERIES[1], 'showMenuSeries')

    def test_global_search_does_not_end_kodis_directory(self):
        class FakeGui:
            def __init__(self):
                self.ended = False

            def setEndOfDirectory(self):
                self.ended = True

        fake_gui = FakeGui()
        fake_window = types.SimpleNamespace(
            getProperty=lambda _name: 'true'
        )
        stubs = {
            'resources.lib.comaddon': _stub_module(
                'resources.lib.comaddon',
                VSlog=lambda *_args: None,
                window=lambda _window_id: fake_window,
            ),
            'resources.lib.gui.gui': _stub_module(
                'resources.lib.gui.gui', cGui=lambda: fake_gui
            ),
            'resources.lib.gui.hoster': _stub_module(
                'resources.lib.gui.hoster', cHosterGui=object
            ),
            'resources.lib.handler.inputParameterHandler': _stub_module(
                'resources.lib.handler.inputParameterHandler',
                cInputParameterHandler=object,
            ),
            'resources.lib.handler.outputParameterHandler': _stub_module(
                'resources.lib.handler.outputParameterHandler',
                cOutputParameterHandler=object,
            ),
            'resources.lib.util': _stub_module(
                'resources.lib.util', Unquote=lambda value: value
            ),
        }

        with patch.dict(sys.modules, stubs):
            spec = importlib.util.spec_from_file_location(
                '_generic_site_adapter_global_search_test', SITE_PATH
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.search = lambda *_args, **_kwargs: []

            module.showMovies('Inception')

        self.assertFalse(fake_gui.ended)

    def test_clicking_a_direct_provider_starts_playback_immediately(self):
        context = {
            'siteUrl': 'https://example.test/movie',
            'genericSiteId': 'french_stream_clone',
            'genericTitle': 'Inception',
            'genericSource': 'French Stream',
            'genericMediaType': 'movies',
            'genericDescription': 'A dream heist.',
            'genericPoster': 'https://example.test/poster.jpg',
            'genericYear': '2010',
            'genericSlug': '',
            'genericContentId': '1022',
            'genericTmdbId': '',
            'genericSeasonNumber': '',
            'genericSeasonId': '',
            'genericSeasonUrl': '',
            'genericEpisodeId': '',
            'genericEpisodeNumber': '',
            'genericEpisodeTitle': '',
            'genericKey': '',
            'genericServerIndex': '',
            'genericDirectUrl': 'https://vidzy.example/embed/movie',
        }
        calls = []

        class FakeInput:
            def getValue(self, name):
                return context.get(name, '')

        class FakeHosterGui:
            def playUrlNow(self, *args):
                calls.append(args)
                return 'started'

        stubs = {
            'resources.lib.comaddon': _stub_module(
                'resources.lib.comaddon',
                VSlog=lambda *_args: None,
                window=lambda _window_id: types.SimpleNamespace(
                    getProperty=lambda _name: ''
                ),
            ),
            'resources.lib.gui.gui': _stub_module(
                'resources.lib.gui.gui', cGui=object
            ),
            'resources.lib.gui.hoster': _stub_module(
                'resources.lib.gui.hoster',
                cHosterGui=lambda: FakeHosterGui(),
            ),
            'resources.lib.handler.inputParameterHandler': _stub_module(
                'resources.lib.handler.inputParameterHandler',
                cInputParameterHandler=FakeInput,
            ),
            'resources.lib.handler.outputParameterHandler': _stub_module(
                'resources.lib.handler.outputParameterHandler',
                cOutputParameterHandler=object,
            ),
            'resources.lib.util': _stub_module(
                'resources.lib.util', Unquote=lambda value: value
            ),
        }

        with patch.dict(sys.modules, stubs):
            spec = importlib.util.spec_from_file_location(
                '_generic_site_adapter_direct_play_test', SITE_PATH
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module._run_site_workflow = lambda *_args, **_kwargs: self.fail(
                'A direct provider URL should not require another resolver step'
            )
            result = module.showProvider()

        self.assertEqual(result, 'started')
        self.assertEqual(
            calls,
            [(
                'https://vidzy.example/embed/movie',
                'Inception',
                'https://example.test/poster.jpg',
                'https://example.test/movie',
                '',
                '2010',
                '',
                '',
                'A dream heist.',
                '5',
            )],
        )

    def test_provider_links_use_standard_hoster_playback_items(self):
        events = []
        played_items = []

        class FakeGui:
            def setEndOfDirectory(self):
                events.append('end')

            def addText(self, *_args):
                pass

        class FakeHoster:
            def setDisplayName(self, value):
                self.display_name = value

            def setFileName(self, value):
                self.file_name = value

            def getDisplayName(self):
                return 'Vidmoly'

        class FakeHosterGui:
            def checkHoster(self, url):
                events.append(('checkHoster', url))
                return FakeHoster()

            def showHoster(self, gui, hoster, url, poster):
                events.append('showHoster')
                played_items.append((gui, hoster, url, poster))

        stubs = {
            'resources.lib.comaddon': _stub_module(
                'resources.lib.comaddon',
                VSlog=lambda *_args: None,
                window=lambda _window_id: types.SimpleNamespace(
                    getProperty=lambda _name: ''
                ),
            ),
            'resources.lib.gui.gui': _stub_module(
                'resources.lib.gui.gui', cGui=FakeGui
            ),
            'resources.lib.gui.hoster': _stub_module(
                'resources.lib.gui.hoster',
                cHosterGui=lambda: FakeHosterGui(),
            ),
            'resources.lib.handler.inputParameterHandler': _stub_module(
                'resources.lib.handler.inputParameterHandler',
                cInputParameterHandler=object,
            ),
            'resources.lib.handler.outputParameterHandler': _stub_module(
                'resources.lib.handler.outputParameterHandler',
                cOutputParameterHandler=object,
            ),
            'resources.lib.util': _stub_module(
                'resources.lib.util', Unquote=lambda value: value
            ),
        }

        with patch.dict(sys.modules, stubs):
            spec = importlib.util.spec_from_file_location(
                '_generic_site_adapter_pre_resolve_test', SITE_PATH
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            def resolve(_context, workflow, variables):
                events.append('resolve')
                self.assertEqual(workflow, 'provider_play')
                self.assertEqual(variables['server_index'], 2)
                return [{'play_url': 'https://player.example.test/video'}]

            module._run_site_workflow = resolve
            module._display_providers(
                [{
                    'key': 'provider-key',
                    'servers': [{
                        'host': 'Vidmoly',
                        'server_index': 2,
                    }],
                }],
                {
                    'genericSiteId': 'example',
                    'genericTitle': 'A film',
                    'genericKey': '',
                    'genericPoster': '',
                    'genericDescription': '',
                },
            )

        self.assertEqual(events[0], 'resolve')
        self.assertEqual(events[2], 'showHoster')
        self.assertEqual(
            played_items[0][2],
            'https://player.example.test/video',
        )


if __name__ == '__main__':
    unittest.main()
