# SPDX-License-Identifier: GPL-3.0-only
"""Local device identities. Only process advertisements for router-listed clients."""
import http.client
import json
import queue
import re
from router_config import client_ip
import threading
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

FIELDS = 'eth.src dns.txt http.location http.server dhcp.hw.mac_addr dhcp.option.hostname dhcp.option.vendor_class_id'.split()


def mac_key(value):
    return re.sub('[:. -]', '', value).upper()


def clean(text):
    text = ' '.join((text or '').split())
    if not text or len(text)>90 or text.lower() in ('unknown','none','unnamed','*','generic','n/a'):
        return ''
    if re.fullmatch('[0-9A-F]{12}',mac_key(text)):
        return ''
    return text


def dhcp(host, vendor, source='DHCP hostname'):
    if vendor == 'PS5':
        return 'PlayStation 5', 'DHCP device family', 70
    return clean(host), source, 25


def mdns(txt, mac):
    fields = {}
    for part in txt.split(','):
        key,sep,val = part.partition('=')
        if sep:
            fields[key.lower()] = val
    if fields.get('mac') and mac_key(fields['mac']) != mac:
        return None
    for key in ('modelname','model','md','ty','usb_mdl'):
        if clean(fields.get(key)):
            return clean(fields[key]), 'mDNS model', 90
    for key in ('devicename','fn','friendlyname'):
        if clean(fields.get(key)):
            return clean(fields[key]), 'mDNS advertised name', 60
    return None


def description(data):
    if len(data)>131072 or b'<!DOCTYPE' in data.replace(b'\x00',b'').upper():
        return None
    device = ET.fromstring(data).find('./{*}device')
    if device is None:
        return None
    def field(name):
        return clean(device.findtext('{*}'+name))
    model,number = field('modelName'),field('modelNumber')
    if model:
        if number and number.lower() not in model.lower() and not re.fullmatch(r'[\d.]+',number):
            model += ' '+number
        return model, 'UPnP model', 95
    return field('friendlyName'), 'UPnP friendly name', 50


def advertised_path(ip, location):
    if not client_ip(ip):
        return None
    url = urlsplit(location)
    if (url.scheme!='http' or url.hostname!=ip or url.username is not None
            or url.fragment or not url.path.startswith('/') or url.path.startswith('//')):
        return None
    return url.port or 80, url.path+('?' + url.query if url.query else '')


def read_description(ip, location):
    target = advertised_path(ip,location)
    if not target:
        return None
    port,path = target
    conn = http.client.HTTPConnection(ip,port,timeout=2)
    try:
        conn.request('GET',path,headers={'Accept':'text/xml, application/xml'})
        response = conn.getresponse()
        if response.status==200:
            return description(response.read(131073))
    finally:
        conn.close()


class Discovery:
    def __init__(self,path,records):
        self.path,self.records = path,records
        self.events = queue.Queue(maxsize=512)
        self.clients,self.pending,self.checked = {},{},{}
        self.dirty = False
        self.error = ''
        self.done = threading.Event()

    def start(self):
        threading.Thread(target=self.worker,daemon=True).start()

    def send(self,*event):
        try:
            self.events.put_nowait(event)
        except queue.Full:
            pass

    def packet(self,src,sport,dport,fields):
        eth,txt,location,server,client,host,vendor = fields
        if sport=='68' and dport=='67' and client and mac_key(client)==mac_key(eth):
            self.send('dhcp',mac_key(client),'',dhcp(host,vendor))
        elif sport=='5353' and txt:
            self.send('mdns',mac_key(eth),src,mdns(txt,mac_key(eth)))
        elif (sport=='1900' or dport=='1900') and location:
            self.send('upnp',mac_key(eth),src,location.split(',')[0])

    def remember(self,key,result):
        if not result:
            return
        name,source,rank = result
        name = clean(name)
        if not name or rank<self.records.get(key,{}).get('rank',0):
            return
        old = self.records.get(key,{})
        if old.get('name')==name and old.get('source')==source:
            return
        self.records[key] = dict(name=name,source=source,rank=rank,identified=int(time.time()))
        self.dirty = True

    def process(self,event):
        kind,key,ip,value = event
        now = time.monotonic()
        if kind=='router':
            current = value
            for mac,(addr,result) in current.items():
                if self.clients.get(mac)!=addr:
                    self.checked.pop(mac,None)
                self.remember(mac,result)
            self.clients = {mac:item[0] for mac,item in current.items()}
            pending,self.pending = self.pending,{}
            for stamp,prior in pending.values():
                if now-stamp<90 and self.clients.get(prior[1]) not in (None,'0.0.0.0'):
                    self.process(prior)
                elif now-stamp<90:
                    self.pending[prior[:2]] = (stamp,prior)
            return
        if key not in self.clients or (ip and self.clients[key]=='0.0.0.0'):
            if len(self.pending)<256:
                self.pending[kind,key] = now,event
            return
        if ip and ip!=self.clients[key] and not ip.startswith('fe80:'):
            return
        if kind=='upnp':
            if now<self.checked.get(key,0) or not advertised_path(ip,value):
                return
            self.checked[key] = now+60
            value = read_description(ip,value)
            if value:
                self.checked[key] = now+3600
        self.remember(key,value)

    def save(self):
        if self.dirty:
            temp = self.path.with_suffix('.tmp')
            temp.write_text(json.dumps(self.records,indent=2),encoding='utf8')
            temp.replace(self.path)
            self.dirty = False
            self.error = ''

    def worker(self):
        while not self.done.is_set():
            try:
                self.process(self.events.get(timeout=.5))
            except (queue.Empty,ValueError,OSError,ET.ParseError,http.client.HTTPException):
                pass
            try:
                self.save()
            except OSError:
                self.error = 'Identity cache unavailable'
