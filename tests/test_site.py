"""Local smoke checks for the published static pages; no network required."""

from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("index.html", "donna/index.html", "donna/privacy.html")


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.links, self.declarations = set(), [], []
        self.title, self.in_title = [], False
        self.anchors = set()

    @classmethod
    def read(cls, path):
        page = cls()
        page.feed(path.read_text(encoding="utf-8"))
        page.close()
        return page

    def handle_decl(self, value):
        self.declarations.append(value.lower())

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.in_title = self.in_title or tag == "title"
        self.links.extend(value for key, value in attrs if key in {"href", "src"} and value)
        self.anchors.update(
            value for key, value in attrs if value and (key == "id" or (tag == "a" and key == "name"))
        )

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)


class StaticSiteTests(unittest.TestCase):
    def assert_local_link(self, root, path, link, pages):
        url = urlsplit(link)
        if url.scheme or url.netloc:
            return
        local = unquote(url.path)
        if local.startswith("/"):
            target = root / local.lstrip("/")
        else:
            target = path.parent / local if local else path
        target = target.resolve()
        if target.is_dir():
            target = (target / "index.html").resolve()
        self.assertTrue(target.is_relative_to(root), f"Link leaves the published site: {link}")
        source = path.relative_to(root)
        self.assertTrue(target.is_file(), f"Missing local link: {source} -> {link}")
        if url.fragment and target.suffix.lower() in {".html", ".htm"}:
            if target not in pages:
                pages[target] = Page.read(target)
            self.assertIn(unquote(url.fragment), pages[target].anchors,
                          f"Missing local anchor: {source} -> {link}")

    def test_landing_and_donna_pages_have_content_and_resolvable_local_links(self):
        pages = {}
        for name in PAGES:
            with self.subTest(page=name):
                path = ROOT / name
                page = pages.get(path) or Page.read(path)
                pages[path] = page
                self.assertIn("doctype html", page.declarations)
                self.assertTrue({"html", "head", "title", "body"} <= page.tags)
                self.assertTrue("".join(page.title).strip(), "Page needs a title")
                for link in page.links:
                    self.assert_local_link(ROOT, path, link, pages)

    def test_local_fragments_must_match_a_published_anchor(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            path = root / "index.html"
            path.write_text('<section id="súkromie"></section>', encoding="utf-8")
            pages = {}
            self.assert_local_link(root, path, "/#s%C3%BAkromie", pages)
            with self.assertRaisesRegex(AssertionError, "Missing local anchor"):
                self.assert_local_link(root, path, "#old-anchor", pages)


if __name__ == "__main__":
    unittest.main()
