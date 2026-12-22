# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import telemetry as t
from access import Access,AccessError,NET,schedule_text,valid_schedule
from test_access import Sim, MAC

IP='10.77.0.40'
CLIENT=(IP,'Demo','wifi',800,160, None)
HOURS=dict(Week='62',StartHour='19',StartMin='30',EndHour='22',EndMin='0')


class Sampling(unittest.TestCase):
    def test_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=t.Journal(Path(tmp)/'test.db')
            def log(now,clients):
                return j.log(now,clients,{MAC:(20,5,0)},{k:k for k in clients},{})
            self.assertFalse(log(100,{MAC:CLIENT}))
            self.assertEqual(len(log(103,{MAC:CLIENT,'other':CLIENT})),1)
            self.assertEqual(j.db.execute('select sum(down) from usage').fetchone()[0],20)
            j.db.execute('update clients set trusted=1')
            log(106,{})
            self.assertFalse(log(109,{MAC:CLIENT}))
            log(112,{})
            log(122,{})
            self.assertFalse(log(126,{MAC:CLIENT}))
            rows=j.db.execute('select event from events where mac=?',(MAC,)).fetchall()
            self.assertEqual(rows,[('First observed',),('Disconnected',),('Connected',)])
            j.db.close()

    def test_counters(self):
        s=t.Sampler()
        s.health={'time':100}
        def sample(tick,value):
            clients={MAC:CLIENT}
            row=dict(MACAddress=MAC,TXBytes=str(value),RXBytes='500')
            with patch('telemetry.table',side_effect=[[row],[]]):
                amounts=s.enrich(lambda x:None,clients,{MAC:{}},tick)
            return amounts,clients[MAC][3:5]
        self.assertEqual(sample(100,50)[0],{})
        self.assertEqual(sample(104,150),({MAC:(100,0,0)},(200,0)))
        self.assertEqual(sample(108,20)[0][MAC],(400,80,1))

    def test_schedule(self):
        a=Sim()
        a.block(NET,MAC,HOURS)
        self.assertIn('19:30',a.listing()[0][2])
        self.assertEqual(schedule_text(HOURS),'–MTWTF– 19:30–22:00')
        self.assertFalse(valid_schedule(dict(HOURS,Week='0')))
        self.assertFalse(valid_schedule(dict(HOURS,EndHour='10')))

    def test_reserve(self):
        import router_config as cfg
        old = cfg.current,cfg.network,cfg.interface
        def restore():
            cfg.current,cfg.network,cfg.interface = old
        self.addCleanup(restore)
        cfg.configure(cfg.Login('10.77.0.254','fixture','fixture'))
        a=Access(None)
        a.prepare=lambda:None
        rows=[]
        a.bindings=lambda:rows
        def submit(tag,f):
            if f['IF_ACTION']=='Delete':
                rows.clear()
            else:
                rows.append((f['MACAddr'],f['IPAddr'],f['Name'],'1'))
        a.submit=submit
        a.reserve(MAC,IP)
        with self.assertRaises(AccessError):
            a.reserve(MAC,IP)
        a.reserve(MAC,IP,rows[0])
        self.assertFalse(rows)
        with self.assertRaises(AccessError):
            a.reserve(MAC,'10.77.0.254')
