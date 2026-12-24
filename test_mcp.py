import json, os, sys, urllib.request
DIR = os.path.dirname(os.path.abspath(__file__))
base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
url = f"{base}/{open(os.path.join(DIR,'secret.txt')).read().strip()}/mcp"
def rpc(method, params=None, id=1):
    body = {"jsonrpc": "2.0", "method": method, "id": id}
    if params is not None: body["params"] = params
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
        "User-Agent": "mcp-test"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())
r = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}})
print("init:", r["result"]["serverInfo"], "proto", r["result"]["protocolVersion"])
r = rpc("tools/list", {}, 2)
print("tools:", [t["name"] for t in r["result"]["tools"]])
tool = sys.argv[2] if len(sys.argv) > 2 else "tv_power"
args = json.loads(sys.argv[3]) if len(sys.argv) > 3 else ({"action": "status"} if tool == "tv_power" else {})
r = rpc("tools/call", {"name": tool, "arguments": args}, 3)
print("call:", r["result"]["content"][0]["text"])
