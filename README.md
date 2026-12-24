# apple-tv-mcp

A small MCP server that lets Claude control an Apple TV: turn it on and off, open apps, play a YouTube video, type into search, and report what is playing. I use it from my phone: "turn on the TV and put on some music".

<p align="center"><img src="demo.gif" alt="A chat with Claude that turns on the TV, plays a playlist, lowers the volume and skips a song" width="360"></p>

It is about 500 lines of Python on top of [pyatv](https://pyatv.dev). Built in one evening in Claude Code, with Claude Fable 5.2 doing the building.

[![CI](https://github.com/agamlev/apple-tv-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/agamlev/apple-tv-mcp/actions/workflows/ci.yml)
[![agamlev/apple-tv-mcp MCP server](https://glama.ai/mcp/servers/agamlev/apple-tv-mcp/badges/score.svg)](https://glama.ai/mcp/servers/agamlev/apple-tv-mcp)

The server is also listed on [Glama](https://glama.ai/mcp/servers/agamlev/apple-tv-mcp), where you can browse its tools and quality score.

To look at the tools without an Apple TV, run `python atv_mcp_server.py --stdio`: it starts over stdin/stdout and needs no `device.json` or secret until a tool is actually called.

## How it is wired

```
Claude (phone / web / Claude Code)
   |  custom connector
   v
https://tv.example.com/<secret>/mcp     Cloudflare Tunnel
   v
always-on machine, atv_mcp_server.py on 127.0.0.1:8765
   |  pyatv, Companion + AirPlay protocols, over Tailscale
   v
Apple TV
```

The server is added to Claude once, as a custom connector on the account (Settings, Connectors, add custom connector, paste the URL). From then on it is available everywhere that account is signed in: the phone app, the web, the desktop app and Claude Code. That is why it needs a public HTTPS address and not just a local MCP config.

The server does not have to sit in the same house as the Apple TV. Mine runs on my brother's always-on machine and reaches the Apple TV over Tailscale (there is a Tailscale app for tvOS). It runs anywhere Python does: Linux, macOS or Windows. If your server is on the same network as the Apple TV you can skip Tailscale.

## Tools

| Tool | What it does |
|---|---|
| `tv_start` | Turns the TV on if needed and opens an app, in one call |
| `tv_power` | On, off, or status |
| `tv_open` | Opens an app by name, or a link (see below) |
| `tv_search` | Opens tvOS search and types a query |
| `tv_type_text` | Types into the focused text field |
| `tv_remote` | Presses remote buttons in order |
| `tv_list_apps` | Lists installed apps |
| `tv_now_playing` | App, title and playback state (needs AirPlay pairing) |

## What works and what does not

- **Power, apps, remote buttons:** work. The TV follows the Apple TV over HDMI-CEC.
- **YouTube:** any video link plays that video. `tv_open` rewrites it to the one form the app honours.
- **Apple TV app:** a `https://tv.apple.com/...` link opens that title's page.
- **Spotify:** open the app with this server, then use a Spotify connector to transfer playback to the Apple TV.
- **Netflix:** you can open the app, and that is all. It ignored every deep link I tried, in every app state.

## Things that were not obvious

- **mDNS does not cross Tailscale**, so pyatv cannot discover the Apple TV. The address, ports and service properties are written by hand in `device.json`.
- **The Companion port can change.** Mine moved from 49153 to 50760 and every tool started failing with a refused connection. When that happens the server now scans 49152-65535, checks each open port against the stored pairing keys, saves the right one in `companion_port.txt` and reconnects. It took about 13 seconds over Tailscale. That file overrides the port in `device.json`; delete it if you edit the port by hand.
- **YouTube only honours `youtube://www.youtube.com/watch?v=<id>`.** `youtube://watch?v=<id>` just brings the app forward, and an `https://` link is rejected outright.
- **Typing in tvOS search only works when the cursor is inside the on-screen keyboard.** The screen sometimes opens with the cursor elsewhere, so `tv_search` nudges it right until a text field reports as focused.
- **Closing an app remotely** is a double press on Home followed by a touch swipe up. Pressing Up does nothing. (`atv_cmd.py home2`, then `atv_cmd.py swipeup`.)
- **Claude cannot see the screen.** An early version of the typing tool returned "Typed" when nothing had been typed, and Claude reported success. Every tool that can now reads the result back (field contents, what is playing) before it answers.
- **pyatv 0.18.0 needs `srptools==1.0.1`.** Version 2.0.0 breaks pairing. `atvremote` crashed on Python 3.14, which is why the helper scripts exist.
- **Pairing times out in about a minute**, so start it only when you are in front of the TV.

## Build it with your own Claude

The details differ for every home (which machine is always on, how it reaches the Apple TV, which domain you own), so the easiest way to get this running is to hand the repo to Claude Code and let it adapt it. Clone the repo, open it in Claude Code, and paste this:

```
I want Claude to control my Apple TV through an MCP server, using the code in
this repo (read README.md and all the .py files first).

My setup:
- Always-on machine that will run the server: <OS, and how you reach it, e.g. "this Mac" or "ssh user@host">
- Apple TV: <model, tvOS version, its name in Settings>
- Network between them: <same LAN / Tailscale / other>
- Public address for the connector: <a domain on Cloudflare I can use / none yet>

Do this in order, and check each step before moving on:

1. Install Python dependencies from requirements.txt on the server machine.
   Keep srptools at 1.0.1.
2. Fill in device.json from device.example.json. Find the real values by
   browsing mDNS from a machine on the Apple TV's own network
   (dns-sd -B _companion-link._tcp, then dns-sd -L "<name>" _companion-link._tcp,
   and the same for _airplay._tcp). Use the Apple TV's Tailscale address as
   "host" if the server reaches it over Tailscale.
3. Pair. Run "python -u atv_pair.py Companion", tell me to read the code from
   the TV, and write it to pin.txt next to the script. Then do the same for
   AirPlay. Start each pairing only when I say I am in front of the TV: the
   code expires in about a minute.
4. Verify with atv_cmd.py: power, apps, playing. Ask me what I see on the TV
   whenever a result cannot be confirmed from the output.
5. Put a long random string in secret.txt. Do not print it or copy it into
   any other file.
6. Run atv_mcp_server.py and test it locally with test_mcp.py.
7. Expose it with a Cloudflare Tunnel (tunnel-config.example.yml) so that
   https://<my-host>/<secret>/mcp reaches 127.0.0.1:8765, and test again with
   test_mcp.py https://<my-host>.
8. Make the server and the tunnel start on their own (launchd, systemd, or
   Windows scheduled tasks using run_server.cmd and run_tunnel.cmd).
9. Tell me the exact URL to add as a custom connector in Claude, without
   writing the secret anywhere else.

Rules: you cannot see the TV screen, so never report that something appeared
on it unless a tool read it back or I told you. Send one attempt, then ask me
one clear question. Do not touch anything on the server machine outside this
project's folder.
```

## Files

| File | Role |
|---|---|
| `atv_mcp_server.py` | The MCP server (streamable HTTP, stateless) |
| `atv_common.py` | Builds the pyatv configuration from `device.json`, stores pairing credentials, finds the Companion port again if it changes |
| `atv_pair.py` | Pairing: `python -u atv_pair.py Companion` or `AirPlay`, waits for `pin.txt` |
| `atv_cmd.py` | Direct commands for testing: `power`, `on`, `off`, `apps`, `launch`, `button`, `text`, `textget`, `playing`, `home2`, `swipeup` |
| `test_mcp.py` | Calls the server over HTTP: `python test_mcp.py [base-url] [tool] [json-args]` |
| `device.example.json` | Template for the Apple TV's address and service properties |
| `tunnel-config.example.yml` | Template for the Cloudflare Tunnel |
| `run_server.cmd`, `run_tunnel.cmd` | Optional wrappers for Windows scheduled tasks. On Linux or macOS use systemd or launchd instead |

## A note on security

The only thing protecting the server is the random string in the URL path. Anyone who has the full URL can control your TV. Keep `secret.txt`, `creds.json` and `device.json` out of version control (the `.gitignore` already does), and change the secret if the URL leaks.

## License

MIT. See [LICENSE](LICENSE).
