"""Static game and portfolio URLs must survive every blog rebuild."""
import datetime
import os
import sys
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from blog import config, sitemap  # noqa: E402

NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9",
      "i": "http://www.google.com/schemas/sitemap-image/1.1"}


class TestSitemap(unittest.TestCase):
    def test_only_real_article_images_are_attached_to_their_pages(self):
        base = "https://example.test/"
        posts = [SimpleNamespace(url="/blog/" + kind + "/", updated=datetime.date(2026, 8, 8),
                                 cover=SimpleNamespace(kind=kind, src="assets/a&b.png"))
                 for kind in ("image", "code")]
        root = ET.fromstring(sitemap.build_sitemap(posts, base, config.PORTFOLIO_LASTMOD))
        images = {el.findtext("s:loc", "", NS): el.findtext("i:image/i:loc", "", NS)
                  for el in root.findall("s:url", NS)}
        self.assertEqual(images[base], base + "assets/portrait/portrait-source.webp")
        self.assertEqual(images[base + "blog/image/"], base + "blog/assets/media/a&b.png")
        self.assertEqual(images[base + "blog/code/"], "")

    def test_game_is_an_independent_canonical_document(self):
        base = "https://example.test/portfolio/"
        src = sitemap.build_sitemap([], base, config.PORTFOLIO_LASTMOD)
        rows = ET.fromstring(src).findall("s:url", NS)
        urls = [row.findtext("s:loc", "", NS) for row in rows]
        self.assertCountEqual(urls, [base, base + "blog/", base + "rivet/"])
        game = rows[urls.index(base + "rivet/")]
        self.assertEqual(game.findtext("s:lastmod", "", NS), config.GAME_LASTMOD.isoformat())
        self.assertEqual(game.findtext("i:image/i:loc", "", NS), base + "rivet/postcard.jpg")
        self.assertEqual(src, sitemap.build_sitemap([], base.rstrip("/"), config.PORTFOLIO_LASTMOD))

    def test_new_post_does_not_redate_the_game(self):
        newest = datetime.date(2030, 3, 5)
        posts = [SimpleNamespace(url="/blog/new/", updated=newest)]
        root = ET.fromstring(sitemap.build_sitemap(posts, config.DEFAULT_BASE_URL, config.PORTFOLIO_LASTMOD))
        pages = {el.findtext("s:loc", "", NS): el.findtext("s:lastmod", "", NS)
                 for el in root.findall("s:url", NS)}
        for path in ["", "blog/", "blog/new/"]:
            self.assertEqual(pages[config.DEFAULT_BASE_URL + path], newest.isoformat())
        self.assertEqual(pages[config.DEFAULT_BASE_URL + "rivet/"], config.GAME_LASTMOD.isoformat())
