"""Stop a Windows process, wait, then start it again. Python 3, stdlib only.

Usage:
  python restart_process.py NAME_OR_PID [--wait 90] [--force] [--all] [--dry-run]
  e.g. python restart_process.py notepad.exe --wait 60
       python restart_process.py 12345 --force

The exe path and command line are captured BEFORE stopping, then used to relaunch.
Without --force it asks the process to close (taskkill) and only force-kills after --grace seconds.
If several processes match NAME, it refuses unless --all is given (relaunches one per original command line).
Unsaved work in the target is lost on a force kill: do not point this at Revit with open models unless you mean it.
"""
import argparse, json, os, subprocess, sys, time

def query(target):
    """-> list of {'pid','name','exe','cmd'} for a PID or an image name."""
    if str(target).isdigit():
        flt = "ProcessId=%s" % target
    else:
        name = target if target.lower().endswith(".exe") else target + ".exe"
        flt = "Name='%s'" % name.replace("'", "''")
    ps = ("$r=@(Get-CimInstance Win32_Process -Filter \"%s\" | Select-Object ProcessId,Name,ExecutablePath,CommandLine);"
          "ConvertTo-Json -InputObject $r -Compress") % flt
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60).stdout.strip()
    rows = json.loads(out) if out else []
    if isinstance(rows, dict):
        rows = [rows]
    return [{"pid": r["ProcessId"], "name": r["Name"], "exe": r.get("ExecutablePath"), "cmd": r.get("CommandLine")} for r in rows]

def alive(pid):
    out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True).stdout
    return str(pid) in out

def stop(pid, force, grace):
    if not force:
        subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True)   # polite close request
        end = time.time() + grace
        while time.time() < end and alive(pid):
            time.sleep(0.5)
    if alive(pid):
        subprocess.run(["taskkill", "/PID", str(pid), "/F", "/T"], capture_output=True)
        time.sleep(1)
    return not alive(pid)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="process name (notepad / notepad.exe) or PID")
    ap.add_argument("--wait", type=float, default=90, help="seconds between stop and restart (default 90)")
    ap.add_argument("--grace", type=float, default=10, help="seconds to wait for a polite close before force-kill")
    ap.add_argument("--force", action="store_true", help="force-kill immediately")
    ap.add_argument("--all", action="store_true", help="allow several matching processes")
    ap.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    a = ap.parse_args()

    procs = query(a.target)
    if not procs:
        sys.exit("No running process matches %r." % a.target)
    if len(procs) > 1 and not a.all:
        sys.exit("%d processes match; pass --all or use a PID:\n%s" % (len(procs), "\n".join(
            "  %d  %s" % (p["pid"], p["cmd"]) for p in procs)))
    for p in procs:
        if not p["exe"]:
            sys.exit("Cannot read the executable path for PID %d (protected process or needs admin); cannot restart it." % p["pid"])
    for p in procs:
        print("target: PID %d  %s\n  cmd: %s" % (p["pid"], p["exe"], p["cmd"]))
    if a.dry_run:
        print("dry run: would stop, wait %gs, relaunch." % a.wait); return

    for p in procs:
        ok = stop(p["pid"], a.force, a.grace)
        print("stopped PID %d: %s" % (p["pid"], "yes" if ok else "NO (still running; aborting)"))
        if not ok:
            sys.exit(1)
    print("waiting %g s ..." % a.wait)
    time.sleep(a.wait)
    for p in procs:
        # CommandLine begins with the quoted exe; relaunch it exactly as it was started, in its own folder.
        subprocess.Popen(p["cmd"] or '"%s"' % p["exe"], cwd=os.path.dirname(p["exe"]),
                         creationflags=0x00000008 | 0x00000200, close_fds=True)   # DETACHED_PROCESS | NEW_PROCESS_GROUP
        print("relaunched: %s" % p["exe"])
    time.sleep(3)
    now = query(procs[0]["name"])
    print("running now: %s" % [n["pid"] for n in now])
    sys.exit(0 if now else 1)

if __name__ == "__main__":
    main()
