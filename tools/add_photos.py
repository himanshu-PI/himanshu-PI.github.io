#!/usr/bin/env python3
"""Add photos to the site's Photos page.

Usage (run from anywhere):

    python3 tools/add_photos.py PATH [PATH ...]

PATH is an image file or a folder of images. These are your originals; they are
only read, never changed.

For every image it writes three copies under assets/photos/:

    thumb/NAME.jpg   small, for the grid
    large/NAME.jpg   2000 px, shown when a photo is opened
    full/NAME.jpg    original pixel size, behind the "Full resolution" link
                     (skipped when the original is barely bigger than "large")

Every copy has the camera metadata removed, including GPS location.

It then adds an entry for each new photo at the top of _data/photos.yml, where
you can fill in "location" and "caption". Photos already listed there are left
alone, so it is safe to run the script again on the same folder.

Options:
    --no-full   do not write full-size copies (for example if you link to
                Google Drive instead: put the link in the photo's "full:" field)

Needs Pillow:  pip install pillow   (or: sudo apt install python3-pil)
"""
import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("Pillow is missing. Install it with:  pip install pillow")

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "photos"
DATA = ROOT / "_data" / "photos.yml"

THUMB_EDGE = 800     # longest side of the grid image, in pixels
LARGE_EDGE = 2000    # longest side of the opened image, in pixels
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}

HEADER = """\
# One entry per photo, shown on the Photos page in this order (top = first).
# tools/add_photos.py adds new entries at the top; edit the text fields freely.
#
#   file      name of the image under assets/photos/thumb, large and full
#   width     pixel size of the original (used for the grid layout)
#   height
#   full      true  = "Full resolution" opens assets/photos/full/<file>
#             a URL = "Full resolution" opens that link (for example Google Drive)
#             leave it out for no full-resolution link
#   taken     date from the camera, if it recorded one (not shown on the page)
#   location  short place name, shown on hover and under the opened photo
#   caption   optional sentence shown under the opened photo
"""


def slug(path):
    name = re.sub(r"[^a-z0-9]+", "-", path.stem.lower()).strip("-")
    return (name or "photo") + ".jpg"


def taken_date(image):
    try:
        raw = image.getexif().get_ifd(0x8769).get(36867) or image.getexif().get(306)
    except Exception:
        raw = None
    match = re.match(r"(\d{4}):(\d{2}):(\d{2})", str(raw or ""))
    return "-".join(match.groups()) if match else ""


def save(image, path, edge, quality):
    copy = image.copy()
    if edge:
        copy.thumbnail((edge, edge), Image.LANCZOS)
    path.parent.mkdir(parents=True, exist_ok=True)
    options = {"quality": quality, "optimize": True, "progressive": True}
    profile = image.info.get("icc_profile")
    if profile:
        options["icc_profile"] = profile   # keep colours right; this is not location data
    copy.save(path, "JPEG", **options)     # no exif argument, so no camera metadata is written


def collect(arguments):
    files = []
    for argument in arguments:
        path = Path(argument).expanduser()
        if path.is_dir():
            files += sorted(p for p in path.iterdir() if p.suffix.lower() in EXTENSIONS)
        elif path.suffix.lower() in EXTENSIONS and path.is_file():
            files.append(path)
        else:
            print(f"  skipped (not an image I can read): {path}")
    return files


def main():
    arguments = [a for a in sys.argv[1:] if not a.startswith("--")]
    write_full = "--no-full" not in sys.argv
    if not arguments:
        sys.exit(__doc__)

    existing = DATA.read_text(encoding="utf-8") if DATA.exists() else ""
    listed = set(re.findall(r"^- file:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", existing, re.M))
    new_entries = []

    for source in collect(arguments):
        name = slug(source)
        try:
            original = Image.open(source)
            taken = taken_date(original)
            image = ImageOps.exif_transpose(original).convert("RGB")
        except Exception as error:
            print(f"  skipped {source.name}: {error}")
            continue

        width, height = image.size
        has_full = write_full and max(width, height) > LARGE_EDGE * 1.2
        targets = [(OUT / "thumb" / name, THUMB_EDGE, 82), (OUT / "large" / name, LARGE_EDGE, 86)]
        if has_full:
            targets.append((OUT / "full" / name, None, 95))
        made = 0
        for path, edge, quality in targets:
            if not path.exists():
                save(image, path, edge, quality)
                made += 1

        if name in listed:
            print(f"  {source.name}: already listed ({made} image file(s) written)")
            continue
        listed.add(name)
        lines = [f"- file: {name}", f"  width: {width}", f"  height: {height}"]
        if has_full:
            lines.append("  full: true")
        if taken:
            lines.append(f'  taken: "{taken}"')
        lines += ['  location: ""', '  caption: ""']
        new_entries.append((taken, name, "\n".join(lines)))
        print(f"  {source.name} -> {name}  ({width}x{height})")

    if new_entries:
        # newest first; photos without a camera date go last, by name
        new_entries.sort(key=lambda e: e[1])
        new_entries.sort(key=lambda e: e[0], reverse=True)
        block = "\n\n".join(entry for _, _, entry in new_entries) + "\n"
        body = existing[len(HEADER):] if existing.startswith(HEADER) else existing
        DATA.parent.mkdir(parents=True, exist_ok=True)
        DATA.write_text(HEADER + "\n" + block + ("\n" + body.lstrip("\n") if body.strip() else ""), encoding="utf-8")
        print(f"\nAdded {len(new_entries)} photo(s) to {DATA.relative_to(ROOT)}. Fill in location and caption there.")
    else:
        print("\nNo new photos to add.")


if __name__ == "__main__":
    main()
