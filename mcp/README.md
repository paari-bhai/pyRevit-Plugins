# PaariTools MCP server

Connects Claude Desktop or Claude Code on this PC to the Revit model that is open, through
the PaariTools pyRevit extension.

```
Claude  --stdio-->  mcp/server.py  --HTTP localhost:48884 + token-->  Revit (pyRevit Routes)
```

Claude starts `server.py` itself whenever it needs it. You never run it by hand.

## Setup

The easiest way is **PaariTools → AI → Connect Claude** in Revit: it fills in every path
below for you and copies the Claude Desktop config to the clipboard.

1. **Routes on**: pyRevit tab → Settings → Routes → Routes Server, save, reload pyRevit.
2. **Install uv** (runs the server and installs its one dependency, the MCP SDK). In PowerShell:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

3. **Claude Desktop**: Settings → Developer → Edit Config, add the `revit` entry, save, then
   quit Claude Desktop from the system tray and reopen it. Replace the paths with yours:

   ```json
   {
     "mcpServers": {
       "revit": {
         "command": "C:\\Users\\YOU\\.local\\bin\\uv.exe",
         "args": ["--directory", "C:\\pyRevit-Plugins\\mcp", "run", "server.py"],
         "env": {
           "PAARITOOLS_TOKEN_FILE": "C:\\Users\\YOU\\AppData\\Roaming\\PaariTools\\mcp-token.txt",
           "PAARITOOLS_REVIT_PORT": "48884"
         }
       }
     }
   }
   ```

   **Claude Code**: run once in a terminal:

   ```
   claude mcp add --transport stdio --scope user --env PAARITOOLS_TOKEN_FILE="C:\Users\YOU\AppData\Roaming\PaariTools\mcp-token.txt" --env PAARITOOLS_REVIT_PORT="48884" revit -- "C:\Users\YOU\.local\bin\uv.exe" --directory "C:\pyRevit-Plugins\mcp" run server.py
   ```

4. Start a new chat and ask something like *"Use the revit tools: what's the model health
   score, and which sheets have the most views?"*

## Tools (all read-only)

| Tool | What it returns |
| --- | --- |
| `list_revits`, `select_revit` | Every Revit with Routes on and its port; switch between them |
| `revit_status` | Revit version/build, .NET, pyRevit, open documents, active view |
| `model_info` | Project info, file size, counts of sheets, views, links, warnings |
| `list_sheets` | Number, name, revision, paper size, views per sheet; search or print set |
| `list_views` | Views by type, scale, template, on a sheet or not |
| `list_sheet_sets` | Saved print sets |
| `get_selection` | What is selected in Revit now |
| `get_parameters` | Parameter values for element ids |
| `model_health_scan` | PaariTools Model Health score and findings |
| `slow_sheet_report` | Heaviest views on given sheets and why |
| `list_warnings` | Warnings grouped by text, biggest first |
| `list_links` | Revit links, instances, loaded or not |

## Troubleshooting

- **"Revit is not answering"**: Revit is closed, Routes Server is off, or PaariTools didn't
  load. Run PaariTools → AI → Routes Check.
- **"Not paired"**: the token file changed (Shift+click Connect Claude makes a new one).
  Restart Claude Desktop or start a new Claude Code session.
- **"Revit did not answer within 120 s"**: Revit is busy or a dialog is open. Close it and
  ask again. Revit handles one request at a time.
- **Two Revit versions open**: the second uses port 48885. Ask Claude to use `list_revits`
  and `select_revit`.
- **Claude Desktop doesn't show the tools**: check `%APPDATA%\Claude\logs\mcp-server-revit.log`.
- Every call is logged in `%APPDATA%\PaariTools\mcp-log.csv`.

## Check Routes without Claude

`python check_routes.py` (any Python 3.8+) prints one line per running Revit.
