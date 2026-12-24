import asyncio, sys, pyatv
from atv_common import build_config

async def main():
    cmd = sys.argv[1]; args = sys.argv[2:]
    airplay = "--noairplay" not in args
    args = [a for a in args if a != "--noairplay"]
    loop = asyncio.get_running_loop()
    atv = await pyatv.connect(build_config(airplay=airplay), loop)
    try:
        if cmd == "apps":
            for a in sorted(await atv.apps.app_list(), key=lambda a: a.name or ""):
                print(a.name, "|", a.identifier)
        elif cmd == "power":
            print("power_state:", atv.power.power_state.name)
        elif cmd == "on":
            await atv.power.turn_on(); print("sent turn_on")
        elif cmd == "off":
            await atv.power.turn_off(); print("sent turn_off")
        elif cmd == "launch":
            await atv.apps.launch_app(args[0]); print("launched", args[0])
        elif cmd == "button":
            await getattr(atv.remote_control, args[0])(); print("pressed", args[0])
        elif cmd == "home2":  # double press: opens the app switcher
            from pyatv.const import InputAction
            await atv.remote_control.home(action=InputAction.DoubleTap); print("double-pressed home")
        elif cmd == "swipeup":  # touch swipe up: closes the focused app in the app switcher
            await atv.touch.swipe(500, 800, 500, 100, 250); print("swiped up")
        elif cmd == "textget":  # is a text field focused, and what does it hold
            await asyncio.sleep(1.5)
            print("focus:", atv.keyboard.text_focus_state.name, "| text:", repr(await atv.keyboard.text_get()))
        elif cmd == "text":
            await atv.keyboard.text_set(args[0]); print("text set")
        elif cmd == "playing":
            print(await atv.metadata.playing())
        else:
            print("unknown command")
        await asyncio.sleep(0.5)
    finally:
        atv.close()
        await asyncio.sleep(0.3)
asyncio.run(main())
