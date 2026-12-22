# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
from access import Access,AccessError,WIFI,NET,BANDS,POLICY,RULE,PARENT,HOURS,instances

MAC = '02:00:00:00:00:11'


class Sim(Access):
    def __init__(self):
        self.modes = dict.fromkeys(BANDS,'Disabled')
        self.rows = {WIFI:[],NET:[]}
        self.writes = []
        self.fail = None

    def prepare(self):
        pass

    def read(self,kind):
        return list(self.rows[kind])

    def submit(self,tag,fields):
        self.writes.append((tag,fields))
        if tag==POLICY:
            for i,band in enumerate(BANDS):
                self.assert_band(fields,i,band)
                self.modes[band] = fields['ACLPolicy_'+str(i)]
            return
        rows = self.rows[WIFI if tag==RULE else NET]
        if fields['IF_ACTION']=='Delete':
            rows[:] = [r for r in rows if r['_InstID']!=fields['_InstID']]
        elif self.fail and self.fail==fields.get('Interface'):
            raise AccessError('Rejected')
        else:
            rows.append(dict(fields,_InstID=str(len(self.writes))))

    def assert_band(self,fields,i,band):
        assert fields['_InstID_'+str(i)]==band


class TestAccess(unittest.TestCase):
    def test_round_trip(self):
        a = Sim()
        a.block(WIFI,MAC)
        a.block(NET,MAC)
        self.assertEqual(len(a.listing()),3)
        self.assertEqual(a.rows[NET][0]['Week'],'127')
        a.block(WIFI,MAC)
        self.assertEqual(len(a.listing()),3)
        for item in a.listing():
            a.remove(item)
        self.assertFalse(a.listing())

    def test_allow_and_dormant(self):
        a = Sim()
        a.modes['DEV.WIFI.AP1']='Allow'
        with self.assertRaises(AccessError):
            a.block(WIFI,MAC)
        a.modes['DEV.WIFI.AP1']='Disabled'
        a.rows[WIFI].append(dict(Interface='DEV.WIFI.AP1'))
        with self.assertRaises(AccessError):
            a.block(WIFI,MAC)
        self.assertFalse(a.writes)

    def test_partial(self):
        a = Sim()
        a.fail = 'DEV.WIFI.AP5'
        with self.assertRaises(AccessError):
            a.block(WIFI,MAC)
        item, = a.listing()
        a.rows[WIFI][0]['MACAddress']='02:00:00:00:00:12'
        with self.assertRaises(AccessError):
            a.remove(item)
        self.assertEqual(len(a.listing()),1)

    def test_unexpected(self):
        with self.assertRaises(AccessError):
            instances('<root><IF_ERRORID>0</IF_ERRORID></root>','missing')


if __name__=='__main__':
    unittest.main()
