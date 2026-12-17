"""Palette resolver and read-only Windows theme lookup."""
import sys
import unittest
from unittest.mock import patch, MagicMock

from appearance import PALETTES, resolve_theme, system_theme


class ThemeTests(unittest.TestCase):
    def test_named_palettes(self):
        for theme in ('light','dark','graphite','midnight','black'):
            self.assertEqual(resolve_theme(theme),theme)
            self.assertEqual(set(PALETTES[theme]),set(PALETTES['dark']))
        self.assertEqual(len({p['base'] for p in PALETTES.values()}),5)

    def test_windows_registry_values(self):
        reg=MagicMock()
        with patch('appearance.sys.platform','win32'), patch.dict(sys.modules,{'winreg':reg}):
            for value,name in ((0,'dark'),(1,'light')):
                reg.QueryValueEx.return_value=(value,4)
                self.assertEqual(system_theme(),name)
                self.assertEqual(resolve_theme('auto'),name)
            reg.OpenKey.side_effect=OSError('not available')
            self.assertEqual(system_theme(),'dark')

    def test_non_windows_fallback(self):
        with patch('appearance.sys.platform','linux'):
            self.assertEqual(resolve_theme('auto'),'dark')
        self.assertEqual(resolve_theme('invalid'),'dark')


if __name__=='__main__': unittest.main()
