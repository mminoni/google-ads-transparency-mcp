from unittest import mock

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


def test_text_ad_copy_from_af_data_service_requests():
    # Real Creatify text ad (2026-12): the copy sits in AF_dataServiceRequests, ordered
    # headline, display URL, description, with JSON escapes inside the JS string.
    body = (
        r"var AF_dataServiceRequests \x3d {\x27ds:0\x27 : {id:\x27xFkH7c\x27,request:[[{\x22361903925\x22:"
        r"[null,null,null,null,null,null,null,\x22Reels Instagram en 60 s\x22,\x22www.creatify.ai/\x22,"
        r"\x22Créez des Reels Instagram en moins de 60 s depuis l\\u0026#39;URL de votre produit.\x22,null"
    )
    assert parse(body) == {
        "headline": "Reels Instagram en 60 s",
        "description": "Créez des Reels Instagram en moins de 60 s depuis l'URL de votre produit.",
        "destination_url": "www.creatify.ai/",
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


def test_search_ad_overlay_with_only_additional_search_ad_data():
    from google_ads_transparency_mcp.parser import decode_text_ad

    # Real Naranja X search ad (AR, 2026-12): the overlay carries no headline/description
    # pairs, only an additionalSearchAdData message with the copy nested inside.
    overlay = (
        "=H4sIAAAAAAAAAEWPsUoDQRgGWcvrPIj1RwoFwdM2YKGoIEFFSHNd-LK3JiuX_dfdPRF730CE2F1hmZfw3kILwf"
        "cQQkhhOcUwzPBPZTusKpusONYjw6Bnp9U5E_Nf1f9RX1vfKtvNejcMdPdEiREdrhlSt3RHr5_Hl6p8GX6o98Xg"
        "JF-o7E1le2cyCV0LLQ7_2gFuOZUI42BqUCfJyyuC3uOhMWhi10YkqSSiloiqWzKCMwlEMog2PBp4rqmBM1PRVg"
        "pczL157loQWiaBYdMs97fpfeE27adCy_yw37uzjk5b1mPrYrKpWS-vAMfBXBkAAQAA"
    )
    url = f"https://displayads-formats.googleusercontent.com/ads/preview/content.js?overlay={overlay}"
    assert decode_text_ad(url) == {
        "headline": "Cobrá con Naranja X - Pagos en el acto",
        "description": (
            "La app que usás todos los días ahora te sirve para tu negocio. Empezá a cobrar con NX"
        ),
        "destination_url": "app.naranjax.com/",
    }


def test_video_videoId_is_the_youtube_id():
    body = (
        r"\x27headline\x27: \x27La mejor velocidad\x27,"
        r"\x27video_videoId\x27: \x27qUY_kjOjMDg\x27,"
    )
    assets = parse(body)
    assert assets["video_url"] == "https://www.youtube.com/watch?v=qUY_kjOjMDg"
    assert assets["headline"] == "La mejor velocidad"


def test_video_id_from_the_youtube_thumbnail_when_unnamed():
    # Real Epic Games video (2026-12): no videoId key, only the poster at i.ytimg.com/vi/<id>/.
    body = r"background-image:url(\x27https://i.ytimg.com/vi/R8_r8y9aMs8/hqdefault.jpg\x27)"
    assert parse(body)["video_url"] == "https://www.youtube.com/watch?v=R8_r8y9aMs8"


def test_catalog_renderer_yields_product_image_and_name():
    # Real Razer catalog ad (2026-12, itemIds= preview): photo as a CSS background, then the logo.
    body = (
        r".ns-kybme-e-5{background:no-repeat center;background-image:url(https://encrypted-tbn2.gstatic.com"
        r"/images?q=tbn:ANd9GcT_WdLPEst);}.ns-kybme-e-17{background-image:url(https://encrypted-tbn1.gstatic.com"
        r"/images?q=tbn:ANd9GcRClEeC);}"
        r'<div class="ns-kybme-e-11 product-name ellipsis"><span class="ns-kybme-e-12" dir="auto">'
        r"Razer<br>Huntsman<br>V3 Pro…</span></div>"
    )
    assert parse(body) == {
        "image_url": "https://encrypted-tbn2.gstatic.com/images?q=tbn:ANd9GcT_WdLPEst",
        "headline": "Razer Huntsman V3 Pro…",
    }


def test_shopping_renderer_yields_the_product_photo():
    # Real Easy shopping ad (2026-12): the photo is an <img>; the escaped copy in the data comes first.
    body = (
        r'"https://encrypted-tbn1.gstatic.com/shopping?q\\u003dtbn:ANd9GcTLux&quot;'
        r'<div class="P8tFFc"><img class="u07Ndb" src="https://encrypted-tbn1.gstatic.com/shopping?q=tbn:ANd9GcTLux" alt=""/>'
    )
    assert parse(body) == {"image_url": "https://encrypted-tbn1.gstatic.com/shopping?q=tbn:ANd9GcTLux"}


def test_shopping_photo_only_in_the_escaped_data():
    # Real Mercado Libre shopping ad (2026-12): no <img>, the photo only in the JSON data.
    body = r'[\\u0022https://encrypted-tbn0.gstatic.com/shopping?q\\u003dtbn:ANd9GcRdzJ0\\u0022]'
    assert parse(body) == {"image_url": "https://encrypted-tbn0.gstatic.com/shopping?q=tbn:ANd9GcRdzJ0"}


def test_previews_go_through_the_preview_session():
    class Session:
        def __init__(self, body: str = ""):
            self.body, self.urls = body, []

        def get(self, url: str, timeout: float):
            self.urls.append(url)
            return type("Resp", (), {"text": self.body})()

    c = GoogleAdsTransparency.__new__(GoogleAdsTransparency)
    c.session = Session()
    c.preview_session = Session("var t = {'headline': 'Hola'};")
    link = "https://displayads-formats.googleusercontent.com/ads/preview/content.js?x=1"
    assert c.preview_content(link, "text") == ("text", {"preview_url": link, "headline": "Hola"})
    assert c.preview_session.urls == [link] and c.session.urls == []


def test_a_previews_only_client_never_opens_the_transparency_center():
    session = mock.Mock()
    session.get.return_value.text = r"\x27video_videoId\x27: \x27qUY_kjOjMDg\x27,"
    client = GoogleAdsTransparency.for_previews(session)
    fmt, content = client.preview_content("https://x/ads/preview/content.js?a=1", "video")
    assert (fmt, content["video_url"]) == ("video", "https://www.youtube.com/watch?v=qUY_kjOjMDg")
    session.post.assert_not_called()
