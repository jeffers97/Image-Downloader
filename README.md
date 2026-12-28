# Image Downloader

A command-line tool that downloads the images on a web page.

- Finds lazy-loaded images as well as ordinary ones
- Saves each file with the extension that matches its real format
- Can sort images with similar names into subfolders
- Never overwrites a file you already have
- Pauses between downloads to go easy on the server

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

## Usage

```bash
# Save to downloaded_images/
python3 download_images.py https://example.com

# Choose the folder, and group similar images
python3 download_images.py https://example.com --output photos --organize
```

It reads the page's HTML, so it won't see images that are added later by JavaScript or set as CSS backgrounds.

Only download images you have permission to use, and follow the site's terms.

## Tests

```bash
python3 -m pip install pytest
python3 -m pytest
```
