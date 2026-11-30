#!/usr/bin/env python3
"""sparring: switch "sparring partner" mode on or off in your user CLAUDE.md.

usage: sparring.py on | off | status

on      copies ~/.claude/modes/sparring-partner.md into CLAUDE.md between markers
        (run it again after editing the mode file to refresh the copy)
off     removes that block and leaves the rest of CLAUDE.md alone
status  says ON or OFF, and whether the copy matches the mode file

The mode file is yours to edit. The first "on" seeds it from the default that
ships with the plugin, and nothing here overwrites it after that.

Every change backs up CLAUDE.md to ~/.claude/backups/sparring/ first.
New Claude sessions pick up the change; running ones do not reload CLAUDE.md.
"""
import os
import re
import shutil
import sys
import time

CONFIG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
CLAUDE_MD = os.path.join(CONFIG, "CLAUDE.md")
MODE_FILE = os.path.join(CONFIG, "modes", "sparring-partner.md")
BACKUP_DIR = os.path.join(CONFIG, "backups", "sparring")
DEFAULT_MODE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, "modes", "sparring-partner.md"
)
BEGIN = "<!-- sparring:begin (managed by /sparring; edit modes/sparring-partner.md in your Claude config folder, then run: /sparring on) -->"
END = "<!-- sparring:end -->"
BLOCK_RE = re.compile(r"\n*<!-- sparring:begin.*?<!-- sparring:end -->\n?", re.S)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write_atomic(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".sparring-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    if os.path.exists(path):
        shutil.copymode(path, tmp)
    os.replace(tmp, path)


def backup():
    """Copy CLAUDE.md aside before changing it. Nothing to save if it is not there yet."""
    if not os.path.exists(CLAUDE_MD):
        return None
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stem = os.path.join(BACKUP_DIR, "CLAUDE.md." + time.strftime("%Y%m%d-%H%M%S"))
    dest, n = stem, 1
    while os.path.exists(dest):
        n += 1
        dest = f"{stem}-{n}"
    shutil.copy2(CLAUDE_MD, dest)
    return dest


def seed_mode_file():
    """Give the user their own editable copy of the mode text, once."""
    if os.path.exists(MODE_FILE):
        return False
    os.makedirs(os.path.dirname(MODE_FILE), exist_ok=True)
    shutil.copyfile(DEFAULT_MODE, MODE_FILE)
    return True


def strip_block(text):
    rest = BLOCK_RE.sub("\n", text).rstrip("\n")
    return rest + "\n" if rest.strip() else ""


def build_block():
    body = read(MODE_FILE).strip("\n")
    return "\n" + BEGIN + "\n" + body + "\n" + END + "\n"


def current_block(text):
    m = BLOCK_RE.search(text)
    return m.group(0) if m else None


def note(bak):
    return f"  [backup {bak}]" if bak else ""


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    text = read(CLAUDE_MD) if os.path.exists(CLAUDE_MD) else ""
    block = current_block(text)
    on = block is not None

    if cmd == "status":
        if not on:
            print("sparring: OFF")
        elif not os.path.exists(MODE_FILE):
            print("sparring: ON (mode file missing; run 'on' to restore the default)")
        elif block.strip("\n") == build_block().strip("\n"):
            print("sparring: ON")
        else:
            print("sparring: ON (mode file edited since; run 'on' to refresh)")
        return 0

    if cmd == "on":
        seeded = seed_mode_file()
        rest = strip_block(text)
        new = rest + build_block() if rest else build_block().lstrip("\n")
        if new == text:
            print("sparring: already ON")
            return 0
        bak = backup()
        write_atomic(CLAUDE_MD, new)
        extra = f"  [mode text created at {MODE_FILE}]" if seeded else ""
        print(f"sparring: ON{' (refreshed)' if on else ''}{note(bak)}{extra}")
        return 0

    if cmd == "off":
        if not on:
            print("sparring: already OFF")
            return 0
        bak = backup()
        write_atomic(CLAUDE_MD, strip_block(text))
        print(f"sparring: OFF{note(bak)}")
        return 0

    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
