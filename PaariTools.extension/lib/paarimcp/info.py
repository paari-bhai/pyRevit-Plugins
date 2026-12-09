# -*- coding: utf-8 -*-
"""Read-only facts about this Revit session, shared by the routes and the ribbon button.

Kept IronPython 2.7 compatible. Every lookup is wrapped so one missing API on
one Revit version can never break the whole answer.
"""
import sys

API_NAME = "paaritools"
API_VERSION = "0.1.0"
DEFAULT_PORT = 48884


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _pyrevit_version():
    from pyrevit.versionmgr import get_pyrevit_version
    return get_pyrevit_version().get_formatted()


def _dotnet():
    def framework_description():
        import clr
        _safe(lambda: clr.AddReference("System.Runtime.InteropServices.RuntimeInformation"))
        from System.Runtime.InteropServices import RuntimeInformation
        return RuntimeInformation.FrameworkDescription

    from System import Environment
    clr_version = str(Environment.Version)
    return {
        "description": _safe(framework_description, "unknown"),
        "clr_version": clr_version,
        # .NET 8 (Revit 2025) reports CLR 8.x; .NET Framework 4.8 reports 4.0.30319.x
        "is_net_core": clr_version.split(".")[0] not in ("2", "4"),
    }


def _engine():
    version = sys.version.split()[0]
    return {
        "python": version,
        "full": sys.version,
        # Routes is known to break under IronPython 3.4 (pyRevit issue #2156)
        "is_ironpython2": version.startswith("2."),
    }


def routes_settings():
    """Routes server switch and port from pyRevit settings, plus this session's port."""
    from pyrevit.userconfig import user_config
    out = {
        "enabled": _safe(lambda: bool(user_config.routes_server), False),
        "configured_port": _safe(lambda: int(user_config.routes_port), DEFAULT_PORT),
        "host": _safe(lambda: user_config.routes_host, None),
    }
    port = _safe(_session_port, None) if out["enabled"] else None
    out["port"] = port or out["configured_port"]
    return out


def _session_port():
    # Each running Revit takes the next free port from the configured one up.
    from pyrevit.routes.server import serverinfo
    return int(serverinfo.register().server_port)


def ping():
    """Answer without touching the Revit API (runs on the server thread)."""
    return {
        "api": API_NAME,
        "api_version": API_VERSION,
        "ok": True,
        "pyrevit": _safe(_pyrevit_version, "unknown"),
        "engine": _engine(),
    }


def revit_facts(uiapp):
    """Facts that need the Revit API context (runs on Revit's main thread)."""
    from Autodesk.Revit.DB import ElementId

    app = uiapp.Application
    uidoc = uiapp.ActiveUIDocument
    doc = uidoc.Document if uidoc else None
    open_docs = []
    for d in app.Documents:
        if _safe(lambda: d.IsLinked, False):
            continue
        open_docs.append({
            "title": d.Title,
            "path": _safe(lambda: d.PathName, ""),
            "is_family": _safe(lambda: d.IsFamilyDocument, False),
            "is_workshared": _safe(lambda: d.IsWorkshared, False),
        })
    active_view = _safe(lambda: uidoc.ActiveView, None) if uidoc else None
    return {
        "version": app.VersionNumber,
        "sub_version": _safe(lambda: app.SubVersionNumber, None),
        "build": app.VersionBuild,
        "language": _safe(lambda: str(app.Language), None),
        "active_document": doc.Title if doc else None,
        "active_view": active_view.Name if active_view else None,
        "open_documents": open_docs,
        # 2024+ has ElementId.Value (Int64); 2023 only has IntegerValue
        "element_id_has_value": hasattr(ElementId, "Value"),
    }


def status(uiapp):
    """Full status: ping facts plus Revit facts. Read-only."""
    out = ping()
    out["dotnet"] = _safe(_dotnet, {})
    out["routes"] = _safe(routes_settings, {})
    try:
        out["revit"] = revit_facts(uiapp)
    except Exception as ex:
        out["revit"] = {"error": str(ex)}
        out["ok"] = False
    return out
