"""PaariTools MCP server: lets Claude Desktop or Claude Code read the open Revit model.

Claude starts this script itself over stdio (see README.md in this folder). It forwards
each tool call to the PaariTools pyRevit Routes API inside Revit on this PC:

    Claude  --stdio-->  this server  --HTTP localhost + token-->  Revit (pyRevit Routes)

Phase 2: read-only tools only. Nothing here can change, save or close a model.
"""
from __future__ import annotations

import json
import os
import pathlib
import threading
import urllib.error
import urllib.request
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

DEFAULT_PORT = int(os.environ.get("PAARITOOLS_REVIT_PORT", "48884"))
# pyRevit 5.x waits for Revit with no time limit; a busy Revit (dialog open) would hang us.
TIMEOUT_S = float(os.environ.get("PAARITOOLS_TIMEOUT", "120"))
TOKEN_FILE = pathlib.Path(os.environ.get("PAARITOOLS_TOKEN_FILE") or (
    pathlib.Path(os.environ.get("APPDATA", str(pathlib.Path.home()))) / "PaariTools" / "mcp-token.txt"))

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False,
                            idempotent_hint=True, open_world_hint=False)

# Never route localhost calls through a system or corporate proxy.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
# pyRevit runs one Revit request at a time; send them one at a time too.
_lock = threading.Lock()
_state = {"port": DEFAULT_PORT}


class RevitError(ToolError):
    """A problem worth showing to the user in plain words; Claude sees the message."""


def _http(method: str, path: str, body: dict | None = None, port: int | None = None) -> Any:
    port = port or _state["port"]
    url = f"http://localhost:{port}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with _lock, _opener.open(req, timeout=TIMEOUT_S) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as ex:
        try:
            payload = json.loads(ex.read().decode("utf-8"))
        except Exception:
            payload = {"error": str(ex)}
        raise RevitError(payload.get("error") or str(ex)) from None
    except (urllib.error.URLError, ConnectionError) as ex:
        raise RevitError(
            f"Revit is not answering on port {port}. Check that Revit is open, that "
            "pyRevit Settings > Routes > Routes Server is on, and that PaariTools is "
            f"loaded (PaariTools > AI > Routes Check). Details: {ex}") from None
    except TimeoutError:
        raise RevitError(
            f"Revit did not answer within {TIMEOUT_S:.0f} s. It may be busy or showing a "
            "dialog. Close the dialog and try again.") from None


def _token() -> str:
    try:
        tok = TOKEN_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        tok = ""
    if not tok:
        raise RevitError(f"No pairing token at {TOKEN_FILE}. Open Revit with PaariTools "
                         "loaded once; it creates the token.")
    return tok


def call(tool: str, **args: Any) -> Any:
    args = {k: v for k, v in args.items() if v is not None}
    reply = _http("POST", f"/paaritools/tool/{tool}", {"token": _token(), "args": args})
    if not reply.get("ok"):
        raise RevitError(reply.get("error") or "Revit returned an error.")
    return reply["result"]


mcp = MCPServer(
    name="paaritools-revit",
    instructions=(
        "Tools for reading the Autodesk Revit model that is open on this PC, through the "
        "user's PaariTools pyRevit extension. All tools are read-only. Start with "
        "revit_status. Element ids are integers. Lists are capped; when 'truncated' is true, "
        "narrow the search instead of raising the limit. Revit runs one request at a time, "
        "so call tools one after another, not in parallel."
    ),
)


@mcp.tool(annotations=READ_ONLY)
def list_revits() -> list[dict]:
    """List every Revit running on this PC with pyRevit Routes on, and the port of each.
    Use select_revit to switch when more than one is open."""
    for port in range(DEFAULT_PORT, DEFAULT_PORT + 5):
        try:
            servers = _http("GET", "/routes/sisters", port=port)
        except RevitError:
            continue
        return [{"version": s.get("version"), "port": s.get("server_port"),
                 "process_id": s.get("process_id"),
                 "selected": s.get("server_port") == _state["port"]} for s in servers]
    raise RevitError("No Revit with pyRevit Routes answered on this PC.")


@mcp.tool(annotations=READ_ONLY)
def select_revit(port: int) -> dict:
    """Send the following tool calls to the Revit on this port (see list_revits)."""
    _state["port"] = int(port)
    return revit_status()


@mcp.tool(annotations=READ_ONLY)
def revit_status() -> dict:
    """Revit version and build, .NET runtime, pyRevit version, open documents,
    active document and active view."""
    return call("revit_status")


@mcp.tool(annotations=READ_ONLY)
def model_info() -> dict:
    """Project information, file size, worksharing, and counts of sheets, views,
    Revit links and warnings for the active model."""
    return call("model_info")


@mcp.tool(annotations=READ_ONLY)
def list_sheets(search: str | None = None, sheet_set: str | None = None,
                limit: int = 300) -> dict:
    """Sheets with number, name, current revision, paper size and number of views.
    search matches number, name or revision; sheet_set limits to a saved print set."""
    return call("list_sheets", search=search, sheet_set=sheet_set, limit=limit)


@mcp.tool(annotations=READ_ONLY)
def list_views(view_type: str | None = None, on_sheet: bool | None = None,
               search: str | None = None, limit: int = 300) -> dict:
    """Views (not sheets or templates) with type, scale, template and whether they are
    placed on a sheet. view_type is a Revit ViewType such as FloorPlan, CeilingPlan,
    Elevation, Section, ThreeD, DraftingView, Legend or Schedule."""
    return call("list_views", view_type=view_type, on_sheet=on_sheet, search=search, limit=limit)


@mcp.tool(annotations=READ_ONLY)
def list_sheet_sets() -> dict:
    """Saved View/Sheet Sets (print sets) and how many items each holds."""
    return call("list_sheet_sets")


@mcp.tool(annotations=READ_ONLY)
def get_selection(limit: int = 200) -> dict:
    """Elements the user has selected in Revit right now: id, name, category."""
    return call("get_selection", limit=limit)


@mcp.tool(annotations=READ_ONLY)
def get_parameters(element_ids: list[int], names: list[str] | None = None) -> dict:
    """Parameter values of up to 100 elements. names limits to those parameters;
    leave it out to get every parameter."""
    return call("get_parameters", element_ids=element_ids, names=names)


@mcp.tool(annotations=READ_ONLY)
def model_health_scan() -> dict:
    """PaariTools Model Health: a score and every check (warnings, links, CAD imports,
    unused views, purgeable elements and more) rated OK, Watch or Fix, with advice."""
    return call("model_health_scan")


@mcp.tool(annotations=READ_ONLY)
def slow_sheet_report(sheet_numbers: list[str], top_views: int = 5) -> dict:
    """For the given sheet numbers, the heaviest views on each sheet: element counts,
    visible links, CAD, filled regions, crop and detail level, with notes on why it is slow."""
    return call("slow_sheet_report", sheet_numbers=sheet_numbers, top_views=top_views)


@mcp.tool(annotations=READ_ONLY)
def list_warnings(limit: int = 50) -> dict:
    """Revit warnings grouped by text, biggest groups first, with example element ids."""
    return call("list_warnings", limit=limit)


@mcp.tool(annotations=READ_ONLY)
def list_links() -> dict:
    """Revit links in the model: name, number of instances, loaded or not."""
    return call("list_links")


if __name__ == "__main__":
    mcp.run()
