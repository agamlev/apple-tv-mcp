"""Shared setup: builds the pyatv configuration by hand and stores pairing credentials.

mDNS discovery does not cross Tailscale, so the Apple TV's address, ports and service
properties are read from device.json instead of being scanned for. Copy
device.example.json to device.json and fill it in (see the README).
"""
import ipaddress, json, os
from pyatv import conf
from pyatv.const import Protocol, PairingRequirement

DIR = os.path.dirname(os.path.abspath(__file__))
CREDS = os.path.join(DIR, "creds.json")

with open(os.path.join(DIR, "device.json")) as f:
    DEVICE = json.load(f)


def load_creds():
    try:
        with open(CREDS) as f:
            return json.load(f)
    except Exception:
        return {}


def save_cred(proto, value):
    c = load_creds(); c[proto] = value
    with open(CREDS, "w") as f:
        json.dump(c, f)


def _service(key, protocol, creds):
    d = DEVICE[key]
    return conf.ManualService(d["identifier"], protocol, d["port"], d["properties"],
                              credentials=creds.get(protocol.name),
                              pairing_requirement=PairingRequirement.Mandatory)


def build_config(airplay=True):
    creds = load_creds()
    c = conf.AppleTV(ipaddress.IPv4Address(DEVICE["host"]), DEVICE["name"])
    c.add_service(_service("companion", Protocol.Companion, creds))
    if airplay and "airplay" in DEVICE:
        c.add_service(_service("airplay", Protocol.AirPlay, creds))
    return c
