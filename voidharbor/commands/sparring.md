---
description: Turn sparring partner mode (blunt, anti-cheerleader replies) on or off, or show its status. Use when the user runs /sparring or asks to switch sparring mode, blunt mode or anti-sycophancy mode on or off.
argument-hint: on | off | status
---

Run the switch with the argument the user gave. No argument means `status`.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sparring.py" <on|off|status>
```

Pass only `on`, `off` or `status`. For anything else, show those three options and run
nothing.

The switch copies the mode text into the user's `CLAUDE.md` between two marker comments, or
removes that block. It backs up `CLAUDE.md` before every change. Running sessions do not
reload `CLAUDE.md`, so also apply the change to THIS session right away:

- on: read `~/.claude/modes/sparring-partner.md` and follow it for the rest of this session.
- off: stop following the sparring partner rules for the rest of this session. Everything
  else in `CLAUDE.md` still applies.
- status: change nothing.

Reply in one or two lines with what the script printed. Other open sessions pick up the
change when they restart.

## The mode text belongs to the user

The first `on` copies the plugin's default text to `~/.claude/modes/sparring-partner.md`.
After that the script never overwrites it, so their edits survive plugin updates. If they
ask to change how sparring mode behaves, edit that file, then run `on` again to refresh
the copy in `CLAUDE.md`. Never edit the block between the markers by hand, because the
next `on` replaces it.
