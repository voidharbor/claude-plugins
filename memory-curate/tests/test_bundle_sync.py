import os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(__file__)
MC = os.path.join(HERE, "..")
BUNDLE = os.path.join(HERE, "..", "..", "voidharbor")
SCAN = os.path.join(MC, "scripts", "memory-scan.py")

# The voidharbor bundle ships a copy of every command and the script it runs.
# The bundle once shipped this command without memory-scan.py, so the bundled
# /memory-curate failed on its first step. A missing copy fails here.
SYNCED = [
    ("commands/memory-curate.md", "commands/memory-curate.md"),
    ("scripts/memory-scan.py", "scripts/memory-scan.py"),
]

MEMORY = """---
name: {name}
description: "{name}"
metadata:
  type: {kind}
---

{name}
"""


class BundleCopiesInSync(unittest.TestCase):
    def test_bundle_ships_identical_copies(self):
        for src_rel, dst_rel in SYNCED:
            src = os.path.join(MC, src_rel)
            dst = os.path.join(BUNDLE, dst_rel)
            with self.subTest(file=src_rel):
                self.assertTrue(os.path.exists(dst), f"bundle is missing {dst_rel}")
                with open(src, "rb") as a, open(dst, "rb") as b:
                    self.assertEqual(
                        a.read(), b.read(),
                        f"{dst_rel} drifted from the memory-curate original: "
                        f"re-copy it (cp memory-curate/{src_rel} "
                        f"voidharbor/{dst_rel})",
                    )


class TwoTierIndex(unittest.TestCase):
    """A hub-*.md that MEMORY.md lists is an index too, and an index near the
    load limit has to be reported before Claude Code starts cutting it."""

    def scan(self, index_text, hub_text):
        with tempfile.TemporaryDirectory() as home:
            store = os.path.join(home, ".claude", "projects", "-demo", "memory")
            os.makedirs(store)
            files = {
                "MEMORY.md": index_text,
                "hub-topics.md": MEMORY.format(name="hub-topics", kind="reference") + hub_text,
                "rule-one.md": MEMORY.format(name="rule-one", kind="feedback"),
                "cold-fact.md": MEMORY.format(name="cold-fact", kind="project"),
                "stray.md": MEMORY.format(name="stray", kind="project"),
            }
            for name, body in files.items():
                with open(os.path.join(store, name), "w") as fh:
                    fh.write(body)
            env = dict(os.environ, HOME=home)
            out = subprocess.run(
                [sys.executable, SCAN, "--days", "1", "--top", "1"],
                env=env, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(out.returncode, 0, out.stderr)
            return out.stdout

    INDEX = "- [Hub](hub-topics.md): cold topics\n- [Rule](rule-one.md): a rule\n"
    HUB = "- [Cold](cold-fact.md): a cold fact\n"

    def test_file_listed_only_in_a_hub_counts_as_indexed(self):
        out = self.scan(self.INDEX, self.HUB)
        flagged = [l for l in out.splitlines() if "not-in-index" in l]
        self.assertEqual(len(flagged), 1, out)
        self.assertIn("stray.md", flagged[0])
        self.assertNotIn("index-over-cap", out)

    def test_long_index_is_reported_before_the_load_limit(self):
        padding = "".join(f"- note {i}\n" for i in range(190))
        out = self.scan(self.INDEX + padding, self.HUB)
        self.assertIn("index-over-cap", out)


if __name__ == "__main__":
    unittest.main()
