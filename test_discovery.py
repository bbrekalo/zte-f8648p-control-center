# SPDX-License-Identifier: GPL-3.0-only
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import discovery as d

MAC = '001122334455'
IP = '10.77.0.40'
XML = b'<root xmlns="urn:schemas-upnp-org:device-1-0"><device><modelName>Speaker</modelName><modelNumber>X42</modelNumber><serialNumber>private</serialNumber></device></root>'


class Tests(unittest.TestCase):
    def setUp(self):
        import router_config as cfg
        old = cfg.current,cfg.network,cfg.interface
        def restore():
            cfg.current,cfg.network,cfg.interface = old
        self.addCleanup(restore)
        cfg.configure(cfg.Login('10.77.0.254','fixture','fixture'))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = d.Discovery(Path(temp.name)/'test.json',{})
        self.router = ('router','','',{MAC:(IP,d.dhcp('generic',''))})

    def test_early_and_restart(self):
        s = self.store
        txt = 'deviceName=Studio,model=Speaker X42,serialNumber=private'
        s.packet(IP,'5353','5353',[MAC,txt,'','','','',''])
        s.process(s.events.get_nowait())
        s.process(self.router)
        s.process(self.router)
        s.save()
        restored = d.Discovery(s.path,json.loads(s.path.read_text()))
        self.assertEqual(restored.records[MAC]['name'],'Speaker X42')
        self.assertNotIn('private',s.path.read_text())

    def test_dhcp(self):
        s = self.store
        s.packet('0.0.0.0','68','67',[MAC,'','','',MAC,'','PS5'])
        s.process(s.events.get_nowait())
        s.process(self.router)
        self.assertEqual(s.records[MAC]['name'],'PlayStation 5')

    def test_upnp(self):
        s = self.store
        s.process(self.router)
        with patch('discovery.http.client.HTTPConnection') as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = XML
            for addr in ('127.0.0.1','10.77.0.254','example.org'):
                s.process(('upnp',MAC,IP,'http://'+addr+'/device.xml'))
            conn.assert_not_called()
            s.process(('upnp',MAC,IP,'http://'+IP+'/device.xml'))
            conn.assert_called_once()
            self.assertEqual(s.records[MAC]['name'],'Speaker X42')

    def test_mismatch(self):
        self.assertIsNone(d.mdns('mac=112233445566,model=Other',MAC))
        self.assertIsNone(d.description(b'<!DOCTYPE test><root/>'))


if __name__ == '__main__':
    unittest.main()
