#!/usr/bin/env python3
"""Generate static Open Graph landing pages for song links on GitHub Pages."""

import ast
import base64
import html
import json
import re
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urljoin


ROOT = Path(__file__).resolve().parents[1]
SITE_URL = "https://armxnworldwide-hub.github.io/FalconX/"
FALLBACK_POSTER = "images/falconn.jpeg"
FNV_OFFSET_BASIS = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
UINT64_MASK = 0xFFFFFFFFFFFFFFFF

JS_STRING = r'"(?:\\.|[^"\\])*"'
SONG_PATTERN = re.compile(
    r"\{\s*title:\s*(?P<title>" + JS_STRING + r")\s*,\s*file:\s*(?P<file>" + JS_STRING
    + r")\s*,(?P<fields>[^{}]*?)\}",
    re.DOTALL,
)
POSTER_PATTERN = re.compile(r"\bposter\s*:\s*(" + JS_STRING + r")")


def decode_js_string(value):
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return ast.literal_eval(value)


def song_slug(file_id):
    value = FNV_OFFSET_BASIS
    for byte in file_id.replace("\\", "/").encode("utf-8"):
        value = ((value ^ byte) * FNV_PRIME) & UINT64_MASK
    return f"{value:016x}"


def encode_path(path):
    return quote(path.replace("\\", "/"), safe="/")


def share_page(song, slug):
    title = song["title"]
    artist = song["artist"]
    display_title = f"{title} — {artist}"
    description = f"Listen to {title} by {artist} on FalconX."
    image_url = urljoin(SITE_URL, encode_path(song["poster"]))
    page_url = urljoin(SITE_URL, f"share/songs/{slug}.html")
    payload = json.dumps(
        {"v": 1, "f": song["file"]},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    encoded_payload = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    app_url = f"{urljoin(SITE_URL, 'index.html')}#shareSong={encoded_payload}"

    return f"""<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{html.escape(display_title)} | FalconX</title>
    <meta name="description" content="{html.escape(description, quote=True)}">
    <link rel="canonical" href="{html.escape(page_url, quote=True)}">
    <meta property="og:type" content="music.song">
    <meta property="og:site_name" content="FalconX">
    <meta property="og:title" content="{html.escape(display_title, quote=True)}">
    <meta property="og:description" content="{html.escape(description, quote=True)}">
    <meta property="og:url" content="{html.escape(page_url, quote=True)}">
    <meta property="og:image" content="{html.escape(image_url, quote=True)}">
    <meta property="og:image:secure_url" content="{html.escape(image_url, quote=True)}">
    <meta property="og:image:alt" content="{html.escape(display_title, quote=True)}">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{html.escape(display_title, quote=True)}">
    <meta name="twitter:description" content="{html.escape(description, quote=True)}">
    <meta name="twitter:image" content="{html.escape(image_url, quote=True)}">
    <style>
        body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px;
            box-sizing: border-box; color: #fff; background: #0a0a0a; font: 16px system-ui, sans-serif; }}
        main {{ width: min(100%, 420px); text-align: center; }}
        img {{ width: min(72vw, 280px); aspect-ratio: 1; object-fit: cover; border-radius: 20px; }}
        h1 {{ margin: 20px 0 6px; font-size: 1.5rem; }}
        p {{ color: #b3b3b3; }}
        a {{ display: inline-block; margin-top: 16px; padding: 12px 20px; border-radius: 999px;
            color: #17130b; background: #d7b765; font-weight: 800; text-decoration: none; }}
    </style>
</head>
<body>
    <main>
        <img src="{html.escape(image_url, quote=True)}" alt="{html.escape(display_title, quote=True)}">
        <h1>{html.escape(title)}</h1>
        <p>{html.escape(artist)} · FalconX</p>
        <a href="{html.escape(app_url, quote=True)}">Open in FalconX</a>
    </main>
    <script>window.location.replace({json.dumps(app_url)});</script>
</body>
</html>
"""


def load_songs():
    source = (ROOT / "index.html").read_text(encoding="utf-8-sig")
    catalog_start = source.find("const artists = {")
    catalog_end = source.find("function getSongFolderArtistName", catalog_start)
    if catalog_start < 0 or catalog_end < 0:
        raise RuntimeError("Could not locate the artist catalog in index.html.")

    catalog = source[catalog_start:catalog_end]
    songs = []
    seen_files = set()
    parsed_entries = 0
    for match in SONG_PATTERN.finditer(catalog):
        parsed_entries += 1
        title = decode_js_string(match.group("title")).strip()
        file_id = decode_js_string(match.group("file")).replace("\\", "/").strip()
        parts = PurePosixPath(file_id).parts
        if not title or len(parts) < 2 or any(part in {"", ".", ".."} for part in parts):
            raise RuntimeError(f"Invalid song entry in artist catalog: {file_id!r}")
        if file_id in seen_files:
            continue
        seen_files.add(file_id)

        poster_match = POSTER_PATTERN.search(match.group("fields"))
        poster = decode_js_string(poster_match.group(1)).replace("\\", "/") if poster_match else FALLBACK_POSTER
        poster_path = ROOT.joinpath(*PurePosixPath(poster).parts)
        if not poster_path.is_file():
            poster = FALLBACK_POSTER

        songs.append({
            "title": title,
            "file": file_id,
            "artist": parts[0].strip(),
            "poster": poster,
        })

    catalog_file_count = len(re.findall(r"\bfile\s*:\s*" + JS_STRING, catalog))
    if not songs or parsed_entries != catalog_file_count:
        raise RuntimeError(
            f"Parsed {parsed_entries} song entries but found {catalog_file_count} file entries in the catalog."
        )
    return songs


def main():
    output_dir = ROOT / "share" / "songs"
    output_dir.mkdir(parents=True, exist_ok=True)
    songs = load_songs()
    slugs = set()
    for song in songs:
        slug = song_slug(song["file"])
        if slug in slugs:
            raise RuntimeError(f"Song share slug collision for {song['file']!r}.")
        slugs.add(slug)
        (output_dir / f"{slug}.html").write_text(share_page(song, slug), encoding="utf-8")

    print(f"Generated {len(songs)} song share preview pages in {output_dir.relative_to(ROOT)}.")


if __name__ == "__main__":
    main()
