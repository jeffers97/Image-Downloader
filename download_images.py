"""Download the images on a web page."""

from __future__ import annotations

import argparse
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; image-downloader)"}
TIMEOUT = 20
# Lazy-loading pages put the real address in a data attribute.
SOURCE_ATTRIBUTES = ("data-src", "data-original", "src")
EXTENSIONS = {
    "image/avif": ".avif",
    "image/bmp": ".bmp",
    "image/gif": ".gif",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/svg+xml": ".svg",
    "image/webp": ".webp",
}
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)
GENERIC_NAMES = {"", "image", "img", "picture"}


@dataclass(frozen=True)
class PageImage:
    url: str
    name: str  # file name without an extension


def clean_name(text: str) -> str:
    """Reduce text to a short, safe file name."""
    return re.sub(r"[^\w-]+", "_", text).strip("_")[:80]


def name_image(url: str, description: str) -> str:
    """Name an image from its URL, or its description if the URL is no help."""
    path = unquote(urlparse(url).path)
    name = clean_name(Path(path).stem)
    uuid = UUID.search(path)
    if uuid or name.lower() in GENERIC_NAMES:
        described = clean_name(description)[:40] or "image"
        return f"{described}_{uuid.group()[-8:]}" if uuid else described
    return name


def find_images(html: str, page_url: str) -> list[PageImage]:
    """Return each distinct image on the page, in order."""
    soup = BeautifulSoup(html, "html.parser")
    base = soup.find("base", href=True)
    base_url = urljoin(page_url, base["href"]) if base else page_url

    images: dict[str, PageImage] = {}
    for tag in soup.find_all("img"):
        for attribute in SOURCE_ATTRIBUTES:
            url = urljoin(base_url, (tag.get(attribute) or "").strip())
            if tag.get(attribute) and urlparse(url).scheme in ("http", "https"):
                description = tag.get("alt") or tag.get("title") or ""
                images.setdefault(url, PageImage(url, name_image(url, description)))
                break
    return list(images.values())


def group_name(name: str) -> str:
    """Return the leading word that similar images share, e.g. "shoe" for "shoe_01"."""
    match = re.match(r"[^\W\d_]{2,}", name)
    return match.group().lower() if match else "misc"


def unused_path(folder: Path, name: str, extension: str) -> Path:
    """Return a path in folder that does not exist yet."""
    path = folder / f"{name}{extension}"
    number = 1
    while path.exists():
        path = folder / f"{name}_{number}{extension}"
        number += 1
    return path


def download_image(session: requests.Session, image: PageImage, folder: Path) -> Path:
    """Download one image into folder and return where it was saved."""
    with session.get(image.url, stream=True, timeout=TIMEOUT) as response:
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if not content_type.startswith("image/"):
            raise ValueError(f"not an image ({content_type or 'unknown type'})")

        extension = EXTENSIONS.get(content_type) or Path(urlparse(image.url).path).suffix or ".img"
        folder.mkdir(parents=True, exist_ok=True)
        path = unused_path(folder, image.name, extension)
        try:
            with path.open("wb") as file:
                for chunk in response.iter_content(chunk_size=65536):
                    file.write(chunk)
        except BaseException:
            path.unlink(missing_ok=True)  # don't leave a partial file behind
            raise
    return path


def download_page(url: str, output: Path, organize: bool = False, delay: float = 0.5) -> tuple[int, int]:
    """Download every image on a page. Return (saved, failed)."""
    saved = failed = 0
    with requests.Session() as session:
        session.headers.update(HEADERS)
        response = session.get(url, timeout=TIMEOUT)
        response.raise_for_status()
        images = find_images(response.text, response.url)
        print(f"Found {len(images)} images")

        groups = Counter(group_name(image.name) for image in images)
        for index, image in enumerate(images):
            if index:
                time.sleep(delay)  # be polite to the server
            group = group_name(image.name)
            folder = output / group if organize and groups[group] > 1 else output
            try:
                path = download_image(session, image, folder)
            except (requests.RequestException, OSError, ValueError) as error:
                print(f"Failed {image.url}: {error}", file=sys.stderr)
                failed += 1
            else:
                print(f"Saved {path}")
                saved += 1
    return saved, failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="web page to download images from")
    parser.add_argument("-o", "--output", type=Path, default=Path("downloaded_images"), help="output folder (default: downloaded_images)")
    parser.add_argument("--organize", action="store_true", help="put images with similar names in subfolders")
    args = parser.parse_args(argv)

    url = args.url if re.match(r"https?://", args.url, re.IGNORECASE) else f"https://{args.url}"
    try:
        saved, failed = download_page(url, args.output, args.organize)
    except requests.RequestException as error:
        print(f"Could not open the page: {error}", file=sys.stderr)
        return 1
    print(f"Done: {saved} saved, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
