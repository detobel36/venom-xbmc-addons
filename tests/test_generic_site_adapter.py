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


if __name__ == '__main__':
    unittest.main()
