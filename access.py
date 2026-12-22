# SPDX-License-Identifier: GPL-3.0-only
"""F8648P access control. Read back the live tables after each change."""
import base64
import hashlib
import re
from router_config import client_ip
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0,str(Path(__file__).resolve().with_name('.deps')))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

WIFI = 'Wi-Fi'
NET = 'Internet'
POLICY = 'wlan_macfilteraclpolicy'
RULE = 'wlan_macfilterrule'
PARENT = 'firewall_parentctrl'
BIND = 'Localnet_LanMgrIpv4_DHCPStaticRule'
VIEW = '?_type=menuView&_tag='
DATA = '?_type=menuData&_tag='
BANDS = {'DEV.WIFI.AP1':'2.4 GHz','DEV.WIFI.AP5':'5 GHz'}


class AccessError(Exception):
    pass


def normalize(mac):
    mac = mac.lower().replace('-',':')
    if not re.fullmatch(r'(?:[a-f0-9]{2}:){5}[a-f0-9]{2}',mac) or int(mac[:2],16)&1 or not int(mac.replace(':',''),16):
        raise AccessError('Invalid client address.')
    return mac


def instances(xml,tag):
    root = ET.fromstring(xml)
    check(root)
    group = root.find(tag)
    if group is None:
        raise AccessError('Router returned an unexpected rule table.')
    return [{k.text:v.text or '' for k,v in zip(row.findall('ParaName'),row.findall('ParaValue'))}
            for row in group.findall('Instance')]


def check(root):
    if root.findtext('IF_ERRORID')!='0':
        reason = root.findtext('IF_ERRORSTR') or 'Unknown response'
        raise AccessError('Router did not confirm the change. '+reason[:130])


class Access:
    def __init__(self,get):
        self.get = get
        self.key = None

    def read(self,kind):
        if kind==WIFI:
            self.page = self.get(VIEW+'wlanAdvanced')
            policies = instances(self.get(DATA+POLICY+'_lua.lua'),'OBJ_WLANAP_ID')
            self.modes = {p['_InstID']:p['ACLPolicy'] for p in policies}
            return instances(self.get(DATA+RULE+'_lua.lua'),'OBJ_ACLCFG_ID')
        self.page = self.get(VIEW+'parentCtrl')
        return instances(self.get(DATA+PARENT+'_lua.lua'),'OBJ_PARENT_CONTROL_ID')

    def submit(self,tag,fields):
        # Use the same session token and Check header as the router's Apply form.
        match = re.search(r'_sessionTmpToken\s*=\s*"((?:\\x[0-9a-fA-F]{2})+)"',self.page)
        if not match or self.key is None:
            raise AccessError('Router form session unavailable. Refresh the block list.')
        token = bytes.fromhex(match[1].replace('\\x','')).decode()
        body = urlencode(dict(fields,_sessionTOKEN=token)).encode()
        digest = hashlib.sha256(body).hexdigest().encode()
        header = base64.b64encode(self.key.encrypt(digest,padding.PKCS1v15())).decode()
        response = self.get(DATA+tag+'_lua.lua',body,{'Check':header,'X-Requested-With':'XMLHttpRequest'})
        check(ET.fromstring(response))

    def prepare(self):
        html = self.get()
        pem = re.search(r'-----BEGIN PUBLIC KEY-----.*?-----END PUBLIC KEY-----',html,re.S)
        if not pem:
            raise AccessError('Router login expired.')
        self.key = serialization.load_pem_public_key(pem[0].replace('\\n','\n').encode())

    def listing(self):
        result = []
        for kind in (WIFI,NET):
            for r in self.read(kind):
                if kind==WIFI:
                    band = r['Interface']
                    mode = self.modes.get(band)
                    if mode=='Allow':
                        continue
                    status = BANDS.get(band,band)+('' if mode=='Ban' else ' · inactive')
                    mac = normalize(r['MACAddress'])
                else:
                    if r.get('FilterMode')!='NotAllowed' or r.get('Enable')!='1':
                        continue
                    mac = normalize(r['ChildId'])
                    status = schedule_text(r)
                result.append((mac,kind,status,r.get('Name',''),r['_InstID'],r.get('Interface','')))
        return result

    def bindings(self):
        self.page = self.get(VIEW+'lanMgrIpv4')
        return [(normalize(r['MACAddr']),r['IPAddr'],r.get('Name',''),r['_InstID'])
                for r in instances(self.get(DATA+BIND+'_lua.lua'),'OBJ_DHCPBIND_ID')]

    def reserve(self,mac,ip,remove=None):
        mac = normalize(mac)
        self.prepare()
        rows = self.bindings()
        if remove:
            if remove not in rows or remove[:2]!=(mac,ip):
                raise AccessError('Binding changed. Refresh before removing it.')
            fields = dict(IF_ACTION='Delete',_InstID=remove[3])
        else:
            if not client_ip(ip):
                raise AccessError('Select a device with a valid LAN address.')
            if any(m==mac or i==ip for m,i,*_ in rows):
                raise AccessError('MAC or IP already reserved. Existing binding kept.')
            fields = dict(IF_ACTION='Apply',_InstID='-1',MACAddr=mac,IPAddr=ip,Name='CC'+mac.replace(':',''))
        self.submit(BIND,fields)
        if any(r[:2]==(mac,ip) for r in self.bindings())==bool(remove):
            raise AccessError('Router did not verify the DHCP change.')

    def block(self,kind,mac,hours=None):
        mac = normalize(mac)
        hours = hours or HOURS
        if hours!=HOURS and (kind!=NET or not valid_schedule(hours)):
            raise AccessError('Select days and an end time after the start time.')
        self.prepare()
        rows = self.read(kind)
        name = 'CC'+mac.replace(':','')
        if kind==NET:
            if any(normalize(r['ChildId'])==mac for r in rows):
                raise AccessError('A parental control already exists for this device. Review its schedule on the router.')
            self.submit(PARENT,dict(IF_ACTION='Apply',Enable='1',_InstID='-1',ChildId=mac,
                                    Name=name,FilterMode='NotAllowed',**hours))
            if not any(r.get('Name')==name and normalize(r['ChildId'])==mac and
                       r.get('Enable')=='1' and r.get('FilterMode')=='NotAllowed'
                       and all_day(r,hours) for r in self.read(kind)):
                raise AccessError('Could not verify the internet schedule. Check the block list.')
            return
        if kind!=WIFI:
            raise AccessError('Unknown rule type.')
        if set(self.modes)!=set(BANDS) or set(self.modes.values())-{'Disabled','Ban'}:
            raise AccessError('Existing allow-list or unfamiliar network configuration. No policy changed.')
        if any(self.modes.get(r['Interface'])!='Ban' for r in rows):
            raise AccessError('Enabling filtering would activate existing rules. Review them on the router.')
        if 'Disabled' in self.modes.values():
            fields = dict(IF_ACTION='Apply',_InstNum=str(len(self.modes)))
            for i,band in enumerate(self.modes):
                fields['_InstID_'+str(i)] = band
                fields['ACLPolicy_'+str(i)] = 'Ban'
            self.submit(POLICY,fields)
            rows = self.read(WIFI)
        for band in BANDS:
            if self.modes.get(band)!='Ban':
                raise AccessError('Wi-Fi deny-list mode was not verified.')
            def present():
                return any(r['Interface']==band and normalize(r['MACAddress'])==mac for r in rows)
            if not present():
                self.submit(RULE,dict(IF_ACTION='Apply',_InstID='-1',MACAddress=mac,
                                      Name=name+band[-1],Interface=band))
                rows = self.read(WIFI)
                if not present() or self.modes.get(band)!='Ban':
                    raise AccessError('Could not verify both bands. Review the block list for partial changes.')

    def remove(self,item):
        mac,kind,status,name,instance,band = item
        self.prepare()
        rows = self.read(kind)
        for r in rows:
            if r['_InstID']!=instance or r.get('Name','')!=name:
                continue
            if kind==WIFI:
                if (r['Interface']!=band or self.modes.get(band) not in ('Ban','Disabled')
                        or normalize(r['MACAddress'])!=mac):
                    break
            elif kind!=NET or normalize(r['ChildId'])!=mac or r.get('FilterMode')!='NotAllowed':
                break
            self.submit(RULE if kind==WIFI else PARENT,dict(IF_ACTION='Delete',_InstID=instance))
            if any(x['_InstID']==instance and x.get('Name','')==name for x in self.read(kind)):
                raise AccessError('Rule still present after delete.')
            return
        raise AccessError('Rule changed or disappeared. Refresh the list before removing it.')


HOURS = dict(Week='127',StartHour='0',StartMin='0',EndHour='23',EndMin='59')


def all_day(row,expected=HOURS):
    return all(row.get(k,'').isdecimal() and int(row[k])==int(v) for k,v in expected.items())


def valid_schedule(row):
    if not all_day(row) and not all(row.get(k,'').isdecimal() for k in HOURS):
        return False
    week,h,m,end,minute = (int(row[k]) for k in HOURS)
    return 0<week<=127 and max(h,end)<24 and max(m,minute)<60 and (h,m)<(end,minute)


def schedule_text(r):
    if all_day(r):
        return 'Daily · all day'
    if not valid_schedule(r):
        return 'Router schedule'
    week,h,m,end,minute = (int(r[k]) for k in HOURS)
    days = ''.join(d if week & (64>>i) else '–' for i,d in enumerate('SMTWTFS'))
    return f'{days} {h:02}:{m:02}–{end:02}:{minute:02}'
