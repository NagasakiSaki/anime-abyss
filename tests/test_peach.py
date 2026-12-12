"""Cover shelf regressions using the synthetic, offline fixtures."""
from html.parser import HTMLParser

from abyss import db
from abyss.models import Anime


class PreviewParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.previews = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "button" and "data-synopsis" in attributes:
            self.previews.append(attributes)


def test_small_shelf_links_work_without_webgl_or_scripts(client):
    home = client.get("/").text
    assert 'class="poster-grid reel-posters"' in home
    assert 'href="/anime/1001"' in home
    assert 'class="reel-toggle" hidden' in home
    assert 'id="sea-bubbles"' in home
    assert '/js/bubbles.js' in home
    detail = client.get("/anime/1001").text
    assert 'data-detail-cover="1001"' in detail
    assert '/js/bubbles.js' not in detail


def test_preview_is_bounded_plain_text_and_cannot_add_attributes(seeded_app, client):
    with seeded_app.app_context():
        anime = db.session.get(Anime, 1001)
        anime.summary = '<b>测试</b>" autofocus onfocus="alert(1)' + "星" * 250
        db.session.commit()
    for route in ("/", "/discover"):
        page = client.get(route).text
        parser = PreviewParser()
        parser.feed(page)
        preview = next(p for p in parser.previews if "模拟星际牛仔" in p["aria-label"])
        assert "onfocus" not in preview and "autofocus" not in preview
        assert preview["data-synopsis"].startswith('测试"')
        assert len(preview["data-synopsis"]) <= 160
        assert "preview-sheet" in page
