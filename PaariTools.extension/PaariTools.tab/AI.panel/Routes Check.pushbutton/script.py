# -*- coding: utf-8 -*-
"""Check that pyRevit Routes works in this Revit, for the PaariTools AI bridge."""
__title__ = "Routes\nCheck"
__author__ = "paari-bhai"

import os

from pyrevit import HOST_APP, script

from paarimcp import info

output = script.get_output()


def row(label, value, good=None):
    mark = "" if good is None else (":white_heavy_check_mark: " if good else ":cross_mark: ")
    output.print_md(u"- {0}**{1}:** {2}".format(mark, label, value))


def main():
    ping = info.ping()
    facts = info.revit_facts(HOST_APP.uiapp)
    dotnet = info._safe(info._dotnet, {}) or {}
    routes = info.routes_settings()
    engine = ping["engine"]

    output.print_md("# PaariTools Routes Check")
    output.print_md("## This Revit")
    row("Revit", u"{0} (build {1})".format(facts.get("sub_version") or facts["version"],
                                          facts["build"]))
    row(".NET", u"{0} (CLR {1})".format(dotnet.get("description", "unknown"),
                                       dotnet.get("clr_version", "?")))
    row("pyRevit", ping["pyrevit"])
    row("Python engine", engine["python"], engine["is_ironpython2"])
    if not engine["is_ironpython2"]:
        output.print_md("  Routes is known to fail under IronPython 3. In pyRevit Settings, "
                        "set the engine back to IronPython 2.7 and reload.")
    row("ElementId.Value available", "yes" if facts["element_id_has_value"] else
        "no (2023 and older use IntegerValue)")

    output.print_md("## Routes server")
    row("Routes server switched on", "yes" if routes["enabled"] else "no", routes["enabled"])
    if not routes["enabled"]:
        output.print_md(
            "  Turn it on: **pyRevit tab > Settings > Routes > Routes Server**, "
            "save, then reload pyRevit (or restart Revit) and run this check again.")
        return

    port = routes["port"]
    base = "http://localhost:{0}".format(port)
    row("Port for this Revit", port)
    if port != routes["configured_port"]:
        output.print_md("  Another Revit already uses port {0}, so this one moved up. "
                        "That is expected with two Revit windows open.".format(
                            routes["configured_port"]))

    output.print_md("## Test it")
    output.print_md(
        "Opening the status page in your browser now. A page of JSON with "
        "`\"ok\": true` and this Revit's version means Routes works.")
    output.print_md(u"- [{0}/paaritools/status]({0}/paaritools/status) "
                    u"(runs inside Revit)".format(base))
    output.print_md(u"- [{0}/paaritools/ping]({0}/paaritools/ping) "
                    u"(answers without Revit)".format(base))
    output.print_md(u"- [{0}/routes/sisters]({0}/routes/sisters) "
                    u"(every Revit running on this PC and its port)".format(base))
    output.print_md(
        "If the page does not load, check that Windows Firewall or antivirus is not "
        "blocking Revit on localhost, then reload pyRevit.")
    # The browser request is served once this script ends and Revit is idle.
    os.startfile(base + "/paaritools/status")


main()
