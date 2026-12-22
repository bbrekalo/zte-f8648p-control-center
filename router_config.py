# SPDX-License-Identifier: GPL-3.0-only
"""Per-process router selection and opt-in Windows credential storage."""
import ctypes as ct
from dataclasses import dataclass, asdict
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import tempfile

APP_NAME = 'ZTE F8648P Control Center'
LOCAL = Path(os.environ['LOCALAPPDATA']) / APP_NAME
SAVED = LOCAL / 'login.dpapi'
LEGACY = LOCAL / 'router.xml'
PRIVATE = tuple(IPv4Network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))


@dataclass(frozen=True,repr=False)
class Login:
    ip: str
    username: str
    password: str

    def __post_init__(self):
        try:
            address = IPv4Address(self.ip)
        except ValueError:
            raise ValueError('Enter an IPv4 address without a URL or port.') from None
        if not any(address in net for net in PRIVATE):
            raise ValueError('Enter the private IPv4 address of your router.')
        if not self.username.strip() or not self.password:
            raise ValueError('Enter both your username and password.')


current = None
network = None
interface = ''


def configure(login, adapters=()):
    global current, network, interface
    address = IPv4Address(login.ip)
    matches = [(net,name) for net,name in adapters if address in net]
    network,interface = max(matches,key=lambda item:item[0].prefixlen,
                            default=(IPv4Network((address,24),strict=False),''))
    current = login


def client_ip(value):
    if current is None or value==current.ip:
        return False
    try:
        addr = IPv4Address(value)
    except ValueError:
        return False
    return addr in network and addr not in (network.network_address,network.broadcast_address)


def _protect(data,encrypt):
    class Blob(ct.Structure):
        _fields_ = [('size',ct.c_ulong),('data',ct.c_void_p)]
    buf = ct.create_string_buffer(data)
    src = Blob(len(data),ct.addressof(buf))
    dst = Blob()
    api = ct.windll.crypt32
    fn = api.CryptProtectData if encrypt else api.CryptUnprotectData
    if not fn(ct.byref(src),None,None,None,None,1,ct.byref(dst)):
        raise ct.WinError()
    try:
        return ct.string_at(dst.data,dst.size)
    finally:
        ct.memset(dst.data,0,dst.size)
        ct.windll.kernel32.LocalFree(ct.c_void_p(dst.data))


def load():
    if SAVED.is_file():
        return Login(**json.loads(_protect(SAVED.read_bytes(),False)))


def forget():
    SAVED.unlink(missing_ok=True)
    LEGACY.unlink(missing_ok=True)


def persist(login,remember):
    if not remember:
        forget()
        return
    encrypted = _protect(json.dumps(asdict(login)).encode(),True)
    with tempfile.NamedTemporaryFile(dir=SAVED.parent,delete=False,suffix='.dpapi') as tmp:
        tmp.write(encrypted)
    try:
        Path(tmp.name).replace(SAVED)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    LEGACY.unlink(missing_ok=True)
