# SPDX-License-Identifier: GPL-3.0-only
import router_config as config
from discovery import Discovery, FIELDS as ID_FIELDS, dhcp
import hashlib
import http.cookiejar
import ipaddress
import json
import os
import re
import socket
import subprocess as sp
import threading
import queue
import telemetry
from access import Access, AccessError, VIEW
import time
import urllib.request as web
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urlencode

DB = config.LOCAL / 'history.sqlite3'
WS = Path(os.environ['ProgramFiles']) / 'Wireshark'
FIELDS = ('frame.len ip.src ip.dst ipv6.src ipv6.dst tcp.srcport tcp.dstport '
          'udp.srcport udp.dstport tls.handshake.extensions_server_name _ws.col.Protocol').split()


class NoRedirect(web.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def session(login=None):
    login = login or config.current
    if login is None:
        raise PermissionError('Sign in first')
    base = f'http://{login.ip}/'
    opener = web.build_opener(NoRedirect(),web.ProxyHandler({}),web.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def get(path='', data=None, headers=None):
        body = data if isinstance(data,bytes) else urlencode(data).encode() if data else None
        req = web.Request(base + path, body, {'Referer': base, **(headers or {})})
        with opener.open(req, timeout=6) as response:
            return response.read().decode('utf8', 'replace')
    get()
    route = '?_type=loginData&_tag=login_'
    token = json.loads(get(route+'entry'))['sess_token']
    nonce = ET.fromstring(get(route+'token')).text.strip()
    digest = hashlib.sha256((login.password+nonce).encode()).hexdigest()
    result = json.loads(get(route+'entry', dict(action='login', Username=login.username,
                                              Password=digest, _sessionTOKEN=token)))
    if result.get('loginErrMsg'):
        raise PermissionError('Login rejected')
    get()
    get('?_type=menuView&_tag=mmTopology')
    return get


ALIASES = config.LOCAL.joinpath('aliases.json')


def mapping(path):
    try:
        data = json.loads(path.read_text(encoding='utf8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def compact(value):
    return re.sub('[:. -]', '', value).upper()


def router_name(x):
    host = (x.get('HostName') or '').strip()
    if compact(host) != compact(x['MacAddr']) and host.lower() not in ('','unknown','unnamed','*','none'):
        return host
    if x.get('VendorClassID') == 'PS5':
        return 'PlayStation 5'
    return ''


def devices(get, discovery=None,raw=None):
    data = json.loads(get('?_type=menuData&_tag=topo_lua.lua&Action=GetALLClients'))
    if raw is not None:
        raw.update({x['MacAddr']:x for x in data['clientsData'].values()
                    if isinstance(x,dict) and str(x.get('OnlineStatus'))=='1'})
    if discovery:
        discovery.send('router','','',{
            compact(x['MacAddr']):(x['IpAddr'],dhcp(x.get('HostName'),x.get('VendorClassID'),'Router hostname'))
            for x in data['clientsData'].values()
            if isinstance(x,dict) and str(x.get('OnlineStatus'))=='1'})
    return {x['MacAddr']: (x['IpAddr'], router_name(x),
                           x.get('Essid') or 'Ethernet', int(x.get('TxRateBps') or 0),
                           int(x.get('RxRateBps') or 0), x.get('Ipv6Addr'))
            for x in data['clientsData'].values()
            if isinstance(x, dict) and str(x.get('OnlineStatus')) == '1'}


def interfaces():
    out = sp.check_output([WS/'tshark.exe', '-D'], creationflags=sp.CREATE_NO_WINDOW)
    return {n+' · '+label: n for n, label in re.findall(
        r'^(\d+)\. .*?\((.+)\)\r?$', out.decode(errors='replace'), re.M)}


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.jobs = queue.Queue()
        self.alerts = queue.Queue()
        self.sampler = telemetry.Sampler()
        self.history_error = ''
        self.results = queue.Queue()
        self.clients, self.flows, self.names = {}, {}, {}
        self.bucket = defaultdict(lambda: [0, 0])
        self.router, self.capture = 'Connecting', 'Starting'
        self.last = 0
        self.v6 = {}
        self.procs = []
        self.generation = 0
        self.history = deque(maxlen=900)
        self.vendors = mapping(config.LOCAL.joinpath('oui.json'))
        if not self.vendors and (WS/'manuf').exists():
            for line in (WS/'manuf').read_text(encoding='utf8', errors='replace').splitlines():
                parts = line.split('\t')
                if len(parts)>=3 and len(parts[0])==8:
                    self.vendors[compact(parts[0])] = parts[2]
        self.aliases = mapping(ALIASES)
        self.local_names = {}
        path = config.LOCAL.joinpath('devices.json')
        self.discovery = Discovery(path,mapping(path))

    def identity(self, mac, addr, host):
        key = compact(mac)
        if self.aliases.get(key):
            return self.aliases[key], 'Custom name'
        record = self.discovery.records.get(key)
        if record and (record['rank']>25 or not host):
            return record['name'],record['source']
        if host:
            return host, 'Router'
        name, expiry = self.local_names.get((mac,addr), ('',0))
        if name and expiry > time.time():
            return name, 'Local name lookup'
        vendor = self.vendors.get(key[:6])
        if not vendor:
            return mac, 'No name available'
        short = re.sub(r'(?i)[ ,]+(inc\.?|limited|ltd\.?)$', '', vendor)
        if short.isupper():
            short = short.title().removesuffix(' Technology')
        return short+' · '+key[-4:], 'MAC vendor only: '+vendor

    def lookup_clients(self):
        while not self.stop.wait(.3):
            for mac,(ip,host,*_) in self.clients.items():
                if host or not config.client_ip(ip) or self.local_names.get((mac,ip),('',0))[1]>time.time():
                    continue
                try:
                    name = socket.gethostbyaddr(ip)[0].rstrip('.')
                    if compact(name)==compact(mac) or name==ip:
                        name = ''
                except OSError:
                    name = ''
                self.local_names[mac,ip] = name,time.time()+600
                break

    def start(self):
        self.discovery.start()
        for fn in (self.poll, self.resolve, self.lookup_clients):
            threading.Thread(target=fn, daemon=True).start()

    def poll(self):
        get, errors = getattr(self,"initial_session",None), 0
        self.initial_session = None
        journal = telemetry.Journal(DB)
        next_mesh = 0
        while not self.stop.is_set():
            try:
                get = get or session()
                raw = {}
                clients = devices(get,self.discovery,raw)
                now = time.time()
                if now>next_mesh:
                    next_mesh = now+60
                    try:
                        mesh = json.loads(get('?_type=menuData&_tag=topo_lua.lua'))
                        self.sampler.mesh = {r['DeviceName']:r.get('accdevCount',0) for group in mesh.values()
                            if isinstance(group,dict) for r in group.values() if isinstance(r,dict) and 'DeviceName' in r}
                    except (ValueError,AttributeError):
                        pass
                try:
                    amounts = self.sampler.enrich(get,clients,raw,now)
                except (KeyError,ValueError,ET.ParseError):
                    amounts = {}
                    self.sampler.counters = {}
                    self.sampler.details = {}
                names = {mac:self.identity(mac,*d[:2])[0] for mac,d in clients.items()}
                try:
                    for alert in journal.log(now,clients,amounts,names,self.sampler.health):
                        self.alerts.put(alert)
                    self.history_error = ''
                except telemetry.sqlite3.Error:
                    self.history_error = 'History write failed'
                self.clients = clients
                self.v6 = {d[5]: d[0] for d in clients.values() if d[5] and d[5] != '::'}
                self.last = time.time()
                self.router, errors = 'Online', 0
            except Exception as exc:
                get = None
                errors += 1
                self.router = 'Router error • '+type(exc).__name__
                if errors >= 3 or isinstance(exc, PermissionError):
                    self.router += ' • Restart to retry'
                    return
            try:
                action,args = self.jobs.get(timeout=15 if errors else 3)
            except queue.Empty:
                continue
            message,rows = '',None
            try:
                get = get or session()
                access = Access(get)
                if action in ('block','schedule','reserve'):
                    get(VIEW+'mmTopology')
                    current = devices(get)
                    kind,mac,ip = args[:3]
                    if mac not in current or current[mac][0]!=ip:
                        raise AccessError('Client changed or disconnected. Select it again.')
                    if action=='reserve':
                        if sum(d[0]==ip for d in current.values())!=1:
                            raise AccessError('Ambiguous IP address.')
                        access.reserve(mac,ip)
                        message = 'DHCP reservation verified.'
                    else:
                        access.block(kind,mac,args[3] if action=='schedule' else None)
                        message = kind+' rule verified in the router table.'
                elif action=='release':
                    access.reserve(args[0],args[1],args)
                    message = 'Reservation removed.'
                elif action=='remove':
                    access.remove(args)
                    message = 'Selected rule removed.'
            except Exception as exc:
                message = str(exc) if isinstance(exc,AccessError) else 'Change not confirmed ('+type(exc).__name__+').'
                message += ' Check for partial changes before retrying.'
            try:
                rows = Access(get).bindings() if action in ('reserve','release','bindings') else Access(get).listing()
                get(VIEW+'mmTopology')
            except Exception:
                get = None
                message += ' Rule list unavailable. Refresh to retry.'
            self.results.put((message,rows))

    def resolve(self):
        while not self.stop.wait(.22):
            now = time.time()
            with self.lock:
                peers = [k[1] for k, f in self.flows.items() if not f[3]]
            self.names = {k:v for k,v in self.names.items() if v[1] > now}
            for peer in reversed(peers):
                if peer in self.names:
                    continue
                addr = ipaddress.ip_address(peer)
                if not addr.is_global or addr.is_multicast:
                    self.names[peer] = ('', now+300)
                    continue
                try:
                    name = socket.gethostbyaddr(peer)[0]
                except OSError:
                    name = ''
                self.names[peer] = (name, now+600)
                break

    def local(self, addr):
        if config.client_ip(addr):
            return addr
        return self.v6.get(addr)

    def packet(self, line):
        fields = line.rstrip('\r\n').split('\t')
        length, s, d, s6, d6, ts, td, us, ud, tls, proto = (
            val.split(',',1)[0] for val in fields[:len(FIELDS)])
        if us in ('5353','68','1900') or ud=='1900':
            self.discovery.packet(s or s6,us,ud,fields[len(FIELDS):])
        a, b = s or s6, d or d6
        if not a or not b:
            return
        now, size = time.time(), int(length)
        with self.lock:
            for ip, peer, out in ((self.local(a), b, 1), (self.local(b), a, 0)):
                if not ip or (peer == config.current.ip and '80' in (ts,td)):
                    continue
                port = (td or ud) if out else (ts or us)
                key = ip, peer, port, 'TCP' if ts else 'UDP' if us else proto
                if len(self.flows) >= 5000 and key not in self.flows:
                    self.flows.pop(next(iter(self.flows)))
                f = self.flows.setdefault(key, [0, 0, now, ''])
                f[out] += size
                f[2] = now
                if tls and out:
                    f[3] = tls
                self.bucket[ip][out] += size

    def halt(self):
        self.generation += 1
        for proc in self.procs:
            if proc.poll() is None:
                proc.terminate()
        self.procs.clear()

    def select(self, iface):
        self.halt()
        with self.lock:
            self.flows.clear()
            self.bucket.clear()
            self.history.clear()
        gen = self.generation
        self.capture = 'Waiting for packets'
        opts = dict(stdout=sp.PIPE, stderr=sp.DEVNULL, creationflags=sp.CREATE_NO_WINDOW)
        try:
            cap = sp.Popen([WS/'dumpcap.exe','-i',iface,'-w','-','-f','ip or ip6'], **opts)
            self.procs.append(cap)
            args = [WS/'tshark.exe','-l','-n','-r','-','-T','fields','-E','occurrence=a']
            for field in FIELDS+ID_FIELDS:
                args.extend(['-e',field])
            reader = sp.Popen(args, stdin=cap.stdout, **opts)
            self.procs.append(reader)
            cap.stdout.close()
        except OSError:
            self.halt()
            self.capture = 'Wireshark unavailable'
            return

        def read():
            for raw in reader.stdout:
                if gen != self.generation:
                    return
                try:
                    self.packet(raw.decode(errors='replace'))
                    self.capture = 'Live'
                except ValueError:
                    continue
            if gen == self.generation:
                self.capture = 'Capture stopped • check Npcap'
                if cap.poll() is None:
                    cap.terminate()
        threading.Thread(target=read, daemon=True).start()

    def sample(self, elapsed):
        now = time.time()
        with self.lock:
            packets = {ip:(a*8/elapsed,b*8/elapsed) for ip,(a,b) in self.bucket.items()}
            self.bucket.clear()
            self.flows = {k:f for k,f in self.flows.items() if now-f[2]<300}
            rows = [(k, *f) for k,f in self.flows.items()]
        rates = {mac:d[3:5] for mac,d in self.clients.items()} if now-self.last<12 else {}
        self.history.append((now, packets, rates))
        return rows
