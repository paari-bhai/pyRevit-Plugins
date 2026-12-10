# -*- coding: utf-8 -*-
"""Read-only lookups behind the MCP tools. Each returns plain dicts and lists.

Nothing here opens a transaction. Results are capped so one answer stays small
enough for the AI and well inside pyRevit's 30 second limit per request.
"""
import os

from Autodesk.Revit import DB

from sheetflow import collect
from modelhealth import core as health
from modelhealth import sheetprofile

eid_int = collect.eid_int
DEFAULT_LIMIT = 300
MAX_LIMIT = 2000


def _limit(value, default=DEFAULT_LIMIT):
    try:
        n = int(value)
    except Exception:
        n = default
    return max(1, min(n, MAX_LIMIT))


def _text(value):
    return (value or u"").strip().lower()


def _matches(search, *fields):
    if not search:
        return True
    s = _text(search)
    return any(s in _text(f) for f in fields)


def _capped(rows, limit, key="items"):
    return {key: rows[:limit], "total": len(rows), "truncated": len(rows) > limit}


def _param_display(p):
    try:
        if not p.HasValue:
            return None
        st = p.StorageType
        if st == DB.StorageType.String:
            return p.AsString()
        if st == DB.StorageType.ElementId:
            return p.AsValueString() or str(eid_int(p.AsElementId()))
        return p.AsValueString() if p.AsValueString() is not None else (
            p.AsInteger() if st == DB.StorageType.Integer else p.AsDouble())
    except Exception:
        return None


def _scale(view):
    try:
        return view.Scale
    except Exception:
        return None


def _element_ref(el):
    cat = el.Category
    return {
        "id": eid_int(el.Id),
        "name": getattr(el, "Name", None),
        "category": cat.Name if cat else None,
    }


# --------------------------------------------------------------------------- model
def model_info(doc):
    pi = doc.ProjectInformation
    path = doc.PathName
    size_mb = None
    if path and os.path.exists(path):
        size_mb = round(os.path.getsize(path) / (1024.0 * 1024.0), 1)
    sheets = DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet).GetElementCount()
    views = len([v for v in DB.FilteredElementCollector(doc).OfClass(DB.View)
                 if not v.IsTemplate])
    links = health.link_info(doc)
    return {
        "title": doc.Title,
        "path": path,
        "size_mb": size_mb,
        "is_workshared": doc.IsWorkshared,
        "project_name": pi.Name if pi else None,
        "project_number": pi.Number if pi else None,
        "client": pi.ClientName if pi else None,
        "sheets": sheets,
        "views": views,
        "revit_links": len(links),
        "revit_links_loaded": len([l for l in links if l[2]]),
        "warnings": doc.GetWarnings().Count,
    }


def list_sheets(doc, search=None, sheet_set=None, limit=None):
    items = collect.collect_sheets(doc)
    members = None
    if sheet_set:
        sets = collect.collect_view_sheet_sets(doc)
        if sheet_set not in sets:
            return {"error": u"No sheet set named '{0}'".format(sheet_set),
                    "sheet_sets": sorted(sets.keys())}
        members = sets[sheet_set]
    rows = []
    for it in items:
        if members is not None and eid_int(it.id) not in members:
            continue
        if not _matches(search, it.number, it.name, it.revision):
            continue
        rows.append({
            "id": eid_int(it.id), "number": it.number, "name": it.name,
            "revision": it.revision, "revision_date": it.rev_date,
            "paper_size": it.size, "orientation": it.orientation,
            "views_placed": len(list(it.element.GetAllPlacedViews())),
        })
    return _capped(rows, _limit(limit), "sheets")


def list_views(doc, view_type=None, placed=None, search=None, limit=None):
    on_sheets = health.placed_view_ids(doc)
    rows = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.IsTemplate or isinstance(v, DB.ViewSheet):
            continue
        vt = str(v.ViewType)
        if view_type and _text(view_type) != _text(vt):
            continue
        is_placed = eid_int(v.Id) in on_sheets
        if placed is not None and bool(placed) != is_placed:
            continue
        if not _matches(search, v.Name):
            continue
        tpl = None
        try:
            if v.ViewTemplateId and eid_int(v.ViewTemplateId) > 0:
                tpl = doc.GetElement(v.ViewTemplateId).Name
        except Exception:
            pass
        rows.append({
            "id": eid_int(v.Id), "name": v.Name, "type": vt,
            "scale": _scale(v), "on_sheet": is_placed, "template": tpl,
        })
    rows.sort(key=lambda r: (r["type"], r["name"]))
    return _capped(rows, _limit(limit), "views")


def list_sheet_sets(doc):
    out = []
    for name, ids in sorted(collect.collect_view_sheet_sets(doc).items()):
        out.append({"name": name, "count": len(ids)})
    return {"sheet_sets": out}


def get_selection(uidoc, limit=None):
    doc = uidoc.Document
    rows = []
    for eid in uidoc.Selection.GetElementIds():
        el = doc.GetElement(eid)
        if el is not None:
            rows.append(_element_ref(el))
    return _capped(rows, _limit(limit), "elements")


def get_parameters(doc, element_ids=None, names=None, limit=None):
    """Parameter values for the given element ids (all parameters, or only `names`)."""
    wanted = set(names or [])
    rows = []
    for raw in (element_ids or [])[:_limit(limit, 100)]:
        try:
            el = doc.GetElement(DB.ElementId(int(raw)))
        except Exception:
            el = None
        if el is None:
            rows.append({"id": raw, "error": "not found"})
            continue
        params = {}
        for p in el.Parameters:
            n = p.Definition.Name
            if wanted and n not in wanted:
                continue
            params[n] = _param_display(p)
        row = _element_ref(el)
        row["parameters"] = params
        rows.append(row)
    return {"elements": rows}


# --------------------------------------------------------------------------- health
def health_scan(doc, uidoc):
    findings = health.scan(doc, uidoc)
    rank = {"Fix": 0, "Watch": 1, "OK": 2, "Info": 3}
    rows = [{
        "check": f.check, "value": f.value, "level": f.level, "advice": f.advice,
        "fix_available": f.fix_label if f.fix else None,
    } for f in findings]
    rows.sort(key=lambda r: rank.get(r["level"], 9))
    score = 100
    for r in rows:
        score -= 12 if r["level"] == "Fix" else (4 if r["level"] == "Watch" else 0)
    return {"score": max(score, 0), "findings": rows,
            "note": "Fixes are not available through the AI yet; use PaariTools > Model Health."}


def slow_sheet_report(doc, sheet_numbers=None, top_views=5):
    numbers = set(sheet_numbers or [])
    if not numbers:
        return {"error": "Give one or more sheet numbers."}
    out = []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        if s.SheetNumber not in numbers:
            continue
        views = []
        for p in sheetprofile.profile_sheet(doc, s)[:int(top_views or 5)]:
            views.append({
                "view": p.name, "type": p.vtype, "scale": p.scale,
                "elements": p.elements, "linked_elements": p.linked_elements,
                "visible_links": len(p.links), "cad": p.cad,
                "filled_regions": p.filled_regions, "crop_off": p.crop_off,
                "detail_level": p.detail, "heaviest_categories": p.by_cat,
                "score": round(p.score, 1), "notes": p.notes,
            })
        out.append({"sheet": s.SheetNumber, "name": s.Name, "views": views})
        numbers.discard(s.SheetNumber)
    return {"sheets": out, "not_found": sorted(numbers)}


def list_warnings(doc, limit=None):
    groups = {}
    for w in doc.GetWarnings():
        d = w.GetDescriptionText()
        g = groups.setdefault(d, {"warning": d, "count": 0, "example_ids": []})
        g["count"] += 1
        if len(g["example_ids"]) < 10:
            g["example_ids"].extend(eid_int(i) for i in list(w.GetFailingElements())[:2])
    rows = sorted(groups.values(), key=lambda g: -g["count"])
    out = _capped(rows, _limit(limit, 50), "groups")
    out["warnings_total"] = sum(g["count"] for g in rows)
    return out


def list_links(doc):
    rows = []
    for lt, instances, loaded in health.link_info(doc):
        rows.append({"name": health._safe_name(lt), "instances": instances, "loaded": loaded})
    return {"links": rows}
