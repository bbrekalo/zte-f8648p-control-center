# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import secrets
from ipaddress import IPv4Network
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
import router_config as cfg
import signin


class SignInTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for key,value in dict(SAVED=Path(tmp.name)/'saved.dpapi', LEGACY=Path(tmp.name)/'old.xml',
                              current=None,network=None,interface='').items():
            self.enterContext(patch.object(cfg,key,value))
        self.login = cfg.Login('10.77.0.254','sample-username',secrets.token_urlsafe(24))

    def test_dpapi(self):
        cfg.persist(self.login,True)
        encrypted = cfg.SAVED.read_bytes()
        for v in vars(self.login).values():
            self.assertNotIn(v.encode(),encrypted)
        self.assertEqual(cfg.load(),self.login)
        cfg.persist(self.login,False)
        self.assertIsNone(cfg.load())

    def test_dialog(self):
        with patch.object(signin.monitor,'session',return_value=object()) as session, \
             patch.object(signin.monitor,'devices',return_value={}):
            d = signin.SignIn()
            self.assertFalse(d.remember.isChecked())
            d.ip.setText(self.login.ip)
            d.username.setText(self.login.username)
            d.password.setText(self.login.password)
            d.remember.setChecked(True)
            d.submit()
            QTest.qWait(200)
            self.assertTrue(d.result())
            self.assertEqual(cfg.load(),self.login)
            auto = signin.SignIn()
            QTest.qWait(200)
            self.assertTrue(auto.result())
            self.assertEqual(session.call_count,2)
            reset = signin.SignIn(True)
            self.assertFalse(reset.password.text())
            reset.remember.setChecked(False)
            reset.password.setText(self.login.password)
            reset.submit()
            QTest.qWait(200)
            self.assertFalse(cfg.SAVED.exists())

    def test_rejected(self):
        cfg.persist(self.login,True)
        with patch.object(signin.monitor,'session',side_effect=PermissionError()):
            d = signin.SignIn()
            QTest.qWait(200)
            self.assertFalse(d.result())
            self.assertTrue(d.connect_button.isEnabled())
            self.assertEqual(cfg.load(),self.login)

    def test_network(self):
        cfg.configure(self.login,[(IPv4Network('10.77.0.0/23'),'adapter')])
        self.assertTrue(cfg.client_ip('10.77.1.1'))
        self.assertFalse(cfg.client_ip(self.login.ip))
        self.assertFalse(cfg.client_ip('10.77.1.255'))
        for value in ('','https://example.org','127.0.0.1','10.2.3.999'):
            with self.assertRaises(ValueError):
                cfg.Login(value,'fixture','fixture')
