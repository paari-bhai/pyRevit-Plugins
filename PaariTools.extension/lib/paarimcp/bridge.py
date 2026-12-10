# -*- coding: utf-8 -*-
"""Token check, audit log and tool dispatch for the PaariTools Routes API.

Every tool call is `POST /paaritools/tool/<name>` with a JSON body
`{"token": "...", "args": {...}}`. The token travels in the body because
pyRevit 5.x does not hand HTTP headers or query strings to route handlers.

The token lives in %APPDATA%\\PaariTools\\mcp-token.txt, readable only by the
Windows user who runs Revit. The MCP server on the same PC reads the same file.
"""
import binascii
import io
import os
import time

from paarimcp import info, readers

APP_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "PaariTools")
TOKEN_FILE = os.path.join(APP_DIR, "mcp-token.txt")
LOG_FILE = os.path.join(APP_DIR, "mcp-log.csv")


def _ensure_dir():
    if not os.path.isdir(APP_DIR):
        os.makedirs(APP_DIR)


def read_token():
    try:
        with io.open(TOKEN_FILE, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except Exception:
        return ""


def ensure_token():
    """Return the pairing token, creating one on first use."""
    tok = read_token()
    if tok:
        return tok
    _ensure_dir()
    tok = binascii.hexlify(os.urandom(24)).decode("ascii")
    with io.open(TOKEN_FILE, "w", encoding="utf-8") as fh:
        fh.write(tok)
    return tok


def new_token():
    """Replace the token, so any MCP server holding the old one is cut off."""
    try:
        os.remove(TOKEN_FILE)
    except Exception:
        pass
    return ensure_token()


def _csv(value):
    v = u"{0}".format(value).replace(u"\r", u" ").replace(u"\n", u" ")
    return u'"' + v.replace(u'"', u'""') + u'"'


def audit(tool, args, outcome, seconds):
    try:
        _ensure_dir()
        new = not os.path.exists(LOG_FILE)
        with io.open(LOG_FILE, "a", encoding="utf-8-sig" if new else "utf-8") as fh:
            if new:
                fh.write(u"time,tool,arguments,outcome,seconds\r\n")
            fh.write(u",".join([
                _csv(time.strftime("%Y-%m-%d %H:%M:%S")), _csv(tool),
                _csv(args), _csv(outcome), _csv("{0:.2f}".format(seconds)),
            ]) + u"\r\n")
    except Exception:
        pass


# name -> (function(uiapp, args) -> dict, needs an open model)
def _doc(uiapp):
    uidoc = uiapp.ActiveUIDocument
    return uidoc.Document if uidoc else None


TOOLS = {
    "revit_status": (lambda ui, a: info.status(ui), False),
    "model_info": (lambda ui, a: readers.model_info(_doc(ui)), True),
    "list_sheets": (lambda ui, a: readers.list_sheets(
        _doc(ui), a.get("search"), a.get("sheet_set"), a.get("limit")), True),
    "list_views": (lambda ui, a: readers.list_views(
        _doc(ui), a.get("view_type"), a.get("on_sheet"), a.get("search"), a.get("limit")), True),
    "list_sheet_sets": (lambda ui, a: readers.list_sheet_sets(_doc(ui)), True),
    "get_selection": (lambda ui, a: readers.get_selection(
        ui.ActiveUIDocument, a.get("limit")), True),
    "get_parameters": (lambda ui, a: readers.get_parameters(
        _doc(ui), a.get("element_ids"), a.get("names"), a.get("limit")), True),
    "model_health_scan": (lambda ui, a: readers.health_scan(
        _doc(ui), ui.ActiveUIDocument), True),
    "slow_sheet_report": (lambda ui, a: readers.slow_sheet_report(
        _doc(ui), a.get("sheet_numbers"), a.get("top_views", 5)), True),
    "list_warnings": (lambda ui, a: readers.list_warnings(_doc(ui), a.get("limit")), True),
    "list_links": (lambda ui, a: readers.list_links(_doc(ui)), True),
}


def handle(request, uiapp, tool):
    """Run one tool. Returns (status_code, payload dict)."""
    t0 = time.time()
    body = request.data if isinstance(getattr(request, "data", None), dict) else {}
    args = body.get("args") or {}
    expected = read_token()
    if not expected or body.get("token") != expected:
        audit(tool, "", "refused: bad or missing token", time.time() - t0)
        return 401, {"ok": False, "error": "Not paired. The MCP server must send the token "
                                          "from %APPDATA%\\PaariTools\\mcp-token.txt."}
    entry = TOOLS.get(tool)
    if entry is None:
        return 404, {"ok": False, "error": u"Unknown tool '{0}'".format(tool),
                     "tools": sorted(TOOLS.keys())}
    fn, needs_doc = entry
    if needs_doc and _doc(uiapp) is None:
        audit(tool, args, "no open model", time.time() - t0)
        return 409, {"ok": False, "error": "No model is open and active in Revit."}
    try:
        result = fn(uiapp, args)
    except Exception as ex:
        audit(tool, args, u"error: {0}".format(ex), time.time() - t0)
        return 500, {"ok": False, "error": u"{0}: {1}".format(type(ex).__name__, ex)}
    audit(tool, args, "ok", time.time() - t0)
    return 200, {"ok": True, "result": result}
