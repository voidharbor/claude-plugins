import base64, io, json, os, re, struct, subprocess, sys, tempfile, threading, unittest, zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / "skills/seedyeah"
BUNDLE = HERE.parent.parent / "voidharbor/skills/seedyeah"
SCRIPT = SKILL / "scripts/seedyeah.py"
FILES = ("SKILL.md", "scripts/seedyeah.py")
KEY = "a-key-that-must-never-be-shown"

try:
    from PIL import Image
except ImportError:
    Image = None


def png(width, height):
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = (b"\0" + b"\x20\x90\x40" * width) * height
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))


# The start of a JPEG of 40x30: a comment part, then the part with the size.
JPEG = b"\xff\xd8\xff\xfe\x00\x06demo\xff\xc0\x00\x11\x08" + struct.pack(">HH", 30, 40) + b"\x03" + b"\0" * 9 + b"\xff\xd9"

LIMITS = {"resolutions": ["1K", "2K"], "aspectRatios": ["1:1", "16:9"], "promptCharacterLimit": 200, "maxInputImages": 2}
PRICES = {"resolutions": {"1K": {"usd": 0.06}, "2K": {"usd": 0.11}}}


class Venice(BaseHTTPRequestHandler):
    """Plays the API. `answers` is what it says next, `asked` what it was sent."""

    def log_message(self, *args):
        pass

    def reply(self, status, data, headers=()):
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data if isinstance(data, bytes) else json.dumps(data).encode())

    def do_GET(self):
        edit = "inpaint" in self.path
        name = "seedream-v5-pro-edit" if edit else "seedream-v5-pro"
        prices = {**PRICES, "inputImages": {"included": 1, "additional": {"usd": 0.01}}} if edit else PRICES
        self.reply(200, {"data": [{"id": name, "model_spec": {"constraints": LIMITS, "pricing": prices}}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.asked.append((self.path, body, self.headers["Authorization"]))
        self.reply(*self.server.answers.pop(0))


class WithVenice(unittest.TestCase):
    def setUp(self):
        self.venice = HTTPServer(("127.0.0.1", 0), Venice)
        self.venice.answers, self.venice.asked = [], []
        threading.Thread(target=self.venice.serve_forever, daemon=True).start()
        self.addCleanup(self.venice.server_close)
        self.addCleanup(self.venice.shutdown)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.out = self.home / "pictures"

    def run_script(self, *words, key=KEY, stdin=""):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home), "PYTHONPATH": os.pathsep.join(sys.path),
               "VENICE_API_URL": f"http://127.0.0.1:{self.venice.server_port}"}
        if key:
            env["VENICE_API_KEY"] = key
        done = subprocess.run([sys.executable, str(SCRIPT), *words, "--out", str(self.out)], env=env, input=stdin, capture_output=True, text=True)
        self.assertNotIn(KEY, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done

    def saved(self):
        return sorted(path.name for path in self.out.iterdir()) if self.out.exists() else []


class Making(WithVenice):
    def test_saves_every_version_under_what_it_really_is(self):
        self.venice.answers = [(200, {"images": [base64.b64encode(data).decode() for data in (png(16, 9), JPEG)]})]
        done = self.run_script("A red barn, at dusk", "-n", "2", "--aspect", "16:9")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.saved(), ["a-red-barn-at-dusk.jpg", "a-red-barn-at-dusk.png"])
        self.assertIn("16x9", done.stdout)
        self.assertIn("40x30", done.stdout)
        self.assertIn("$0.12", done.stdout)
        path, body, key = self.venice.asked[0]
        self.assertEqual((path, key), ("/image/generate", f"Bearer {KEY}"))
        self.assertEqual((body["model"], body["variants"], body["aspect_ratio"], body["resolution"]), ("seedream-v5-pro", 2, "16:9", "1K"))

    def test_never_writes_over_a_file(self):
        self.venice.answers = [(200, {"images": [base64.b64encode(png(2, 2)).decode()]}) for _ in range(2)]
        for _ in range(2):
            self.run_script("barn", "--name", "barn")
        self.assertEqual(self.saved(), ["barn-2.png", "barn.png"])

    def test_a_dry_run_shows_the_price_and_needs_no_key(self):
        done = self.run_script("barn", "--size", "2K", "-n", "4", "--dry-run", key=None)
        self.assertIn("$0.44", done.stdout)
        self.assertEqual((self.venice.asked, self.saved()), ([], []))

    def test_wrong_choices_stop_before_anything_is_paid(self):
        for words, said in ((["barn", "--size", "8K"], "1K, 2K"), (["barn", "--aspect", "7:1"], "1:1, 16:9"),
                            (["barn", "--model", "seedream-v9"], "seedream-v5-pro"), (["x" * 201], "at most 200 characters")):
            with self.subTest(said=said):
                done = self.run_script(*words)
                self.assertEqual(done.returncode, 1)
                self.assertIn(said, done.stderr)
        self.assertEqual(self.venice.asked, [])

    def test_the_description_can_come_from_standard_input(self):
        self.venice.answers = [(200, {"images": [base64.b64encode(png(2, 2)).decode()]})]
        self.run_script("-", stdin='A sign that reads "OPEN"\n')
        self.assertEqual(self.venice.asked[0][1]["prompt"], 'A sign that reads "OPEN"')

    def test_the_key_can_come_from_opencode(self):
        store = self.home / ".local/share/opencode/auth.json"
        store.parent.mkdir(parents=True)
        store.write_text(json.dumps({"venice": {"type": "api", "key": KEY}}))
        self.venice.answers = [(200, {"images": [base64.b64encode(png(2, 2)).decode()]})]
        self.run_script("barn", key=None)
        self.assertEqual(self.venice.asked[0][2], f"Bearer {KEY}")


class Refusals(WithVenice):
    def test_each_says_what_to_do(self):
        for key, answer, said in ((None, None, "VENICE_API_KEY"), (KEY, (401, {"error": "Authentication failed"}), "does not accept this API key"),
                                  (KEY, (402, {"error": "Insufficient balance"}), "no credit left"),
                                  (KEY, (422, {"error": "Policy", "suggested_prompt": "a calm barn", "credits_refunded": False}), "Suggested wording: a calm barn"),
                                  (KEY, (500, b"<html>oops</html>"), "(500)"), (KEY, (200, b"not a list"), "does not understand"),
                                  (KEY, (200, {"images": [base64.b64encode(b"<html>").decode()]}), "not a picture")):
            with self.subTest(said=said):
                self.venice.answers = [answer] if answer else []
                done = self.run_script("barn", key=key)
                self.assertEqual(done.returncode, 1)
                self.assertIn(said, done.stderr)
        self.assertEqual(self.saved(), [])


@unittest.skipUnless(Image, "Pillow is not installed")
class Editing(WithVenice):
    def photo(self, name="photo.jpg", size=(60, 40), **more):
        path = self.home / name
        Image.new("RGB", size, "red").save(path, **more)
        return str(path)

    def test_a_photo_goes_out_upright_and_without_its_hidden_data(self):
        hidden = Image.Exif()
        hidden[0x0112] = 6  # The camera was held upright: the pixels lie on their side.
        hidden[0x010F] = "MakerOfTheCamera"
        hidden.get_ifd(0x8825)[1] = "N"  # Part of the place it was taken.
        photo = self.photo(exif=hidden)
        self.assertIn(b"MakerOfTheCamera", Path(photo).read_bytes())
        self.venice.answers = [(200, png(8, 8))]
        done = self.run_script("make it blue", "-i", photo, "--name", "blue")
        self.assertEqual(self.saved(), ["blue.png"], done.stderr)
        path, body, _ = self.venice.asked[0]
        self.assertEqual((path, body["modelId"]), ("/image/multi-edit", "seedream-v5-pro-edit"))
        sent = base64.b64decode(body["images"][0])
        self.assertNotIn(b"MakerOfTheCamera", sent)
        with Image.open(io.BytesIO(sent)) as picture:
            self.assertEqual((picture.size, dict(picture.getexif())), ((40, 60), {}))

    def test_references_count_in_the_price_and_against_the_limit(self):
        photos = [self.photo(f"{number}.jpg") for number in range(3)]
        done = self.run_script("mix", "-i", photos[0], "-i", photos[1], "--dry-run")
        self.assertIn("$0.07", done.stdout)
        done = self.run_script("mix", *(word for photo in photos for word in ("-i", photo)))
        self.assertIn("at most 2 pictures", done.stderr)

    def test_a_file_that_is_no_picture_is_named(self):
        (self.home / "notes.jpg").write_text("hello")
        done = self.run_script("mix", "-i", str(self.home / "notes.jpg"))
        self.assertIn("cannot be read as a picture", done.stderr)


class Published(unittest.TestCase):
    """What strangers install: the same copy both ways, with nothing of the author's machine."""

    HOME_PATH = re.compile(r"(?:/Users|/home)/(?!<)[A-Za-z0-9._-]+")

    def test_bundle_ships_identical_copies(self):
        for name in FILES:
            with self.subTest(file=name):
                self.assertTrue((BUNDLE / name).exists(), f"bundle is missing skills/seedyeah/{name}")
                self.assertEqual((SKILL / name).read_bytes(), (BUNDLE / name).read_bytes(),
                                 f"{name} drifted: cp seedyeah/skills/seedyeah/{name} voidharbor/skills/seedyeah/{name}")

    def test_no_price_is_taken_for_the_words_of_the_user(self):
        # In a skill that is typed as a command, $0 and the like stand for what the user typed.
        # One "$0.06" is enough to lose the whole description.
        self.assertEqual(re.findall(r"\$(?:\d|ARGUMENTS)", (SKILL / "SKILL.md").read_text()), [])

    def test_no_hardcoded_home_directory(self):
        for name in FILES:
            with self.subTest(file=name):
                self.assertEqual(self.HOME_PATH.findall((SKILL / name).read_text()), [])


if __name__ == "__main__":
    unittest.main()
