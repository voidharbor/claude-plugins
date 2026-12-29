import contextlib, importlib.util, io, json, os, sys, tempfile, time, unittest
from unittest import mock

SCAN = os.path.join(os.path.dirname(__file__), "..", "scripts", "session-scan.py")


def load():
    spec = importlib.util.spec_from_file_location("session_scan", SCAN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SessionScan(unittest.TestCase):
    """The default reports open windows only. A closed window listed as waiting sends the
    user looking for a terminal that is gone, and an open one left out without a word is
    a question nobody answers."""

    def run_scan(self, procs, registry, transcripts, *args):
        """procs: pid -> (ppid, tty, uptime, command). registry: (session id, pid) pairs,
        oldest first. transcripts: session ids that have one."""
        mod = load()
        with tempfile.TemporaryDirectory() as home:
            proj, reg = os.path.join(home, "projects"), os.path.join(home, "registry")
            os.makedirs(os.path.join(proj, "-tmp-app"))
            os.makedirs(reg)
            for sid in transcripts:
                with open(os.path.join(proj, "-tmp-app", sid + ".jsonl"), "w") as f:
                    for typ, text in (
                        ("user", "fix the importer " + "x" * 2000),
                        ("assistant", "Which one, A or B?"),
                    ):
                        f.write(
                            json.dumps({"type": typ, "message": {"content": text}})
                            + "\n"
                        )
            for at, (sid, pid) in enumerate(registry):
                with open(os.path.join(reg, sid + ".json"), "w") as f:
                    json.dump(
                        {
                            "session_id": sid,
                            "pid": pid,
                            "app": "SeaShell",
                            "registered_at": time.time() + at,
                        },
                        f,
                    )
            before = sorted(os.listdir(reg))
            out = io.StringIO()
            with (
                mock.patch.multiple(mod, PROJ=proj, REG=reg, processes=lambda: procs),
                mock.patch.object(sys, "argv", ["session-scan.py", *args]),
                mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": ""}),
                contextlib.redirect_stdout(out),
            ):
                mod.main()
            self.assertEqual(
                sorted(os.listdir(reg)), before, "the scan changed the registry"
            )
        return out.getvalue()

    def test_default_shows_only_windows_open_in_a_terminal(self):
        for no_tty in ("?", "??"):  # Linux, macOS
            with self.subTest(no_tty=no_tty):
                out = self.run_scan(
                    {
                        11: (1, "pts/4", "02:00", "claude --resume x"),
                        12: (1, no_tty, "02:00", "claude -p job"),
                        13: (1, "pts/5", "00:10", "claude"),
                    },
                    [
                        ("open-one", 11),
                        ("headless", 12),
                        ("no-prompt", 13),
                        ("closed", 99),
                    ],
                    ["open-one", "headless", "closed"],
                )
                self.assertIn("# 1 session(s) open in a terminal", out)
                self.assertIn(
                    "open-one  [OPEN in SeaShell (pts/4, pid 11), last touched", out
                )
                self.assertIn("ASKED A QUESTION", out)
                self.assertIn("# 1 more open with no prompt yet", out)
                self.assertIn("# 1 more running without a terminal", out)
                self.assertNotIn("closed  [", out)
                self.assertNotIn("WARNING", out)

    def test_a_cleared_window_shows_its_current_session(self):
        out = self.run_scan(
            {11: (1, "pts/4", "02:00", "claude")},
            [("before-clear", 11), ("after-clear", 11)],
            ["before-clear", "after-clear"],
        )
        self.assertIn("after-clear  [", out)
        self.assertNotIn("before-clear  [", out)

    def test_windows_the_hook_has_not_seen_are_named(self):
        out = self.run_scan(
            {
                21: (1, "pts/7", "03:00", "claude"),
                22: (1, "pts/8", "03:00", "python3 /home/me/.claude/bin/helper.py"),
            },
            [],
            ["unseen"],
        )
        self.assertIn("# 0 session(s) open", out)
        self.assertIn("WARNING: 1 open claude window(s) not in the registry", out)
        self.assertIn("pid 21 on pts/7 (up 03:00)", out)

    def test_leaves_out_the_window_it_runs_in(self):
        out = self.run_scan(
            {os.getppid(): (1, "pts/9", "01:00", "claude")},
            [("mine", os.getppid())],
            ["mine"],
        )
        self.assertIn("# 0 session(s) open", out)
        self.assertNotIn("WARNING", out)

    def test_hours_adds_closed_sessions_and_marks_the_open_ones(self):
        out = self.run_scan(
            {11: (1, "pts/4", "02:00", "claude")},
            [("open-one", 11)],
            ["open-one", "closed"],
            "--hours",
            "6",
        )
        self.assertIn("# 2 transcript(s) touched in the last 6h", out)
        self.assertIn("open-one  [OPEN in SeaShell (pts/4, pid 11), last touched", out)
        self.assertIn("closed  [LIVE, last touched", out)

    def test_hours_keeps_an_idle_open_window_and_names_unseen_ones(self):
        out = self.run_scan(
            {11: (1, "pts/4", "09:00", "claude"), 21: (1, "pts/7", "03:00", "claude")},
            [("open-one", 11)], ["open-one", "closed"], "--hours", "0",
        )
        self.assertIn("open-one  [OPEN in SeaShell", out)
        self.assertNotIn("closed  [", out)
        self.assertIn("pid 21 on pts/7", out)

    def test_foreign_registry_files_are_skipped(self):
        mod = load()
        good = {"session_id": "good", "pid": 11, "registered_at": 5}
        odd = [[], {**good, "pid": [1]}, {**good, "session_id": []}, {**good, "registered_at": None}]
        with tempfile.TemporaryDirectory() as reg:
            for i, rec in enumerate([good, *odd]):
                with open(os.path.join(reg, f"{i}.json"), "w") as f:
                    json.dump(rec, f)
            with mock.patch.object(mod, "REG", reg):
                running = mod.running_sessions({11: (1, "pts/4", "01:00", "claude")})
        self.assertEqual(list(running), ["good"])

    def test_an_unreadable_transcript_is_still_named(self):
        mod = load()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "torn.jsonl")
            with open(path, "w") as f:
                f.write("x" * 3000)
            self.assertIn("torn  [OPEN]  could not be read", mod.scan(path, "", where="OPEN"))

    def test_without_ps_it_says_so_and_sweeps_by_age(self):
        out = self.run_scan({}, [], ["some-session"])
        self.assertIn("# ps did not run", out)
        self.assertIn("some-session  [", out)

    def test_tells_a_session_from_a_helper(self):
        mod = load()
        for cmd in (
            "claude",
            "claude --resume abc",
            "/opt/homebrew/bin/claude",
            "/home/me/.local/share/claude/versions/2.1.0 -p hi",
            "node /usr/local/bin/claude", "node --no-warnings /usr/local/bin/claude",
                    "claude fix the daemon run loop",
            "node /usr/lib/node_modules/@anthropic-ai/claude-code/cli.js",
        ):
            with self.subTest(cmd=cmd):
                self.assertTrue(mod.is_claude(cmd))
        for cmd in (
            "python3 /home/me/.claude/bin/x.py",
            "zsh -c claude",
            "claude daemon run",
            "node /home/me/.claude/server.js",
        ):
            with self.subTest(cmd=cmd):
                self.assertFalse(mod.is_claude(cmd))


if __name__ == "__main__":
    unittest.main()
