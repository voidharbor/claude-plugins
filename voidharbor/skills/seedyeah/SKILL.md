---
name: seedyeah
description: Use when the user types /seedyeah or asks for a picture from Seedream. Makes images from a description and edits photos with ByteDance's Seedream V5 Pro through the Venice AI API, and saves them as files. Good at readable lettering, photo looks and edits that leave the rest of a photo alone. Needs a Venice API key. Not for charts, diagrams or screenshots.
---

# seedyeah: pictures from Seedream V5 Pro

`scripts/seedyeah.py` in this skill's folder sends one request to Venice AI and saves what
comes back. Everything after `/seedyeah` is what the user wants to see. If that is nothing,
ask what the picture should show.

## Run it

```
python3 "<this skill's folder>/scripts/seedyeah.py" "DESCRIPTION" --out "FOLDER" --name NAME
```

| Option | What it does |
|---|---|
| `-i photo.jpg` | Edits that photo instead of starting from nothing. Repeat it to add references, up to 10 photos in all. The first one is the photo that is changed. |
| `--size 1K` or `2K` | 1K is the default. A 16:9 picture at 1K is 1376x768. |
| `--aspect 16:9` | 1:1, 5:4, 4:3, 3:2, 16:9, 21:9 and the same upright. An edit keeps the shape of the photo when you leave it out. |
| `-n 2` | Up to 4 versions of the same description. |
| `--seed 7` | Same words and same number: a similar picture again. Not for edits. |
| `--model seedream-v5-5` | Another Seedream on Venice. |
| `--dry-run` | Checks the choices against Venice's live list and shows the price. Makes nothing. |

For a long description, or one with quote marks in it, write it to a file and use `-` in its
place: `seedyeah.py - --out FOLDER < description.txt`.

It takes about 30 seconds a picture. It never writes over a file. Read the paths from its
output instead of guessing them: Venice sends PNG or JPEG as it likes, and the file ending
follows what came back.

## The steps

1. **Pick the folder.** The project or job the picture belongs to. Without one, a folder the
   user can open, such as Pictures or Downloads. Never a temporary folder.
2. **Write the description** with the recipe below. Do not send the user's five words as they
   are, and do not add things they would be surprised by.
3. **Make it.** Start at 1K. Go to 2K for the one they keep, or when they ask for print,
   a wallpaper or small lettering.
4. **Look at every picture yourself** before you show it. Check the spelling of every word in
   it, counts, hands and faces, and for an edit whether anything changed that should not have.
   When it fails, change the description and run it again. After two tries say what is still
   wrong instead of spending more.
5. **Hand it over**: the path, what it cost, and anything that is not quite right.

## A description that works

Write sentences, not a pile of keywords. In this order:

1. What kind of picture it is: photo, flat vector sticker, watercolour, 3D render.
2. The subject and what it is doing.
3. Where it is, the time of day and the light.
4. The view: wide shot, close-up, from above, and a lens for a photo ("35mm").
5. Words in the picture go in double quotes, with where they stand and how they look:
   `a neon sign on the roof reads "OPEN LATE" in red script`.

Say what should be there, not what should be missing: "an empty street", not "no people".

**For an edit**, say what changes, then name what stays: `Change the front door to dark green.
Keep the brick, the windows, the lamp and the camera angle exactly as they are.` What is not
named can change. For a second round, go back to the original photo with both changes in one
description. An edit of an edit drifts.

## What it costs, and where things go

- 6 cents for a picture at 1K and 11 cents at 2K, checked in December 2026. The script prints the
  price of today. Say it before you make more than four.
- The description and the photos go to Venice AI, which passes them to ByteDance without the
  account's name. ByteDance may keep them. So leave out names, addresses, prices and anything
  else private, and ask before you send a photo with people in it.
- The script turns a photo upright and takes the camera's hidden data out of it before it is
  sent, the place it was taken included. That needs Pillow.
- Never print or repeat the API key. The script finds it by itself: `VENICE_API_KEY`, or the
  Venice account connected in OpenCode.

## When it stops

| It says | Do this |
|---|---|
| No Venice API key was found | Give the user the two ways it names. Do not ask them to paste a key into the chat. |
| No credit left | They add credit at venice.ai. |
| Refused under the content rules | Show the suggested wording, if there is one. Do not reword around the rule. |
| Venice is busy | It tries three times by itself. Then wait a few minutes. |
| Not offered by this model | Pick from the list it prints. |
