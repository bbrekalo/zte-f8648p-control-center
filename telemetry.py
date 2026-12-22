# SPDX-License-Identifier: GPL-3.0-only
"""Read-only router sampling and local time-bucketed network history."""
import sqlite3
import time
import xml.etree.ElementTree as ET

from access import VIEW, DATA


def table(get,tag,allow_partial=False):
    root = ET.fromstring(get(DATA+tag+'_lua.lua'))
    partial = root.findtext('IF_ERRORID')!='0'
    if partial and not allow_partial:
        raise ValueError('Missing router data')
    rows = [{k.text:v.text or '' for k,v in zip(x.findall('ParaName'),x.findall('ParaValue'))}
            for x in root.iter('Instance')]
    return (rows,partial) if allow_partial else rows


def number(value):
    try:
        return int(value)
    except (ValueError,TypeError):
        return 0


def connect(path):
    db = sqlite3.connect(path,timeout=3)
    db.execute('pragma journal_mode=WAL')
    db.executescript("""
    CREATE TABLE IF NOT EXISTS clients(mac TEXT PRIMARY KEY, name TEXT, ip TEXT, first INTEGER,
      last INTEGER, trusted INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS events(t INTEGER, mac TEXT, event TEXT, ip TEXT);
    CREATE INDEX IF NOT EXISTS eventtime ON events(t);
    CREATE TABLE IF NOT EXISTS usage(t INTEGER,mac TEXT,down INTEGER,up INTEGER,
      estimated INTEGER,PRIMARY KEY(t,mac));
    CREATE TABLE IF NOT EXISTS health(t INTEGER PRIMARY KEY,cpu REAL,ram REAL,rx REAL,tx REAL,temp REAL);
    """)
    return db


class Journal:
    def __init__(self,path):
        self.db = connect(path)
        self.previous = None
        self.initialized = self.db.execute('select 1 from clients limit 1').fetchone() is not None
        self.missing = {}
        self.last = 0

    def log(self,now,clients,amounts,names,health):
        t = int(now)
        bucket = t//60*60
        alerts = []
        previous = self.previous if self.previous is not None and now-self.last<30 else None
        if previous is None:
            self.missing.clear()
        online = {}
        with self.db as db:
            for mac,(ip,*_) in clients.items():
                online[mac] = ip
                self.missing.pop(mac,None)
                found = db.execute('select trusted from clients where mac=?',(mac,)).fetchone()
                db.execute('''insert into clients(mac,name,ip,first,last) values(?,?,?,?,?)
                  on conflict(mac) do update set name=excluded.name,ip=excluded.ip,last=excluded.last''',
                  (mac,names[mac],ip,t,t))
                event = ''
                if not found:
                    event = 'New device' if self.initialized else 'First observed'
                    if self.initialized:
                        alerts.append((mac,names[mac],ip))
                elif previous is None:
                    event = 'Online at start'
                elif mac not in previous:
                    event = 'Connected'
                    if not found[0]:
                        alerts.append((mac,names[mac],ip))
                elif ip!=previous[mac]:
                    event = 'IP changed'
                if event:
                    db.execute('insert into events values(?,?,?,?)',(t,mac,event,ip))
                if mac in amounts and previous is not None and mac in previous:
                    db.execute('''insert into usage values(?,?,?,?,?) on conflict(t,mac) do update set
                        down=down+excluded.down,up=up+excluded.up,estimated=max(estimated,excluded.estimated)''',
                        (bucket,mac,*amounts[mac]))
            for mac,ip in (previous or {}).items():
                if mac not in clients:
                    if now-self.missing.setdefault(mac,now)<8:
                        online[mac] = ip
                    else:
                        db.execute('insert into events values(?,?,?,?)',(t,mac,'Disconnected',ip))
                        self.missing.pop(mac,None)
            if health and now-health['time']<60:
                db.execute('insert or replace into health values(?,?,?,?,?,?)',
                    (bucket, sum(health['cores'])/4,health['ram'],health['rx'],health['tx'],health['temp']))
        self.previous,self.last = online,now
        self.initialized |= bool(clients)
        return alerts


class Sampler:
    def __init__(self):
        self.counters = {}
        self.last = 0
        self.health = {}
        self.ports = []
        self.details = {}
        self.mesh = {}

    def diagnostics(self,get):
        get(VIEW+'statusMgr')
        stats = {k:v for row in table(get,'devmgr_statusmgr') for k,v in row.items()}
        get(VIEW+'ponopticalinfo')
        rows,partial = table(get,'optical_info',True)
        fiber = {k:v for row in rows for k,v in row.items()}
        self.health = dict(partial=partial,time=time.time(),cores=[int(stats['CpuUsage'+str(i)]) for i in range(1,5)],
            ram=int(stats['MemUsage']),uptime=number(stats.get('PowerOnTime')),rx=float(fiber['RxPower']),
            tx=float(fiber['TxPower']),temp=float(fiber['Temp']),volt=float(fiber['Volt'])/1000,
            current=float(fiber['Current']))

    def enrich(self,get,clients,raw,now):
        elapsed = now-self.last
        rows = []
        try:
            if now-self.health.get('time',0)>30:
                try:
                    self.diagnostics(get)
                except (ValueError,KeyError,ET.ParseError):
                    pass
            get(VIEW+'localNetStatus')
            rows = table(get,'wlan_client_stat')
            self.ports = table(get,'status_lan_info')
        finally:
            get(VIEW+'mmTopology')
        wifi = {x['MACAddress'].lower():x for x in rows if x.get('MACAddress') and 'TXBytes' in x}
        details,counters,amounts = {},{},{}
        for mac,client in list(clients.items()):
            x = raw[mac]
            w = wifi.get(mac.lower(),{})
            source = 'Router estimate'
            if w and w['TXBytes'].isdigit() and w.get('RXBytes','').isdigit():
                values = int(w['TXBytes']),int(w['RXBytes'])
                counters[mac] = values
                if mac in self.counters and 0.5<elapsed<15:
                    delta = [v-old for v,old in zip(values,self.counters[mac])]
                    if min(delta)>=0:
                        amounts[mac] = (*delta,0)
                        clients[mac] = (*client[:3],*(round(v*8/elapsed) for v in delta),client[5])
                        source = 'Wi-Fi counters'
            if mac not in amounts and 0.5<elapsed<15 and mac in self.details:
                amounts[mac] = (round(client[3]*elapsed/8),round(client[4]*elapsed/8),1)
            details[mac] = dict(parent=x.get('parent') or 'Unknown',signal=number(w.get('RSSI') or x.get('Rssi')),
                snr=number(w.get('SNR') or x.get('SNR')),speed=number(x.get('LinkSpeed')),
                mode=x.get('WirelessMode') or 'Ethernet',width=w.get('BAND',''),source=source,
                band={'0':'Wired','1':'2.4 GHz','2':'5 GHz'}.get(str(x.get('AccessType')),'Unknown'),
                since=number(x.get('AssocTime')))
        self.counters,self.details,self.last = counters,details,now
        return amounts
