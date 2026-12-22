# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import upgrade


class UpgradeTests(unittest.TestCase):
    @patch('upgrade.QSettings')
    def test_move_once_and_preserve_existing(self,settings):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/upgrade.APP_NAME
            folder.mkdir()
            for item in ('login.dpapi','aliases.json','history.sqlite3','history.sqlite3-wal'):
                (Path(tmp)/(upgrade.PREVIOUS+'-'+item)).write_bytes(b'old')
            (folder/'aliases.json').write_bytes(b'new')
            upgrade.migrate(folder)
            self.assertEqual((folder/'aliases.json').read_bytes(),b'new')
            for item in ('login.dpapi','history.sqlite3','history.sqlite3-wal'):
                self.assertEqual((folder/item).read_bytes(),b'old')
            (folder/'login.dpapi').unlink()
            upgrade.migrate(folder)
            self.assertFalse((folder/'login.dpapi').exists())
