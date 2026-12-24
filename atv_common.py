"""Shared setup: builds the pyatv configuration by hand and stores pairing credentials.

mDNS discovery does not cross Tailscale, so the Apple TV's address, ports and service
properties are read from device.json instead of being scanned for. Copy
device.example.json to device.json and fill it in (see the README).

The Companion port can change, so connect() scans for the new one when it is refused.
"""
import asyncio, ipaddress, json, os, sys, time
import pyatv
from pyatv import conf
from pyatv.const import Protocol, PairingRequirement

DIR = os.path.dirname(os.path.abspath(__file__))
CREDS = os.path.join(DIR, "creds.json")
PORT_FILE = os.path.join(DIR, "companion_port.txt")  # last port found by scanning, overrides device.json
SCAN_PORTS = range(49152, 65536)  # the Apple TV picks its Companion port from this range
SCAN_COOLDOWN = 300  # seconds to wait after a scan that found nothing

DEVICE = None


def load_device():
    """Read device.json on first use, so the server can start and list its tools without it."""
    global DEVICE
    if DEVICE is None:
        path = os.path.join(DIR, "device.json")
        if not os.path.exists(path):
            raise RuntimeError("device.json is missing. Copy device.example.json to device.json "
                               "and fill in your Apple TV's details (see the README).")
        with open(path) as f:
            DEVICE = json.load(f)
    return DEVICE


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


def companion_port():
    try:
        with open(PORT_FILE) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return load_device()["companion"]["port"]


def _service(key, protocol, creds, port=None):
    d = load_device()[key]
    return conf.ManualService(d["identifier"], protocol, port or d["port"], d["properties"],
                              credentials=creds.get(protocol.name),
                              pairing_requirement=PairingRequirement.Mandatory)


def build_config(airplay=True, port=None):
    creds = load_creds()
    DEVICE = load_device()
    c = conf.AppleTV(ipaddress.IPv4Address(DEVICE["host"]), DEVICE["name"])
    c.add_service(_service("companion", Protocol.Companion, creds, port or companion_port()))
    if airplay and "airplay" in DEVICE:
        c.add_service(_service("airplay", Protocol.AirPlay, creds))
    return c


async def _is_open(port, timeout):
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(load_device()["host"], port), timeout)
    except (OSError, asyncio.TimeoutError):
        return False
    w.close()
    return True


async def _is_companion(port):
    """True only if the paired Apple TV answers there: the stored credentials must verify."""
    try:
        atv = await asyncio.wait_for(
            pyatv.connect(build_config(airplay=False, port=port), asyncio.get_running_loop()), 6)
    except Exception:
        return False
    atv.close()
    return True


def _socket_budget(wanted):
    """Raise the open-file limit if it is lower than the scan needs (macOS defaults to 256)."""
    try:
        import resource
    except ImportError:  # Windows has no such limit
        return wanted
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    need = wanted + 200
    if soft != resource.RLIM_INFINITY and soft < need:
        soft_new = need if hard == resource.RLIM_INFINITY else min(need, hard)
        try:
            resource.setrlimit(resource.RLIMIT_NOFILE, (soft_new, hard))
            soft = soft_new
        except (ValueError, OSError):
            pass
        return max(20, min(wanted, soft - 200))
    return wanted


async def find_companion_port(timeout=1.5, concurrency=1500):
    """Scan for the Companion port. mDNS does not cross Tailscale, so it cannot be looked up."""
    ports, hits = iter(SCAN_PORTS), asyncio.Queue()
    async def worker():
        for p in ports:
            if await _is_open(p, timeout):
                hits.put_nowait(p)
    async def scan():
        await asyncio.gather(*(worker() for _ in range(_socket_budget(concurrency))))
        hits.put_nowait(None)  # end of scan
    task = asyncio.create_task(scan())
    try:
        while (p := await hits.get()) is not None:
            if await _is_companion(p):
                return p
        return None
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


_last_failed_scan = None


async def connect(airplay=True):
    """Connect to the Apple TV. If its Companion port has moved, find the new one and remember it."""
    global _last_failed_scan
    async def attempt():
        return await asyncio.wait_for(
            pyatv.connect(build_config(airplay=airplay), asyncio.get_running_loop()), 15)
    try:
        return await attempt()
    except ConnectionRefusedError:
        # Refused means the Apple TV is up. Scan only if it is the Companion port that is closed.
        if await _is_open(companion_port(), 3):
            raise
        if _last_failed_scan is not None and time.monotonic() - _last_failed_scan < SCAN_COOLDOWN:
            raise
        port = await find_companion_port()
        if port is None:
            _last_failed_scan = time.monotonic()
            raise
        with open(PORT_FILE, "w") as f:
            f.write(str(port))
        print(f"Companion port changed, now {port}", file=sys.stderr, flush=True)  # stdout belongs to --stdio
        return await attempt()
