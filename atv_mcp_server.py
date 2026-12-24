"""Apple TV remote-control MCP server (pyatv over Tailscale).

Runs on the always-on home server. The secret URL path is read from secret.txt
next to this file. Start: py atv_mcp_server.py

With --stdio it speaks MCP over stdin/stdout instead (no secret needed), for local
clients and for registries that inspect the tool list.
"""
import asyncio, os, re, sys
from typing import Literal

import pyatv
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from atv_common import build_config, DIR

PORT = 8765

BUTTONS = ["up", "down", "left", "right", "select", "menu", "home", "home_hold", "top_menu",
           "play", "pause", "play_pause", "stop", "next", "previous",
           "skip_forward", "skip_backward", "volume_up", "volume_down", "screensaver"]

INSTRUCTIONS = (
    "Controls the Apple TV in the user's living room (and through it the TV, which turns on and off "
    "with the Apple TV over HDMI). "
    "To turn the TV on and open an app, use tv_start (one call). "
    "To play music on the TV: tv_start 'Spotify', then use the Spotify connector: list devices, "
    "transfer playback to the device named 'Apple TV', and play. "
    "The screen cannot be seen from here. "
    "Apple TV app: tv_open with a full https://tv.apple.com/... show or movie link opens that title's "
    "page (tested); the user then presses play. Use a real link found by web search, never a guessed id. "
    "Netflix: opening a specific show is NOT possible. Netflix deep links (title, watch, search) only "
    "land on the Netflix home screen, and Netflix does not accept typed text. Open the app with "
    "tv_open 'Netflix' and tell the user to pick the show with their remote; never say a show was opened. "
    "YouTube: tv_open with any YouTube video link (or youtu.be link) plays that video (tested); the "
    "result line says what is actually playing, so report that. Use a real link found by search. "
    "To help the user find something, use tv_search: it opens the tvOS search screen and types the "
    "query, and the user then picks a result with their remote (results there do not include Netflix). "
    "Do not try to pick a result or navigate menus blindly with tv_remote unless the user tells you "
    "what is on the screen. tv_now_playing reports what is playing, when it is available."
)

mcp = MCPServer("Apple TV", instructions=INSTRUCTIONS)
_lock = asyncio.Lock()


async def _with_atv(fn):
    async with _lock:
        loop = asyncio.get_running_loop()
        try:
            atv = await asyncio.wait_for(pyatv.connect(build_config(), loop), timeout=15)
        except Exception as e:  # unreachable, asleep too deep, pairing lost
            return f"Could not reach the Apple TV: {type(e).__name__}: {e}"
        try:
            return await asyncio.wait_for(fn(atv), timeout=30)
        except Exception as e:
            return f"Command failed: {type(e).__name__}: {e}"
        finally:
            atv.close()
            await asyncio.sleep(0.2)


@mcp.tool()
async def tv_power(action: Literal["on", "off", "status"]) -> str:
    """Turn the Apple TV (and the TV with it) on or off, or report whether it is on."""
    async def run(atv):
        if action == "on":
            await atv.power.turn_on()
            await asyncio.sleep(4)
        elif action == "off":
            await atv.power.turn_off()
            await asyncio.sleep(3)
        return f"Apple TV power state: {atv.power.power_state.name}"
    return await _with_atv(run)


_YT = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/)|youtu\.be/|^youtube://watch\?v=)([\w-]{11})")


def _youtube_link(target):
    """The only YouTube link form the Apple TV app honours, or None if target is not a video link."""
    m = _YT.search(target)
    return f"youtube://www.youtube.com/watch?v={m.group(1)}" if m else None


async def _playing_summary(atv):
    try:
        playing = await atv.metadata.playing()
        app = atv.metadata.app
    except Exception as e:
        return f"could not read what is playing ({type(e).__name__})"
    bits = [app.name if app and app.name else "unknown app", playing.device_state.name]
    if playing.title:
        bits.append(f"'{playing.title}'")
    if playing.artist:
        bits.append(f"by {playing.artist}")
    return ", ".join(bits)


def _find_app(apps, target):
    low = target.strip().lower()
    return next((a for a in apps if a.identifier.lower() == low), None) \
        or next((a for a in apps if (a.name or "").lower() == low), None) \
        or next((a for a in apps if low in (a.name or "").lower()), None)


@mcp.tool()
async def tv_start(app: str) -> str:
    """Turn the Apple TV (and the TV) on if needed and open an app, in one call.

    app is an app name or identifier (for example 'Spotify', 'Netflix', 'YouTube').
    Prefer this to calling tv_power and tv_open separately.
    """
    async def run(atv):
        was_on = atv.power.power_state.name == "On"
        if not was_on:
            await atv.power.turn_on()
            await asyncio.sleep(5)
        apps = await atv.apps.app_list()
        match = _find_app(apps, app)
        if not match:
            names = ", ".join(sorted(a.name or a.identifier for a in apps))
            return f"No app matching '{app}'. Installed apps: {names}"
        await atv.apps.launch_app(match.identifier)
        await asyncio.sleep(3)
        power = "was already on" if was_on else f"turned on (state now: {atv.power.power_state.name})"
        return f"Apple TV {power}. Opened {match.name} ({match.identifier})."
    return await _with_atv(run)


@mcp.tool()
async def tv_list_apps() -> str:
    """List the apps installed on the Apple TV, as 'name | identifier' lines."""
    async def run(atv):
        apps = await atv.apps.app_list()
        return "\n".join(f"{a.name} | {a.identifier}" for a in sorted(apps, key=lambda a: a.name or ""))
    return await _with_atv(run)


@mcp.tool()
async def tv_open(target: str) -> str:
    """Open an app or a deep link on the Apple TV.

    target is an app name (for example 'Spotify', 'Netflix', 'YouTube'), an app identifier
    (for example 'com.netflix.Netflix'), or a link. A YouTube video link plays that video and
    the result says what is playing. https://tv.apple.com/... links open the title's page in
    the Apple TV app. Netflix links do not open the show: they only reach the Netflix home
    screen. Turn the Apple TV on first.
    """
    async def run(atv):
        t = target.strip()
        yt = _youtube_link(t)
        if yt:
            await atv.apps.launch_app(yt)
            await asyncio.sleep(9)
            return f"Sent the video to YouTube. Now playing: {await _playing_summary(atv)}"
        if "://" in t:
            await atv.apps.launch_app(t)
            return f"Opened link: {t}"
        apps = await atv.apps.app_list()
        match = _find_app(apps, t)
        if not match:
            names = ", ".join(sorted(a.name or a.identifier for a in apps))
            return f"No app matching '{t}'. Installed apps: {names}"
        await atv.apps.launch_app(match.identifier)
        return f"Opened {match.name} ({match.identifier})"
    return await _with_atv(run)


@mcp.tool()
async def tv_remote(buttons: list[str], delay_ms: int = 400) -> str:
    """Press remote-control buttons on the Apple TV, in order.

    Allowed buttons: up, down, left, right, select, menu (back), home, home_hold, top_menu,
    play, pause, play_pause, stop, next, previous, skip_forward, skip_backward,
    volume_up, volume_down, screensaver. The screen is not visible from here.
    """
    bad = [b for b in buttons if b not in BUTTONS]
    if bad:
        return f"Unknown buttons: {bad}. Allowed: {BUTTONS}"
    if len(buttons) > 40:
        return "Too many buttons in one call (max 40)."
    async def run(atv):
        for b in buttons:
            if b in ("volume_up", "volume_down"):
                await getattr(atv.audio, b)()
            else:
                await getattr(atv.remote_control, b)()
            await asyncio.sleep(max(50, min(delay_ms, 3000)) / 1000)
        return "Pressed: " + ", ".join(buttons)
    return await _with_atv(run)


@mcp.tool()
async def tv_type_text(text: str) -> str:
    """Type text into the text field that is currently focused on the Apple TV (for example a search box)."""
    async def run(atv):
        return await _type_checked(atv, text)
    return await _with_atv(run)


async def _type_checked(atv, text):
    await asyncio.sleep(1.0)  # let the keyboard focus event arrive after connecting
    before = await atv.keyboard.text_get()
    if before is None:
        return ("No text field is focused on the Apple TV, so nothing was typed "
                f"(keyboard state: {atv.keyboard.text_focus_state.name}).")
    await atv.keyboard.text_set(text)
    await asyncio.sleep(0.5)
    after = await atv.keyboard.text_get()
    if after == text:
        return f"Typed: {text}"
    return f"Sent '{text}', but the field now holds: {after!r}"


@mcp.tool()
async def tv_search(query: str) -> str:
    """Open the tvOS search screen and type a query into it.

    Goes to the home screen first, opens Search, and types. The user then picks a result
    with their own remote: results cannot be seen or reliably selected from here.
    """
    async def run(atv):
        await atv.remote_control.home()
        await asyncio.sleep(1.5)
        await atv.apps.launch_app("com.apple.TVSearch")
        await asyncio.sleep(3)
        # The search screen often opens with the cursor outside the keyboard (or with no
        # cursor at all), and typing only works once the cursor is inside the keyboard,
        # which sits on the right-hand side of the screen.
        for key in (None, "right", "right", "up", "right", "right", "right"):
            if key:
                await getattr(atv.remote_control, key)()
                await asyncio.sleep(0.7)
            if await atv.keyboard.text_get() is not None:
                break
        result = await _type_checked(atv, query)
        if result.startswith("Typed"):
            return f"Search screen is open with '{query}' typed. The user picks a result with their remote."
        return "Opened the search screen, but typing failed: " + result
    return await _with_atv(run)


@mcp.tool()
async def tv_now_playing() -> str:
    """Report what is playing on the Apple TV right now: app, title and playback state."""
    async def run(atv):
        try:
            playing = await atv.metadata.playing()
        except Exception as e:
            return f"Now-playing information is not available: {type(e).__name__}: {e}"
        try:
            app = atv.metadata.app
            app_text = f"{app.name} ({app.identifier})" if app else "unknown"
        except Exception:
            app_text = "unknown"
        parts = [f"App: {app_text}", f"State: {playing.device_state.name}"]
        for label, value in (("Title", playing.title), ("Series", playing.series_name),
                             ("Artist", playing.artist), ("Album", playing.album)):
            if value:
                parts.append(f"{label}: {value}")
        if playing.season_number is not None and playing.episode_number is not None:
            parts.append(f"Season {playing.season_number}, episode {playing.episode_number}")
        if playing.position is not None and playing.total_time:
            parts.append(f"Position: {playing.position}s of {playing.total_time}s")
        return "\n".join(parts)
    return await _with_atv(run)


if __name__ == "__main__":
    if "--stdio" in sys.argv:
        mcp.run("stdio")
        sys.exit(0)
    SECRET = open(os.path.join(DIR, "secret.txt")).read().strip()
    mcp.run("streamable-http", host="127.0.0.1", port=PORT,
            streamable_http_path=f"/{SECRET}/mcp", stateless_http=True, json_response=True,
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
