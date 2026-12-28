#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["requests", "pillow"]
# ///
"""Avatars and pictures from the forum, made small and kept in data/media/.

Run it to look at the pictures of a post before choosing them: media.py <run.json> <post id> ..."""
import hashlib
import io
import json
import sys
from pathlib import Path

import requests
from PIL import Image, ImageOps

AVATAR = 88  # shown at 44, twice that for sharp screens
PICTURE = 900
MAX_BYTES = 20_000_000


def download(url):
    with requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=25, stream=True) as response:
        response.raise_for_status()
        content = b""
        for chunk in response.iter_content(65536):
            content += chunk
            if len(content) > MAX_BYTES:
                raise ValueError("too large")
        return content


def saved(url, kind, folder, get=download):
    """The small copy of an avatar or a picture, or None if it can't be read. Each one is downloaded once."""
    path = folder / (hashlib.sha1(f"{kind} {url}".encode()).hexdigest()[:16] + ".webp")
    if not path.exists():
        try:
            image = ImageOps.exif_transpose(Image.open(io.BytesIO(get(url)))).convert("RGBA")
            if kind == "avatar":
                image = ImageOps.fit(image, (AVATAR, AVATAR))
            else:
                image.thumbnail((PICTURE, PICTURE))
            small = io.BytesIO()
            image.save(small, "WEBP", quality=78)
        except Exception as error:  # Strangers post these files, and any of them can be broken.
            print(f"Not shown: {url} ({error!r})", file=sys.stderr)
            return None
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(small.getvalue())
    return path


def main():
    if len(sys.argv) < 3:
        sys.exit("Usage: media.py <run.json> <post id> ...")
    run_path = Path(sys.argv[1])
    posts = {p["id"]: p for t in json.loads(run_path.read_text("utf8"))["themes"] for p in t["posts"]}
    for post_id in map(int, sys.argv[2:]):
        for n, url in enumerate(posts[post_id].get("images", [])):
            print(post_id, n, saved(url, "picture", run_path.parent.parent / "media") or "can't be read")


if __name__ == "__main__":
    main()
