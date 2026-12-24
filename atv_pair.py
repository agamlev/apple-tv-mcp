import asyncio, os, sys, time, pyatv
from pyatv.const import Protocol
from atv_common import build_config, save_cred, DIR

PROTO = sys.argv[1]  # Companion | AirPlay
PINFILE = os.path.join(DIR, "pin.txt")

async def main():
    if os.path.exists(PINFILE):
        os.remove(PINFILE)
    loop = asyncio.get_running_loop()
    config = build_config()
    proto = Protocol[PROTO]
    pairing = await pyatv.pair(config, proto, loop)
    try:
        await pairing.begin()
        print("PIN_SHOWN device_provides_pin=%s" % pairing.device_provides_pin, flush=True)
        deadline = time.time() + 240
        while not os.path.exists(PINFILE) and time.time() < deadline:
            await asyncio.sleep(1)
        if not os.path.exists(PINFILE):
            print("TIMEOUT waiting for pin"); return
        pin = open(PINFILE).read().strip()
        os.remove(PINFILE)
        pairing.pin(pin)
        await pairing.finish()
        if pairing.has_paired:
            save_cred(PROTO, pairing.service.credentials)
            print("PAIRED_OK", PROTO)
        else:
            print("PAIRING_FAILED", PROTO)
    finally:
        await pairing.close()
asyncio.run(main())
