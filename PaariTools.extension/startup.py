# -*- coding: utf-8 -*-
"""PaariTools startup: registers the read-only PaariTools Routes API.

Endpoints (when pyRevit Settings > Routes > Routes Server is on):
  GET  http://localhost:48884/paaritools/ping           answers from the server thread
  GET  http://localhost:48884/paaritools/status         answers from Revit's main thread
  POST http://localhost:48884/paaritools/tool/<name>    MCP tools, JSON body
       {"token": "<from %APPDATA%\\PaariTools\\mcp-token.txt>", "args": {...}}

Any failure here is logged and ignored so the ribbon tools always load.
"""
import os
import sys

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")
if os.path.isdir(_LIB) and _LIB not in sys.path:
    sys.path.append(_LIB)

try:
    from pyrevit import routes
    from paarimcp import info, bridge

    api = routes.API(info.API_NAME)
    bridge.ensure_token()

    # No uiapp/doc argument: pyRevit answers this without waiting for Revit.
    @api.route("/ping", methods=["GET"])
    @api.route("/ping/", methods=["GET"])
    def paaritools_ping():
        return info.ping()

    # Asking for uiapp makes pyRevit run this on Revit's main thread.
    @api.route("/status", methods=["GET"])
    @api.route("/status/", methods=["GET"])
    def paaritools_status(uiapp):
        return info.status(uiapp)

    # pyRevit reads the argument names, so they must stay exactly request, uiapp, tool.
    @api.route("/tool/<tool>", methods=["POST"])
    def paaritools_tool(request, uiapp, tool):
        status, payload = bridge.handle(request, uiapp, tool)
        return routes.make_response(data=payload, status=status)

except Exception as _ex:
    try:
        from pyrevit.coreutils.logger import get_logger
        get_logger("PaariTools.startup").warning(
            "PaariTools routes were not registered: %s", _ex)
    except Exception:
        pass
