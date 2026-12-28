import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import download_images as app

PAGE = """
<img src="/shoe_1.jpg"><img src="shoe_2.jpg"><img src="/shoe_1.jpg">
<img src="data:image/gif;base64,AAAA" data-src="/hat.jpg">
<img src="/missing.png"><img src="/page.jpg"><img alt="no source">
"""
FILES = {
    "/": ("text/html", PAGE.encode()),
    "/shoe_1.jpg": ("image/jpeg", b"one"),
    "/shoe_2.jpg": ("image/jpeg", b"two"),
    "/hat.jpg": ("image/webp", b"hat"),
    "/page.jpg": ("text/html", b"not an image"),
}


@pytest.fixture
def site():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            content_type, body = FILES.get(self.path, (None, b""))
            self.send_response(200 if content_type else 404)
            self.send_header("Content-Type", content_type or "text/plain")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    server.server_close()


def saved_files(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def test_downloads_images_and_reports_failures(site, tmp_path):
    assert app.download_page(site, tmp_path, delay=0) == (3, 2)
    assert saved_files(tmp_path) == ["hat.webp", "shoe_1.jpg", "shoe_2.jpg"]


def test_organize_groups_similar_names(site, tmp_path):
    app.download_page(site, tmp_path, organize=True, delay=0)
    assert saved_files(tmp_path) == ["hat.webp", "shoe/shoe_1.jpg", "shoe/shoe_2.jpg"]


def test_second_run_does_not_overwrite(site, tmp_path):
    (tmp_path / "shoe_1.jpg").write_text("mine")
    app.download_page(site, tmp_path, delay=0)
    assert (tmp_path / "shoe_1.jpg").read_text() == "mine"
    assert (tmp_path / "shoe_1_1.jpg").read_bytes() == b"one"


def test_relative_urls_use_the_base_tag():
    html = '<base href="https://cdn.test/a/"><img src="b.png">'
    assert app.find_images(html, "https://site.test/")[0].url == "https://cdn.test/a/b.png"


@pytest.mark.parametrize(
    "url, description, expected",
    [
        ("https://x.test/red%20shoe.png?v=2", "", "red_shoe"),
        ("https://x.test/image.jpg", "Red shoe!", "Red_shoe"),
        ("https://x.test/", "", "image"),
        ("https://x.test/12345678-1234-1234-1234-1234567890ab/f.jpg", "Hat", "Hat_567890ab"),
        ("https://x.test/..%2F..%2Fetc.png", "", "etc"),
    ],
)
def test_names(url, description, expected):
    assert app.name_image(url, description) == expected


def test_unreachable_page_exits_with_an_error(tmp_path):
    assert app.main(["http://127.0.0.1:9/", "-o", str(tmp_path)]) == 1
