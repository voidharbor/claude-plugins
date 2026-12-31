#!/usr/bin/env python3
"""Make or edit pictures with ByteDance's Seedream V5 Pro, through the Venice AI API.

    seedyeah.py "a red barn at dusk, wide shot" --out pictures --aspect 16:9
    seedyeah.py "make the door dark green, keep everything else" -i house.jpg --out pictures

Prints the path and size of every picture it saves, and what they cost at the list price.
Needs a Venice API key in VENICE_API_KEY, or Venice connected in OpenCode. Editing photos
also needs Pillow.
"""
import argparse
import base64
import io
import json
import os
import re
import struct
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = os.environ.get("VENICE_API_URL", "https://api.venice.ai/api/v1").rstrip("/")
MODEL = "seedream-v5-pro"
# The API takes 25 MB for one picture and 32 MiB for a whole request, and base64 adds a third.
MOST_BYTES = 23_000_000
LONGEST_SIDE = 4096
# Busy or too many requests at once. Nothing was made, so asking again costs nothing.
TRY_AGAIN = (429, 503)


class Problem(Exception):
    """Something the person can act on. Its text is all they need to see."""


def find_key():
    key = os.environ.get("VENICE_API_KEY", "").strip()
    if key:
        return key
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    try:
        key = json.loads((data / "opencode/auth.json").read_text())["venice"]["key"]
    except (OSError, ValueError, KeyError, TypeError):
        key = ""
    if not key:
        raise Problem("No Venice API key was found. Make one at https://venice.ai/settings/api and put it in "
                      "VENICE_API_KEY, or connect Venice in OpenCode with: opencode auth login")
    return key


def ask(path, body=None, key=None, seconds=300):
    """The status, headers and bytes of the answer. A refusal comes back the same way."""
    headers = {"User-Agent": "seedyeah"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body).encode()
    request = urllib.request.Request(f"{API}/{path}", data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=seconds) as answer:
            return answer.status, answer.headers, answer.read()
    except urllib.error.HTTPError as refusal:
        return refusal.code, refusal.headers, refusal.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        raise Problem(f"Venice could not be reached: {getattr(error, 'reason', error)}") from None


def model_facts(model, editing):
    """What Venice says about the model today, or None when it cannot be asked."""
    try:
        status, _, text = ask(f"models?type={'inpaint' if editing else 'image'}", seconds=15)
        models = json.loads(text)["data"] if status == 200 else None
    except (Problem, ValueError, KeyError):
        return None
    if models is None:
        return None
    for entry in models:
        if entry["id"] == model:
            return entry["model_spec"]
    near = ", ".join(entry["id"] for entry in models if entry["id"].startswith("seedream"))
    raise Problem(f"Venice has no model {model}. Its Seedream models are: {near or 'none at the moment'}.")


def check_choices(facts, args):
    limits = facts.get("constraints", {})
    for wanted, offered, name in ((args.size, limits.get("resolutions"), "--size"), (args.aspect, limits.get("aspectRatios"), "--aspect")):
        if wanted and offered and wanted not in offered:
            raise Problem(f"{name} {wanted} is not offered by {args.model}. It can be: {', '.join(offered)}.")
    most = limits.get("maxInputImages")
    if most and len(args.image) > most:
        raise Problem(f"{args.model} takes at most {most} pictures at once.")
    if len(args.prompt) > limits.get("promptCharacterLimit", len(args.prompt)):
        raise Problem(f"The description is too long. {args.model} reads at most {limits['promptCharacterLimit']} characters.")


def list_price(facts, args):
    """What one picture costs in dollars, or None when Venice did not say."""
    pricing = (facts or {}).get("pricing", {})
    one = pricing.get("resolutions", {}).get(args.size) or pricing.get("generation") or pricing.get("inpaint")
    if not one:
        return None
    extra = pricing.get("inputImages", {})
    more = max(0, len(args.image) - extra.get("included", 0)) * extra.get("additional", {}).get("usd", 0)
    return one["usd"] + more


def picture_for_upload(path):
    """The picture upright, not needlessly large, and without the hidden data of the camera,
    which can hold the place where it was taken."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise Problem("Editing a photo needs Pillow, which also takes the place and time out of it: python3 -m pip install pillow") from None
    try:
        with Image.open(path) as opened:
            picture = ImageOps.exif_transpose(opened)
            see_through = "A" in picture.getbands() or "transparency" in picture.info
            picture = picture.convert("RGBA" if see_through else "RGB")
    except OSError as error:
        raise Problem(f"{path} cannot be read as a picture: {error}") from None
    picture.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
    # A new picture from the bare pixels: what Pillow carries along with an opened one stays behind.
    clean = Image.new(picture.mode, picture.size)
    clean.paste(picture)
    held = io.BytesIO()
    if see_through:
        clean.save(held, "PNG")
    else:
        clean.save(held, "JPEG", quality=95)
    return held.getvalue()


def refusal(status, text):
    try:
        said = json.loads(text)
    except ValueError:
        said = {}
    reason = said.get("error") or f"code {status}"
    if status == 401:
        return Problem(f"Venice does not accept this API key ({reason}).")
    if status == 402:
        return Problem("The Venice account has no credit left. Add some at https://venice.ai")
    if status == 422:
        parts = [f"Refused under the content rules: {reason}"]
        if said.get("credits_refunded") is False:
            parts.append("It was charged all the same.")
        if said.get("suggested_prompt"):
            parts.append(f"Suggested wording: {said['suggested_prompt']}")
        return Problem(" ".join(parts))
    return Problem(f"Venice answered with an error ({status}): {reason}")


def make(args, key, uploads):
    """The pictures as bytes, and the headers of the answer."""
    if uploads:
        body = {"modelId": args.model, "prompt": args.prompt, "images": [base64.b64encode(data).decode() for data in uploads],
                "resolution": args.size, "output_format": "png"}
        path = "image/multi-edit"
    else:
        body = {"model": args.model, "prompt": args.prompt, "resolution": args.size, "format": "png", "hide_watermark": True}
        path = "image/generate"
        if args.count > 1:
            body["variants"] = args.count
        if args.seed is not None:
            body["seed"] = args.seed
    if args.aspect:
        body["aspect_ratio"] = args.aspect
    for wait in (5, 15, None):
        status, headers, answer = ask(path, body, key)
        if status not in TRY_AGAIN or wait is None:
            break
        print(f"Venice is busy, trying again in {wait} seconds.", file=sys.stderr)
        time.sleep(wait)
    if status != 200:
        raise refusal(status, answer)
    if uploads:
        return [answer], headers
    try:
        return [base64.b64decode(picture) for picture in json.loads(answer)["images"]], headers
    except (ValueError, KeyError):
        raise Problem("Venice gave an answer this script does not understand.") from None


def look_at(data):
    """The file ending that fits a picture, and its width and height where the first bytes say so.
    Venice does not always send the format it was asked for."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", struct.unpack(">II", data[16:24])
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", None
    if data[:3] != b"\xff\xd8\xff":
        raise Problem("Venice sent something that is not a picture.")
    at = 2
    while at + 9 <= len(data) and data[at] == 0xFF:
        # The part that holds the size. The three left out are numbered like it and hold other things.
        if 0xC0 <= data[at + 1] <= 0xCF and data[at + 1] not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5:at + 9])
            return "jpg", (width, height)
        at += 2 + int.from_bytes(data[at + 2:at + 4], "big")
    return "jpg", None


def save(data, folder, name, ending):
    """Saves under NAME.png, or NAME-2.png and so on. Never over a file that is there."""
    number = 1
    while True:
        path = folder / (f"{name}.{ending}" if number == 1 else f"{name}-{number}.{ending}")
        try:
            with open(path, "xb") as file:
                file.write(data)
            return path
        except FileExistsError:
            number += 1


def read_words():
    parser = argparse.ArgumentParser(description="Make or edit pictures with Seedream V5 Pro through Venice AI.")
    parser.add_argument("prompt", help="what the picture shows, or what to change. - reads it from standard input")
    parser.add_argument("-i", "--image", action="append", default=[], metavar="FILE", help="a photo to change. The first is the one that is changed, more are references")
    parser.add_argument("--out", default=".", metavar="FOLDER", help="where to save. Made when it is not there. Default: this folder")
    parser.add_argument("--name", help="file name without its ending. Default: the first words of the description")
    parser.add_argument("--size", default="1K", help="1K (default) or 2K")
    parser.add_argument("--aspect", metavar="W:H", help="for example 1:1, 4:3, 16:9 or 9:16. Default: square, or the shape of the photo")
    parser.add_argument("-n", "--count", type=int, default=1, choices=range(1, 5), metavar="1-4", help="how many versions to make")
    parser.add_argument("--seed", type=int, help="the same number and words give a similar picture again. Not for edits")
    parser.add_argument("--model", default=MODEL, help=f"another Seedream on Venice, for example seedream-v5-5. Default: {MODEL}")
    parser.add_argument("--dry-run", action="store_true", help="check everything and show the price, make nothing")
    args = parser.parse_args()
    if args.prompt == "-":
        args.prompt = sys.stdin.read()
    args.prompt = args.prompt.strip()
    if not args.prompt:
        parser.error("the description is empty")
    if args.image and args.seed is not None:
        parser.error("--seed does not work with -i: Venice takes no seed for edits")
    if args.image and not args.model.endswith("-edit"):
        args.model += "-edit"
    return args


def main():
    args = read_words()
    uploads = [picture_for_upload(path) for path in args.image]
    if sum(map(len, uploads)) > MOST_BYTES:
        raise Problem("These photos are too large together. Use fewer of them or make them smaller.")
    facts = model_facts(args.model, bool(uploads))
    if facts:
        check_choices(facts, args)
    one = list_price(facts, args)

    def price(count):
        return f"${one * count:.2f} at Venice's list price" if one else "for the price see https://docs.venice.ai/pricing"

    if args.dry_run:
        print(f"Would make {args.count} at {args.size} with {args.model}: {price(args.count)}")
        return
    key = find_key()
    folder = Path(args.out).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", args.name or " ".join(args.prompt.split()[:6])).strip("-.").lower()[:60] or "picture"
    # An edit answers with one picture, so more versions are more requests.
    rounds = args.count if uploads else 1
    saved = 0
    for _ in range(rounds):
        pictures, headers = make(args, key, uploads)
        for data in pictures:
            ending, size = look_at(data)
            print(f"{save(data, folder, name, ending).resolve()}{f'  {size[0]}x{size[1]}' if size else ''}", flush=True)
            saved += 1
        if headers.get("x-venice-is-content-violation") == "true":
            print("Venice marked this as against its rules, so the picture may be black.", file=sys.stderr)
        elif headers.get("x-venice-is-blurred") == "true":
            print("Venice blurred this one: the safe mode of the API key is on.", file=sys.stderr)
        if headers.get("x-venice-deprecated-replacement"):
            print(f"{args.model} is being retired. Venice names {headers['x-venice-deprecated-replacement']} in its place.", file=sys.stderr)
    if saved < args.count:
        print(f"Only {saved} of {args.count} came back. The rest were refused under the content rules.", file=sys.stderr)
    print(f"{saved} made with {args.model}: {price(saved)}")


if __name__ == "__main__":
    try:
        main()
    except Problem as problem:
        sys.exit(f"seedyeah: {problem}")
    except KeyboardInterrupt:
        sys.exit(130)
