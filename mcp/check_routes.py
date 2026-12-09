"""Check PaariTools Routes from outside Revit (phase 1 of the MCP plan).

Runs with any Python 3.8+ on the same PC as Revit, no packages needed:

    python mcp\\check_routes.py            # finds every running Revit
    python mcp\\check_routes.py 48885      # checks one port only

It asks pyRevit's built-in /routes/sisters for every Revit on this PC, then calls
/paaritools/status on each and prints one line per Revit. Read-only.
"""
import json
import sys
import urllib.request

DEFAULT_PORT = 48884
TIMEOUT_S = 35  # pyRevit gives a handler 30 s on Revit's thread
# Never send localhost calls through a system or corporate proxy.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def get(port, path):
    url = "http://localhost:{0}{1}".format(port, path)
    with _OPENER.open(url, timeout=TIMEOUT_S) as resp:
        return json.loads(resp.read().decode("utf-8"))


def find_ports():
    for port in range(DEFAULT_PORT, DEFAULT_PORT + 5):
        try:
            sisters = get(port, "/routes/sisters")
        except Exception:
            continue
        ports = sorted({int(s["server_port"]) for s in sisters if "server_port" in s})
        return ports or [port]
    return []


def main(argv):
    ports = [int(a) for a in argv[1:]] or find_ports()
    if not ports:
        print("No Routes server answered on ports {0}-{1}. Is Revit open, and is "
              "pyRevit Settings > Routes > Routes Server on?".format(
                  DEFAULT_PORT, DEFAULT_PORT + 4))
        return 1
    failed = 0
    for port in ports:
        try:
            s = get(port, "/paaritools/status")
        except Exception as ex:
            failed += 1
            print("port {0}: FAILED - {1}".format(port, ex))
            continue
        revit = s.get("revit", {})
        print("port {0}: {1} | Revit {2} build {3} | {4} | pyRevit {5} | Python {6} | doc: {7}".format(
            port,
            "OK" if s.get("ok") else "PROBLEM",
            revit.get("sub_version") or revit.get("version"),
            revit.get("build"),
            s.get("dotnet", {}).get("description"),
            s.get("pyrevit"),
            s.get("engine", {}).get("python"),
            revit.get("active_document"),
        ))
        if not s.get("ok"):
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
