"""compare_advertisers and summarize_advertiser against a stubbed client. No network."""

import os

import pytest

from google_ads_transparency_mcp.scraper import (
    AdsTransparencyBlocked,
    AdsTransparencyError,
    GoogleAdsTransparency,
)


def _client(lookup):
    """A GoogleAdsTransparency whose domain search is a dict lookup."""
    c = GoogleAdsTransparency.__new__(GoogleAdsTransparency)
    c._region = "anywhere"

    def search(domain):
        hit = lookup[domain]
        if isinstance(hit, Exception):
            raise hit
        return hit

    c.search_advertiser_by_domain = search
    return c


def test_compare_rows_in_input_order_with_statuses():
    c = _client({
        "nike.com": {"advertiser_id": "AR1", "name": "Nike Retail BV", "ad_count": 100000},
        "example.com": None,
        "github.com": {"advertiser_id": "AR2", "name": "Microsoft Corporation", "ad_count": 80000},
        "broken.io": AdsTransparencyError("unparseable body"),
    })
    rows = c.compare_advertisers(["https://www.nike.com/", "example.com", "github.com",
                                  "nike.com", "broken.io"])
    assert [r["domain"] for r in rows] == ["nike.com", "example.com", "github.com", "broken.io"]
    assert rows[0]["status"] == "ok" and rows[0]["ad_count"] == 100000
    assert rows[0]["parent_entity"] is False
    assert rows[1] == {
        "domain": "example.com", "status": "absent", "ad_count": 0,
        "note": "no Google advertiser is registered for this domain",
    }
    assert rows[2]["parent_entity"] is True and "Do not cite" in rows[2]["note"]
    assert rows[3]["status"] == "error" and "unparseable" in rows[3]["note"]


def test_compare_stops_requesting_once_every_route_is_blocked():
    calls = []
    c = _client({})

    def search(domain):
        calls.append(domain)
        raise AdsTransparencyBlocked("blocked everywhere")

    c.search_advertiser_by_domain = search
    rows = c.compare_advertisers(["a.com", "b.com", "c.com"])
    assert calls == ["a.com"]
    assert [r["status"] for r in rows] == ["blocked"] * 3
    assert rows[1]["note"].startswith("skipped")


def test_compare_uses_company_names_for_parent_check():
    c = _client({"gh.io": {"advertiser_id": "AR3", "name": "GitHub, Inc.", "ad_count": 5}})
    assert c.compare_advertisers(["gh.io"])[0]["parent_entity"] is True
    assert c.compare_advertisers(["gh.io"], {"gh.io": "GitHub"})[0]["parent_entity"] is False


def test_summarize_advertiser_absent():
    c = _client({"nothing.com": None})
    c.search_suggestions = lambda q: []
    out = c.summarize_advertiser("nothing.com", sample=5)
    assert out["status"] == "absent" and out["query"] == "nothing.com"


def test_summarize_advertiser_aggregates_sample():
    c = _client({"nike.com": {"advertiser_id": "AR1", "name": "Nike Retail BV", "ad_count": 9}})
    c.get_creative_ids = lambda aid, n: ["CR1", "CR2"][:n]
    c.get_ad_detail = lambda aid, cid: {
        "advertiser_id": aid, "creative_id": cid, "format": "text", "last_shown": "2026-09-01",
        "content": {"headline": f"H {cid}", "destination_url": "nike.com/x"},
    }
    out = c.summarize_advertiser("nike.com", sample=2)
    assert out["status"] == "ok" and out["active_ads"] == 9
    assert out["sample"]["sampled"] == 2 and out["sample"]["by_format"] == {"text": 2}
    assert out["sample"]["headlines"] == ["H CR1", "H CR2"]


def test_resolve_advertiser_passes_ids_through():
    c = _client({})
    assert c.resolve_advertiser("AR18378488041124659201") == {
        "advertiser_id": "AR18378488041124659201", "name": "", "ad_count": 0,
    }
    assert c.resolve_advertiser("   ") is None


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ADS_LIVE"), reason="set ADS_LIVE=1 to hit Google")
def test_live_compare_and_summary():
    c = GoogleAdsTransparency()
    rows = c.compare_advertisers(["nike.com", "example.com"])
    assert rows[0]["status"] in ("ok", "blocked")
    out = c.summarize_advertiser("nike.com", sample=3)
    assert out["status"] in ("ok", "absent")


def test_ad_detail_names_the_regions_it_ran_in():
    c = GoogleAdsTransparency.__new__(GoogleAdsTransparency)
    c._rpc = lambda path, body, authuser="": {"1": {
        "8": 2,
        "4": {"1": "1797280350"},
        "5": [{"3": {"2": '<img src="https://tpc.googlesyndication.com/simgad/1">'}}],
        "17": [{"1": 2032, "5": 20261214}, {"1": 2076}, {"1": 999999}],
    }}
    detail = c.get_ad_detail("AR1", "CR1")
    assert detail["regions"] == ["AR", "BR"]
    assert detail["content"]["image_url"] == "https://tpc.googlesyndication.com/simgad/1"


def test_active_only_stops_paging_at_the_first_inactive_creative():
    import time as _time

    now = int(_time.time())
    pages = [
        {"1": [{"2": "CR1", "7": {"1": str(now)}}, {"2": "CR2", "7": {"1": str(now - 9 * 86400)}}],
         "2": "next"},
        {"1": [{"2": "CR3", "7": {"1": str(now)}}], "2": "more"},
    ]
    calls = []
    c = GoogleAdsTransparency.__new__(GoogleAdsTransparency)
    c._use_region = False
    c._rpc = lambda path, body: calls.append(body) or pages[len(calls) - 1]
    rows = c.search_creatives("AR1", 10, active_only=True)
    assert [r["creative_id"] for r in rows] == ["CR1"]
    assert len(calls) == 1


def test_max_retries_one_gives_up_at_the_first_block():
    class Blocked:
        status_code = 429
        url = "https://adstransparency.google.com/anji/_/rpc/SearchService/SearchSuggestions"
        history = []
        headers = {}
        text = ""

    posts = []
    c = GoogleAdsTransparency.__new__(GoogleAdsTransparency)
    c._routes, c._route_idx = [("direct", "")], 0
    c._min_interval, c._max_retries, c._last_request = 0, 1, 0.0
    c._rotate_every, c._session_requests = 0, 0
    c.session = type("S", (), {"post": lambda self, *a, **k: posts.append(1) or Blocked()})()
    with pytest.raises(AdsTransparencyBlocked):
        c.search_suggestions("x")
    assert len(posts) == 1


def test_search_creatives_by_domain_names_each_advertiser_and_preview():
    import time as _time

    now = str(int(_time.time()))
    bodies = []
    c = GoogleAdsTransparency.__new__(GoogleAdsTransparency)
    c._use_region = False
    img = '<img src="https://tpc.googlesyndication.com/archive/simgad/9" height="1">'
    js = "https://displayads-formats.googleusercontent.com/ads/preview/content.js?x=1"
    c._rpc = lambda path, body: bodies.append(body) or {"1": [
        {"1": "AR1", "2": "CR1", "4": 2, "7": {"1": now}, "12": "Fravega SACI",
         "3": {"3": {"2": img}}},
        {"1": "AR2", "2": "CR2", "4": 1, "7": {"1": now}, "12": "Otro", "3": {"1": {"4": js}}},
    ]}
    rows = c.search_creatives(domain="fravega.com", count=2)
    assert bodies[0]["1"] == "fravega.com" and bodies[0]["3"] == {"12": {"1": "fravega.com"}}
    names = [(r["advertiser_id"], r["advertiser_name"]) for r in rows]
    assert names == [("AR1", "Fravega SACI"), ("AR2", "Otro")]
    assert rows[0]["preview"] == "https://tpc.googlesyndication.com/archive/simgad/9"
    assert c.preview_content(rows[0]["preview"], rows[0]["format"]) == (
        "image", {"image_url": "https://tpc.googlesyndication.com/archive/simgad/9"})


def test_rotate_every_retries_a_block_from_a_new_exit_and_rotates_on_schedule():
    class Resp:
        def __init__(self, code):
            self.status_code, self.url, self.history, self.headers = code, "https://x/rpc", [], {}
            self.text = "" if code == 429 else '{"1": []}'

        def json(self):
            return {"1": []}

    answers = [429, 200, 200, 200]
    sessions = []
    c = GoogleAdsTransparency.__new__(GoogleAdsTransparency)
    c._routes, c._route_idx = [("explicit", {"https": "https://proxy"})], 0
    c._min_interval, c._max_retries, c._last_request = 0, 1, 0.0
    c._rotate_every, c._session_requests = 2, 0
    c._region = "anywhere"

    def fresh():
        sessions.append(1)
        c.session = type("S", (), {"post": lambda self, *a, **k: Resp(answers.pop(0))})()

    c._fresh_session = fresh
    c._get_cookies = lambda: c._throttle()
    fresh()
    c.search_suggestions("a")  # 429, then a new exit answers
    assert len(sessions) == 2
    # The cookies count: after them and "a" the session is spent, so "b" opens a new one.
    c.search_suggestions("b")
    assert len(sessions) == 3
    c.search_suggestions("c")
    assert len(sessions) == 4 and not answers
