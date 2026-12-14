from google_ads_transparency_mcp.scraper import GoogleAdsTransparency

parse = GoogleAdsTransparency._parse_preview_body


def test_text_ad_copy_from_renderer_body():
    body = (
        "<c-wiz jsrenderer\\x3d\\x22hCjESd\\x22 data-p\\x3d\\x22%.@.[1,[\\x26quot;Nike Sportswear"
        " dla mężczyzn\\x26quot;,\\x26quot;Odkryj {Keyword} online na Nike.com \\x26amp; more"
        "\\x26quot;,\\x26quot;nike.com\\x26quot;,null,[[\\x26quot;Nike\\x26quot;]]]\\x22>"
    )
    assert parse(body) == {
        "headline": "Nike Sportswear dla mężczyzn",
        "description": "Odkryj {Keyword} online na Nike.com & more",
        "destination_url": "nike.com",
    }


def test_video_renderer_body_still_parses():
    body = "var t = {'video_id': 'abc123', 'headline': 'Just Do It', 'button_label': 'Shop'};"
    out = parse(body)
    assert out["video_id"] == "abc123"
    assert out["video_url"] == "https://www.youtube.com/watch?v=abc123"
    assert out["headline"] == "Just Do It" and out["button_label"] == "Shop"


def test_unrelated_body_parses_to_nothing():
    assert parse("<html>nothing to see</html>") == {}


def test_vast_video_body_yields_mp4_and_click_through():
    body = (
        '<VAST><Ad><InLine><Creatives><Creative><Linear><VideoClicks>'
        '<ClickThrough id="x"><![CDATA[https://example.com/landing?utm=1]]></ClickThrough>'
        '</VideoClicks><MediaFiles>'
        '<MediaFile type="application/x-mpegurl"><![CDATA[https://gcdn.2mdn.net/hls]]></MediaFile>'
        '<MediaFile delivery="progressive" type="video/mp4" bitrate="563">'
        '<![CDATA[https://gcdn.2mdn.net/videoplayback?id=1&itag=18]]></MediaFile>'
        '</MediaFiles></Linear></Creative></Creatives></InLine></Ad></VAST>'
    )
    assert parse(body) == {
        "video_url": "https://gcdn.2mdn.net/videoplayback?id=1&itag=18",
        "destination_url": "https://example.com/landing?utm=1",
    }
