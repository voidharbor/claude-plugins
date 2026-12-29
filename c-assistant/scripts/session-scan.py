#!/usr/bin/env python3
"""Scan Claude Code session transcripts and report which ones are waiting on the user.

Usage:
  python3 "<plugin>/scripts/session-scan.py" [--self <session-id>]               # open windows only
  python3 "<plugin>/scripts/session-scan.py" --hours 12 [--self <session-id>]    # closed ones too
  python3 "<plugin>/scripts/session-scan.py" --full <session-id>                 # one session, deeper
  (installed under ~/.claude/plugins/; the /c-assistant command locates it for you)

By default only sessions whose claude process is running in a terminal right now are
reported. They are known from ~/.claude/session-registry/, which this plugin's
SessionStart hook writes. A window that was open before the plugin was installed is
missing there until it restarts, resumes, compacts or runs /clear, so those are listed
by pid instead. --hours reads every transcript touched in that window, open or closed.

Reads only the tail of each .jsonl transcript, so it is cheap even on the 70MB ones.
Prints one block per session: topic, state, the user's last message, the session's
last reply. The reading and judging is yours. This just gets the text in front
of you without loading gigabytes into context. Nothing is written or deleted.
"""
import json, os, re, subprocess, sys, time, glob

PROJ = os.path.expanduser("~/.claude/projects")
REG = os.path.expanduser("~/.claude/session-registry")
TAIL_BYTES = 900_000
FULL_TAIL_BYTES = 4_000_000
NO_TTY = ("?", "??", "-")  # how ps prints "no terminal" on Linux, macOS and BSD

ASK_PAT = re.compile(
    r"\?|(\bwant me to\b)|(\bshould i\b)|(\bwhich\b)|(\blet me know\b)|(\bsay the word\b)"
    r"|(\bwaiting on you\b)|(\byour call\b)|(\bconfirm\b)|(\btell me\b)|(\bsay \*\*)|(\bpick\b)"
    r"|(\byes or no\b)|(\bapprove\b)|(\bneeds? you\b)|(\bup to you\b)|(\bdo you want\b)",
    re.I | re.M,
)


def processes():
    """pid -> (ppid, tty, uptime, command) for everything running. Empty if ps cannot run."""
    try:
        out = subprocess.run(
            ["ps", "-axww", "-o", "pid=,ppid=,tty=,etime=,command="],  # ww: macOS cuts long lines
            capture_output=True,
            text=True,
            errors="replace",
            timeout=10,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    procs = {}
    for ln in out.splitlines():
        parts = ln.split(None, 4)
        if len(parts) == 5 and parts[0].isdigit() and parts[1].isdigit():
            procs[int(parts[0])] = (int(parts[1]), parts[2], parts[3], parts[4])
    return procs


def is_claude(cmd):
    """True for a claude session, False for a helper that only has .claude in its path."""
    words = cmd.split()
    if words and os.path.basename(words[0]) in ("node", "bun"):
        words = [w for w in words[1:] if not w.startswith("-")]
    if not words:
        return False
    # Only the first arguments: a prompt on the command line can hold any words.
    if any(x in " ".join(words[1:3]) for x in ("bg-pty-host", "bg-spare", "daemon run")):
        return False
    return (
        os.path.basename(words[0]) == "claude"
        or "/claude/versions/" in words[0]
        or "/claude-code/" in words[0]
    )


def own_pid(procs):
    """The claude process this scan runs inside, so it never reports its own window."""
    pid = os.getppid()
    while pid > 1 and pid in procs:
        if is_claude(procs[pid][3]):
            return pid
        pid = procs[pid][0]
    return None


def running_sessions(procs):
    """session id -> registry record, for registered sessions whose process still runs.

    /clear gives a window a new session id under the same pid, so only the newest
    record of a pid is that window's current session."""
    newest = {}
    for path in glob.glob(os.path.join(REG, "*.json")):
        try:
            with open(path) as f:
                rec = json.load(f)
            pid, sid, at = int(rec["pid"]), rec["session_id"], float(rec["registered_at"])
        except (OSError, ValueError, KeyError, TypeError):
            continue  # torn or foreign file, its window is named in the WARNING
        if not isinstance(sid, str) or pid not in procs or "claude" not in procs[pid][3]:
            continue
        if pid not in newest or at > newest[pid][0]:
            newest[pid] = (at, {**rec, "pid": pid})
    return {rec["session_id"]: rec for _, rec in newest.values()}


def where_running(rec, procs):
    """'OPEN in SeaShell (pts/4, pid 2546)' for a running session, '' for any other."""
    if not rec:
        return ""
    pid, app = rec["pid"], rec.get("app")
    tty = procs[pid][1]
    if tty in NO_TTY:
        return f"RUNNING without a terminal (pid {pid})"
    return f"OPEN in {'a terminal' if app in (None, 'unknown') else app} ({tty}, pid {pid})"


def parse_tail(path, nbytes):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if size > nbytes:
            f.seek(size - nbytes)
            f.readline()
        data = f.read()
    recs = []
    for ln in data.split(b"\n"):
        ln = ln.strip()
        if not ln:
            continue
        try:
            recs.append(json.loads(ln))
        except Exception:
            pass
    return recs


def text_of(o):
    m = o.get("message") or {}
    c = m.get("content")
    if isinstance(c, str):
        return c
    parts = []
    if isinstance(c, list):
        for b in c:
            if not isinstance(b, dict):
                continue
            t = b.get("type")
            if t == "text":
                parts.append(b.get("text", ""))
            elif t == "tool_use":
                parts.append(f"[tool:{b.get('name')}]")
            elif t == "tool_result":
                parts.append("[tool_result]")
    return "\n".join(parts)


def clean(t):
    t = re.sub(r"<system-reminder>.*?</system-reminder>", "", t, flags=re.S)
    t = re.sub(r"<local-command-[a-z]+>.*?</local-command-[a-z]+>", "", t, flags=re.S)
    return t.strip()


def first_user(path):
    """First real thing the user typed. Skips slash-command wrappers and /clear markers,
    which otherwise read as the session topic and tell you nothing."""
    with open(path, "rb") as f:
        for _ in range(1200):
            ln = f.readline()
            if not ln:
                break
            try:
                o = json.loads(ln)
            except Exception:
                continue
            if o.get("type") != "user":
                continue
            t = clean(text_of(o))
            if not t or "[tool_result]" in t or t.startswith("Caveat"):
                continue
            if t.lstrip().startswith("<command-") or t.lstrip().startswith("<local-command"):
                continue
            return " ".join(t.split())[:300]
    return "(opened with a slash command, read the tail for the real topic)"


def scan(path, self_id, verbose=False, where=""):
    sid = os.path.basename(path)[:-6]
    if sid == self_id:
        return None
    recs = parse_tail(path, FULL_TAIL_BYTES if verbose else TAIL_BYTES)
    if not recs and not verbose:
        recs = parse_tail(path, FULL_TAIL_BYTES)  # one huge record can fill the short tail
    if not recs:
        return f"{'=' * 96}\n{sid}  [{where or 'no process known'}]  could not be read\n"
    mtime = os.path.getmtime(path)
    cwd = next((r["cwd"] for r in reversed(recs) if r.get("cwd")), "?")

    last_user = last_asst = ""
    last_asst_ts = ""
    interrupted = False
    for r in recs:
        typ = r.get("type")
        if typ == "user":
            t = clean(text_of(r))
            if not t or "[tool_result]" in t:
                continue
            if "[Request interrupted by user]" in t:
                interrupted = True
                continue
            interrupted = False
            last_user = t
        elif typ == "assistant":
            t = text_of(r)
            if t.strip() and not t.strip().startswith("[tool:"):
                last_asst, last_asst_ts = t, r.get("timestamp", "")
                interrupted = False

    age_min = (time.time() - mtime) / 60
    if interrupted:
        state = "INTERRUPTED mid-task, needs a nudge to resume"
    elif ASK_PAT.search(last_asst[-900:]):
        state = "ASKED A QUESTION, waiting on an answer"
    else:
        state = "idle, no explicit question"
    live = where or ("LIVE" if age_min < 30 else ("recent" if age_min < 240 else "stale"))

    n = 6000 if verbose else 2500
    return "\n".join([
        "=" * 96,
        f"{sid}  [{live}, last touched {age_min:.0f} min ago]  {os.path.getsize(path)/1e6:.1f}MB",
        f"  cwd:   {cwd}",
        f"  state: {state}",
        f"  topic: {first_user(path)}",
        f"  --- user's last message ---\n{last_user[-800:]}",
        f"  --- session's last reply ({last_asst_ts}) ---\n{last_asst[-n:]}",
        "",
    ])


def warn_unregistered(procs, running):
    """Name the open windows no registry record belongs to, so none goes missing silently."""
    known = {rec["pid"] for rec in running.values()} | {own_pid(procs)}
    missing = [
        f"pid {pid} on {tty} (up {uptime})"
        for pid, (_, tty, uptime, cmd) in sorted(procs.items())
        if tty not in NO_TTY and pid not in known and is_claude(cmd)
    ]
    if missing:
        print(f"# WARNING: {len(missing)} open claude window(s) not in the registry, "
              f"so their session is unknown: {', '.join(missing)}")
        print("# A window registers when it starts, resumes, compacts or runs /clear. "
              "Until then --hours 12 finds it by transcript age, without the OPEN label.")


def report_open(paths, procs, running, self_id):
    mine = own_pid(procs)
    by_sid = {os.path.basename(p)[:-6]: p for p in paths}
    windows, unprompted, headless = [], 0, 0
    for sid, rec in running.items():
        if sid == self_id or rec["pid"] == mine:
            continue
        path = by_sid.get(sid)
        if procs[rec["pid"]][1] in NO_TTY:
            headless += 1
        elif path and os.path.getsize(path) > 2000:
            windows.append((os.path.getmtime(path), path, rec))
        else:
            unprompted += 1
    windows.sort(key=lambda w: w[0], reverse=True)

    print(
        f"# {len(windows)} session(s) open in a terminal "
        f"(scanned {time.strftime('%Y-%m-%d %H:%M %Z')})"
    )
    if unprompted:
        print(f"# {unprompted} more open with no prompt yet, not shown")
    if headless:
        print(
            f"# {headless} more running without a terminal (headless or background), not shown"
        )
    warn_unregistered(procs, running)
    print()
    for _, path, rec in windows:
        out = scan(path, self_id, where=where_running(rec, procs))
        if out:
            print(out)


def main():
    a = sys.argv[1:]
    hours = None
    self_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    only = None
    i = 0
    while i < len(a):
        if a[i] == "--hours":
            hours = float(a[i + 1]); i += 2
        elif a[i] == "--self":
            self_id = a[i + 1]; i += 2
        elif a[i] == "--full":
            only = a[i + 1]; i += 2
        else:
            i += 1

    paths = glob.glob(os.path.join(PROJ, "*", "*.jsonl"))
    if only:
        paths = [p for p in paths if only in p]
        for p in paths:
            out = scan(p, "", verbose=True)
            if out:
                print(out)
        return

    procs = processes()
    running = running_sessions(procs)
    if hours is None and procs:
        report_open(paths, procs, running, self_id)
        return
    if hours is None:
        print(
            "# ps did not run, so open windows cannot be told from closed ones. "
            "Showing the last 12 hours instead."
        )
        hours = 12.0

    cutoff = time.time() - hours * 3600
    still_open = {sid for sid, rec in running.items() if procs[rec["pid"]][1] not in NO_TTY}
    paths = [p for p in paths if os.path.getsize(p) > 2000
             and (os.path.getmtime(p) > cutoff or os.path.basename(p)[:-6] in still_open)]
    paths.sort(key=os.path.getmtime, reverse=True)
    print(f"# {len(paths)} transcript(s) touched in the last {hours:g}h or still open "
          f"(scanned {time.strftime('%Y-%m-%d %H:%M %Z')})")
    warn_unregistered(procs, running)
    print()
    for p in paths:
        rec = running.get(os.path.basename(p)[:-6])
        out = scan(p, self_id, where=where_running(rec, procs))
        if out:
            print(out)


if __name__ == "__main__":
    main()
