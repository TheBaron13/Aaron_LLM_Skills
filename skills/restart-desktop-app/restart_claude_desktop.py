"""Restart the Claude Desktop app (Windows, Store/MSIX or classic install). Python 3, stdlib only.

Usage:
  python restart_claude_desktop.py [--delay 5] [--dry-run] [--wait-exit 20]

Why: Claude Desktop starts the MCP servers (ndbs-revit etc.) and the computer link; a restart reloads their code
and config (claude_desktop_config.json).

WARNING: this ends the running app. In-flight chats stop, and a Claude session that is driving this computer
through the app loses its link for a short while (it reconnects when the app is back). The caller is usually a
child of the app, so the work is handed to a detached worker created through WMI (outside the app's process tree);
this command returns immediately after spawning it. The worker: waits --delay, stops the whole Claude process tree,
confirms it is gone, then relaunches the app and logs to %TEMP%\\restart_claude_desktop.log.
Revit, other apps and files are not touched.
"""
import argparse, json, os, subprocess, sys, time

LOG = os.path.join(os.environ.get("TEMP", "."), "restart_claude_desktop.log")

def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("%s  %s\n" % (time.strftime("%H:%M:%S"), msg))

def ps(cmd):
    return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=60).stdout.strip()

def claude_procs():
    """[{pid, ppid, exe}] for claude.exe from the Claude app folder (not Claude Code CLI etc.)."""
    out = ps("ConvertTo-Json -Compress -InputObject @(Get-CimInstance Win32_Process -Filter \"Name='claude.exe'\" | "
             "Select-Object ProcessId,ParentProcessId,ExecutablePath)")
    rows = json.loads(out) if out else []
    rows = rows if isinstance(rows, list) else [rows]
    return [{"pid": r["ProcessId"], "ppid": r["ParentProcessId"], "exe": r["ExecutablePath"] or ""} for r in rows
            if "\\app\\claude.exe" in (r["ExecutablePath"] or "").lower().replace("/", "\\")]

def roots(procs):
    pids = {p["pid"] for p in procs}
    return [p for p in procs if p["ppid"] not in pids]

def launch_target(procs):
    """AUMID for a Store install, else the exe path."""
    exe = procs[0]["exe"] if procs else ""
    if "windowsapps" in exe.lower():
        aumid = ps("(Get-StartApps | Where-Object Name -eq 'Claude' | Select-Object -First 1).AppID")
        if aumid:
            return ("aumid", aumid)
    return ("exe", exe)

def worker(delay, wait_exit, kind, target):
    log("worker start: delay=%s kind=%s target=%s" % (delay, kind, target))
    time.sleep(delay)
    for r in roots(claude_procs()):
        subprocess.run(["taskkill", "/PID", str(r["pid"]), "/T", "/F"], capture_output=True)
        log("taskkill tree root %d" % r["pid"])
    end = time.time() + wait_exit
    while time.time() < end and claude_procs():
        time.sleep(1)
    left = claude_procs()
    if left:
        log("ABORT: still running: %s" % [p["pid"] for p in left]); return 1
    time.sleep(2)
    if kind == "aumid":
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + target])
    else:
        subprocess.Popen([target], creationflags=0x00000008 | 0x00000200, close_fds=True)
    log("relaunched via %s" % kind)
    for _ in range(30):
        time.sleep(1)
        if claude_procs():
            log("OK: Claude is running again (pids %s)" % [p["pid"] for p in claude_procs()]); return 0
    log("relaunch issued but no claude.exe seen after 30 s"); return 1

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--delay", type=float, default=5, help="seconds before the worker stops the app (default 5)")
    ap.add_argument("--wait-exit", type=float, default=20)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--worker", nargs=2, metavar=("KIND", "TARGET"), help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.worker:
        sys.exit(worker(a.delay, a.wait_exit, a.worker[0], a.worker[1]))

    procs = claude_procs()
    if not procs:
        print("Claude Desktop is not running (no claude.exe from an app folder). Nothing to restart.", file=sys.stderr); sys.exit(2)
    kind, target = launch_target(procs)
    if not target:
        print("Cannot work out how to relaunch Claude Desktop.", file=sys.stderr); sys.exit(2)
    print("running: %d processes, tree root(s) %s" % (len(procs), [r["pid"] for r in roots(procs)]))
    print("relaunch: %s %s" % (kind, target))
    if a.dry_run:
        print("dry run: would stop the tree in %gs and relaunch; log: %s" % (a.delay, LOG)); return
    cmd = '"%s" "%s" --worker %s "%s" --delay %g --wait-exit %g' % (sys.executable, os.path.abspath(__file__), kind, target, a.delay, a.wait_exit)
    # Win32_Process.Create starts the worker outside this process tree (and its job object).
    res = ps("(Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine='%s'}).ReturnValue" % cmd.replace("'", "''"))
    log("spawned worker, Create returned %s" % res)
    print("worker spawned (Create=%s). Claude Desktop will close in %g s and reopen. Log: %s" % (res, a.delay, LOG))
    sys.exit(0 if res == "0" else 1)

if __name__ == "__main__":
    main()
