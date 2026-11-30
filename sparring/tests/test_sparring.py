import os, re, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(__file__)
SP = os.path.join(HERE, "..")
BUNDLE = os.path.join(HERE, "..", "..", "voidharbor")
SCRIPT = os.path.join(SP, "scripts", "sparring.py")

# The voidharbor bundle ships a copy of the command, the script and the default
# mode text. The script finds the default relative to itself, so all three have
# to travel together.
SYNCED = [
    ("commands/sparring.md", "commands/sparring.md"),
    ("scripts/sparring.py", "scripts/sparring.py"),
    ("modes/sparring-partner.md", "modes/sparring-partner.md"),
]

MINE = "# My rules\n\nAlways run the tests.\n"


class BundleCopiesInSync(unittest.TestCase):
    def test_bundle_ships_identical_copies(self):
        for src_rel, dst_rel in SYNCED:
            src = os.path.join(SP, src_rel)
            dst = os.path.join(BUNDLE, dst_rel)
            with self.subTest(file=src_rel):
                self.assertTrue(os.path.exists(dst), f"bundle is missing {dst_rel}")
                with open(src, "rb") as a, open(dst, "rb") as b:
                    self.assertEqual(
                        a.read(), b.read(),
                        f"{dst_rel} drifted from the sparring original: re-copy it "
                        f"(cp sparring/{src_rel} voidharbor/{dst_rel})",
                    )


class NothingPersonalShips(unittest.TestCase):
    """Checked by pattern, so the test does not publish what it guards against."""

    HOME_PATH = re.compile(r"(?:/Users|/home)/(?!<)[A-Za-z0-9._-]+")

    def test_no_hardcoded_home_directory(self):
        for src_rel, _ in SYNCED:
            with open(os.path.join(SP, src_rel)) as fh:
                hits = self.HOME_PATH.findall(fh.read())
            with self.subTest(file=src_rel):
                self.assertEqual(hits, [], f"{src_rel} hardcodes a home directory {hits}")


class Switch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.cfg = os.path.join(self.home, ".claude")
        self.claude_md = os.path.join(self.cfg, "CLAUDE.md")
        self.mode = os.path.join(self.cfg, "modes", "sparring-partner.md")
        self.backups = os.path.join(self.cfg, "backups", "sparring")

    def tearDown(self):
        self.tmp.cleanup()

    def run_switch(self, *args):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
        env["HOME"] = self.home
        return subprocess.run([sys.executable, SCRIPT, *args], env=env,
                              capture_output=True, text=True, timeout=30)

    def write_claude_md(self, text):
        os.makedirs(self.cfg, exist_ok=True)
        with open(self.claude_md, "w") as fh:
            fh.write(text)

    def read_claude_md(self):
        with open(self.claude_md) as fh:
            return fh.read()

    def test_on_then_off_restores_the_users_file(self):
        self.write_claude_md(MINE)
        self.assertIn("OFF", self.run_switch("status").stdout)
        out = self.run_switch("on")
        self.assertEqual(out.returncode, 0, out.stderr)
        body = self.read_claude_md()
        self.assertTrue(body.startswith(MINE))
        self.assertIn("<!-- sparring:begin", body)
        self.assertIn("Sparring partner mode", body)
        self.assertEqual(self.run_switch("status").stdout.strip(), "sparring: ON")
        self.assertEqual(self.run_switch("off").returncode, 0)
        self.assertEqual(self.read_claude_md(), MINE)

    def test_every_change_backs_up_first(self):
        self.write_claude_md(MINE)
        self.run_switch("on")
        saved = os.listdir(self.backups)
        self.assertEqual(len(saved), 1)
        with open(os.path.join(self.backups, saved[0])) as fh:
            self.assertEqual(fh.read(), MINE)

    def test_works_when_there_is_no_claude_md_yet(self):
        out = self.run_switch("on")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(self.read_claude_md().startswith("<!-- sparring:begin"))
        self.assertTrue(os.path.exists(self.mode))
        self.run_switch("off")
        self.assertEqual(self.read_claude_md(), "")

    def test_edited_mode_text_is_kept_and_refreshed(self):
        self.write_claude_md(MINE)
        self.run_switch("on")
        with open(self.mode, "w") as fh:
            fh.write("## Sparring partner mode (ON)\n\nMy own rules.\n")
        self.assertIn("edited since", self.run_switch("status").stdout)
        self.assertIn("refreshed", self.run_switch("on").stdout)
        body = self.read_claude_md()
        self.assertIn("My own rules.", body)
        self.assertEqual(body.count("<!-- sparring:begin"), 1)
        with open(self.mode) as fh:
            self.assertIn("My own rules.", fh.read())
        self.assertIn("already ON", self.run_switch("on").stdout)

    def test_unknown_argument_changes_nothing(self):
        self.write_claude_md(MINE)
        out = self.run_switch("maybe")
        self.assertEqual(out.returncode, 2)
        self.assertEqual(self.read_claude_md(), MINE)
        self.assertFalse(os.path.exists(self.backups))


if __name__ == "__main__":
    unittest.main()
