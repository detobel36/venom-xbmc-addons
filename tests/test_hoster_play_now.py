"""Tests that Generic playback starts without creating another list entry."""

import importlib.util
import os
import sys
import types
import unittest
from unittest.mock import patch


ROOT = os.path.dirname(os.path.dirname(__file__))
ADDON_ROOT = os.path.join(ROOT, 'plugin.video.vstream')
HOSTER_PATH = os.path.join(
    ADDON_ROOT, 'resources', 'lib', 'gui', 'hoster.py'
)
sys.path.insert(0, ADDON_ROOT)


def _stub_module(name, **attributes):
    module = types.ModuleType(name)
    for key, value in attributes.items():
        setattr(module, key, value)
    return module


class HosterPlayNowTest(unittest.TestCase):
    def test_play_url_now_resolves_and_starts_player_directly(self):
        player_calls = []
        inputstream_flags = []
        dialogs = []

        class FakeAddon:
            def VSlang(self, _key):
                return 'message'

        class FakeDialog:
            def VSinfo(self, *args):
                dialogs.append(('info', args))

            def VSerror(self, *args):
                dialogs.append(('error', args))

        class FakeHoster:
            def setFileName(self, value):
                self.file_name = value

            def setDisplayName(self, value):
                self.display_name = value

            def getDisplayName(self):
                return self.display_name

            def setUrl(self, value):
                self.url = value

            def getMediaLink(self):
                return True, 'https://media.example.test/movie.m3u8'

        class FakeGuiElement:
            def __getattr__(self, _name):
                return lambda *_args: None

        class FakePlayer:
            def run(self, element, url):
                player_calls.append((element, url))
                inputstream_flags.append(self.bUseInputstream)
                return 'playing'

            def AddSubtitles(self, _subtitles):
                pass

        stubs = {
            'resources.lib.gui.gui': _stub_module(
                'resources.lib.gui.gui', cGui=object
            ),
            'resources.lib.gui.guiElement': _stub_module(
                'resources.lib.gui.guiElement', cGuiElement=FakeGuiElement
            ),
            'resources.lib.gui.contextElement': _stub_module(
                'resources.lib.gui.contextElement', cContextElement=object
            ),
            'resources.lib.handler.inputParameterHandler': _stub_module(
                'resources.lib.handler.inputParameterHandler',
                cInputParameterHandler=object,
            ),
            'resources.lib.handler.outputParameterHandler': _stub_module(
                'resources.lib.handler.outputParameterHandler',
                cOutputParameterHandler=object,
            ),
            'resources.lib.comaddon': _stub_module(
                'resources.lib.comaddon',
                dialog=lambda: FakeDialog(),
                addon=lambda: FakeAddon(),
                VSlog=lambda *_args: None,
            ),
            'resources.lib.player': _stub_module(
                'resources.lib.player', cPlayer=FakePlayer
            ),
        }

        with patch.dict(sys.modules, stubs):
            spec = importlib.util.spec_from_file_location(
                '_hoster_play_now_test', HOSTER_PATH
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            hoster_gui = module.cHosterGui()
            hoster_gui.checkHoster = lambda _url: FakeHoster()

            result = hoster_gui.playUrlNow(
                'https://vidzy.example/embed/movie',
                'Inception',
                'https://example.test/poster.jpg',
                'https://example.test/movie',
            )

        self.assertEqual(result, 'playing')
        self.assertEqual(len(player_calls), 1)
        self.assertEqual(
            player_calls[0][1],
            'https://media.example.test/movie.m3u8',
        )
        self.assertTrue(inputstream_flags[0])
        self.assertEqual(dialogs[0][0], 'info')
        self.assertFalse(any(kind == 'error' for kind, _args in dialogs))


if __name__ == '__main__':
    unittest.main()
