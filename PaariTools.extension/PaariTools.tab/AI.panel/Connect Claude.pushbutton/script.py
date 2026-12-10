# -*- coding: utf-8 -*-
"""Show how to connect Claude Desktop or Claude Code to this Revit, with real paths."""
__title__ = "Connect\nClaude"
__author__ = "paari-bhai"

import json
import os

from pyrevit import EXEC_PARAMS, forms, script

from paarimcp import bridge, info

output = script.get_output()

# <repo>/PaariTools.extension/PaariTools.tab/AI.panel/Connect Claude.pushbutton/script.py
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
MCP_DIR = os.path.join(REPO, "mcp")


def find_uv():
    for path in [os.path.expandvars(r"%USERPROFILE%\.local\bin\uv.exe"),
                 os.path.expandvars(r"%LOCALAPPDATA%\Programs\uv\uv.exe")]:
        if os.path.exists(path):
            return path
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        path = os.path.join(folder, "uv.exe")
        if os.path.exists(path):
            return path
    return None


def copy_to_clipboard(text):
    try:
        import clr
        clr.AddReference("System.Windows.Forms")
        from System.Windows.Forms import Clipboard
        Clipboard.SetText(text)
        return True
    except Exception:
        return False


def main():
    if EXEC_PARAMS.config_mode:  # Shift+click
        if forms.alert("Make a new pairing token? Any Claude already connected loses access "
                       "until it restarts.", yes=True, no=True):
            bridge.new_token()
            forms.alert("New token made. Restart Claude Desktop, or start a new Claude Code "
                        "session, to reconnect.")
        return

    bridge.ensure_token()
    uv = find_uv()
    routes = info.routes_settings()
    server = {
        "command": uv or "uv",
        "args": ["--directory", MCP_DIR, "run", "server.py"],
        "env": {"PAARITOOLS_TOKEN_FILE": bridge.TOKEN_FILE,
                "PAARITOOLS_REVIT_PORT": str(routes.get("configured_port") or 48884)},
    }
    desktop_cfg = json.dumps({"mcpServers": {"revit": server}}, indent=2)

    output.print_md("# Connect Claude to Revit")
    if not routes.get("enabled"):
        output.print_md(":cross_mark: **Routes Server is off.** Turn it on first: pyRevit tab > "
                        "Settings > Routes > Routes Server, save, reload pyRevit.")
    host = (routes.get("host") or "").strip().lower()
    if host not in ("localhost", "127.0.0.1", "::1"):
        output.print_md(
            u":warning: Routes listens on host `{0}`, which may let other PCs on your network "
            u"reach it. Every PaariTools call still needs your token, but for safety set the "
            u"Routes host to `127.0.0.1` in pyRevit Settings > Routes if it offers that.".format(
                host or "all addresses"))
    if not os.path.isdir(MCP_DIR):
        output.print_md(u":cross_mark: No `mcp` folder at `{0}`. Run `git pull` in the repo "
                        u"folder first.".format(MCP_DIR))

    output.print_md("## 1. Install uv (once)")
    if uv:
        output.print_md(u":white_heavy_check_mark: uv found at `{0}`.".format(uv))
    else:
        output.print_md("uv runs the MCP server and installs what it needs. In PowerShell run:")
        output.print_code('powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"')
        output.print_md("Then click **Connect Claude** again so the full uv path is filled in below.")

    output.print_md("## 2a. Claude Desktop")
    output.print_md(
        "Claude Desktop > **Settings > Developer > Edit Config**. That opens "
        "`claude_desktop_config.json`. Paste the block below (it is already on your "
        "clipboard). If the file already has `mcpServers`, add only the `\"revit\"` entry "
        "inside it. Save, then quit Claude Desktop fully from the system tray and reopen it.")
    output.print_code(desktop_cfg)
    if copy_to_clipboard(desktop_cfg):
        output.print_md("*Copied to the clipboard.*")

    output.print_md("## 2b. Claude Code")
    output.print_md("In a terminal, run this once (user scope works in every folder):")
    env_args = u" ".join(u'--env {0}="{1}"'.format(k, v) for k, v in sorted(server["env"].items()))
    output.print_code(u'claude mcp add --transport stdio --scope user {0} revit -- "{1}" --directory "{2}" run server.py'
                      .format(env_args, server["command"], MCP_DIR))

    output.print_md("## 3. Try it")
    output.print_md(
        "Keep this model open, start a new chat and ask: *\"Use the revit tools: what is "
        "the model health score, and which sheets have the most views?\"* Claude asks "
        "before using a tool the first time. Every call is logged to `{0}`.".format(
            bridge.LOG_FILE))
    output.print_md("All tools are read-only for now. Nothing in the model can change.")


main()
