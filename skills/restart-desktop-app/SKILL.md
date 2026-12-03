---
name: restart-desktop-app
description: Restart the Claude desktop app on a Windows PC to reload MCP servers or its config JSON, or stop and relaunch any other process. Use after changing MCP server code or claude_desktop_config.json.
---

# Restart the desktop app

The desktop app starts the MCP servers and the link between a cloud session and the computer. A restart is the
only way to load changed MCP code or config. Two stdlib-only Python 3 scripts live next to this file:

- `restart_claude_desktop.py` restarts the Claude desktop app (Store/MSIX or classic install).
- `restart_process.py` stops any Windows process, waits, and relaunches it with its original command line.

Run the scripts from this skill's directory (or give their full path). They have no machine-specific paths.

## Before running
1. Confirm the restart is needed: MCP server code or `%APPDATA%\Claude\claude_desktop_config.json` changed.
   Check WHICH file the server runs from, since the config can point at a git worktree rather than the main repo:
   `Get-CimInstance Win32_Process | ? CommandLine -like '*<server name>*'` shows the path and start time.
   A process that started before the edit is still running old code.
2. Tell the user what will happen and get their go-ahead in this conversation unless they already said to run it:
   the app closes, any chat mid-reply is cut off, and a session driving the computer through the app loses its
   link for a short time and reconnects by itself.
3. Do not run it while a long task that depends on the app is in flight (a local-agent turn, an overnight test run
   started from the app).

## Restart the desktop app
```
python restart_claude_desktop.py --dry-run     # shows process count, tree root, launch target; changes nothing
python restart_claude_desktop.py               # real run; returns at once, app closes after --delay (default 5 s)
```
Options: `--delay SECONDS` (default 5), `--wait-exit SECONDS` (default 20).

The script hands the work to a detached worker created through WMI (outside the app's process tree), so it
survives the app closing. The worker stops the whole process tree, confirms it is gone, then relaunches through
the Store app id (or the exe path for a classic install). It does not touch Revit, files or other apps.

Exit codes: 0 worker spawned, 1 worker spawn failed, 2 the app is not running or the launch target could not
be found.

## After running
The computer link is down for a short time; failed tool calls in that window are not a real error. Wait about
30-60 s, then:
1. Read `%TEMP%\restart_claude_desktop.log`. Success ends with `OK: Claude is running again`.
   `ABORT: still running` means the app did not exit; report it and do not retry blindly.
2. For an MCP change, verify the new process: its start time is after the restart and its command line is the
   expected path (see step 1 above).
3. Run a cheap call on the server (for example a status tool) to prove it answers.
4. If the tools do not come back, tell the user plainly; do not tell them to open the app, it relaunches itself.

## Restart any other process
```
python restart_process.py NAME_OR_PID --dry-run
python restart_process.py notepad.exe --wait 60
python restart_process.py 12345 --force
```
Options: `--wait SECONDS` between stop and relaunch (default 90), `--grace SECONDS` for a polite close before
force-kill (default 10), `--force`, `--all` (several matching processes), `--dry-run`.

The exe path and command line are captured before stopping and reused to relaunch. If several processes match a
name it refuses unless `--all` is given. A force kill loses unsaved work: do not point this at Revit with open
models unless that is the intent.

## Notes
- `restart_claude_desktop.py` only matches `claude.exe` inside an `\app\` folder, so it does not hit the Claude
  Code CLI.
- Both scripts are Windows-only (PowerShell/CIM, `taskkill`).
