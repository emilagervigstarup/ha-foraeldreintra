import asyncio
from unittest.mock import AsyncMock, call

import pytest

from custom_components.foraeldreintra.api import Child, ForaldreIntraClient, ForaldreIntraError
from custom_components.foraeldreintra.api_parser import _parse_noticeboard


POST = """
<article class="sk-news-item" data-feed-item-type="1" data-feed-item-id="12">
  <div class="sk-news-item-header">
    <span class="sk-news-item-author">Skolens kontor</span>
    <span class="sk-news-item-timestamp">1. december</span>
  </div>
  <div class="sk-news-item-body">
    <div class="sk-news-item-content">
      <div class="sk-user-input"><p>Husk <b>madpakken</b> på fredag.</p></div>
      <button class="sk-tb-toggler">Vis mere</button>
    </div>
    <div class="sk-news-item-comments">Kommentarer</div>
  </div>
</article>
"""
BOARD = f'<div class="sk-news-container">{POST}</div>'


def test_posts_are_read_as_text_from_the_board():
    unrelated = POST.replace('data-feed-item-id="12"', 'data-feed-item-id="78"')
    assert _parse_noticeboard(BOARD + unrelated) == [{
        "id": "1:12",
        "author": "Skolens kontor",
        "published": "1. december",
        "text": "Husk madpakken på fredag.",
    }]


def test_empty_board_and_login_page_have_different_results():
    assert _parse_noticeboard('<div class="sk-news-container"></div>') == []
    assert _parse_noticeboard('<form action="/Account/IdpLogin"></form>') is None
    assert _parse_noticeboard('<div class="sk-news-container"><div class="sk-news-item"></div></div>') is None


def test_shared_posts_are_deduplicated_but_different_feed_types_are_distinct():
    client = ForaldreIntraClient(AsyncMock(), "user", "password", "https://example.test/")
    another_type = POST.replace('data-feed-item-type="1"', 'data-feed-item-type="2"')
    client._get_text = AsyncMock(side_effect=[BOARD, BOARD.replace(POST, POST + another_type)])
    children = [Child("1", "M%C3%B8n"), Child("2", "Andet")]

    posts = asyncio.run(client.get_noticeboard_for_children(children))

    assert client._get_text.await_args_list == [
        call("https://example.test/parent/1/M%C3%B8n/Index"),
        call("https://example.test/parent/2/Andet/Index"),
    ]
    assert [post["id"] for post in posts] == ["1:12", "2:12"]
    assert posts[0]["children"] == ["Møn", "Andet"]
    assert posts[1]["children"] == ["Andet"]


def test_unrecognized_page_is_reported_as_unavailable():
    client = ForaldreIntraClient(AsyncMock(), "user", "password", "https://example.test/")
    client._get_text = AsyncMock(return_value="<form></form>")

    with pytest.raises(ForaldreIntraError, match="Opslagstavlen"):
        asyncio.run(client.get_noticeboard_for_children([Child("1", "Barn")]))
