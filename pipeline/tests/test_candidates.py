"""후보 목록 도구 테스트. 네트워크를 쓰지 않고, 가짜 값만 씁니다 (실제 좌표, 비밀값 없음)."""

import json

import pytest

from pipeline import candidates as C

FAKE_EMAIL = "fake-contact@example.invalid"
FAKE_TOKEN = "MLY|0000|fakefakefake"


# ---- 지형 범위 -------------------------------------------------------------
TILES = {(37, 126), (37, 127), (38, 126), (38, 127)}


def test_dem_tiles_from_names(tmp_path):
    for n in ["Copernicus_DSM_COG_10_N37_00_E126_00_DEM.tif", "Copernicus_DSM_COG_10_N38_00_E127_00_DEM.tif",
              "readme.txt"]:
        (tmp_path / n).write_bytes(b"")
    assert C.dem_tiles(tmp_path) == {(37, 126), (38, 127)}


def test_dem_flag():
    assert C.dem_flag(38.0, 127.0, TILES) == "dem_ok"          # 한가운데
    assert C.dem_flag(37.05, 127.0, TILES) == "dem_edge"       # 남쪽 경계 근처
    assert C.dem_flag(38.0, 127.9, TILES) == "dem_edge"        # 동쪽 경계 근처
    assert C.dem_flag(38.0, 128.3, TILES) == "dem_missing"     # 범위 밖
    assert C.dem_flag(36.5, 127.0, TILES) == "dem_missing"


def test_haversine_and_offset():
    la, lo = C.offset(38.0, 127.0, 10.0, 90)
    assert C.haversine_km(38.0, 127.0, la, lo) == pytest.approx(10.0, rel=0.01)


# ---- 봉우리 찾기, 묶음 배정 ---------------------------------------------------
def _peak(i, name, lat, lon, ele=None):
    tags = {"name": name}
    if ele is not None:
        tags["ele"] = str(ele)
    return {"id": i, "lat": str(lat), "lon": str(lon), "tags": tags}


PEAKS = [
    _peak(1, "가산", 38.0, 127.0, 800),
    _peak(2, "나봉", 38.02, 127.0, 500),     # 가산에서 약 2 km
    _peak(3, "나봉", 38.5, 127.5, 900),      # 멀리 있는 같은 이름 → 고르면 안 됨
    _peak(4, "다산", 38.6, 127.6, 300),
    _peak(5, "다산", 37.6, 126.6, 700),
]
GROUPS = [
    {"id": "g1", "name": "가", "radius_km": 3.0, "members": [("가산", None), ("나봉", None), ("없는산", None)]},
    {"id": "g2", "name": "다", "radius_km": 1.0, "members": [("다산", 300)]},
]


def test_resolve_groups_picks_near_namesake_and_ele_hint():
    groups, warns = C.resolve_groups(PEAKS, GROUPS)
    g1, g2 = groups
    assert [m["osm_id"] for m in g1["members"]] == [1, 2]
    assert g2["members"][0]["osm_id"] == 4                    # 높이 힌트 300
    assert any("없는산" in w for w in warns)


def test_assign_group_radius():
    groups, _ = C.resolve_groups(PEAKS, GROUPS)
    assert C.assign_group(38.01, 127.0, groups)[0] == "g1"
    la, lo = C.offset(38.6, 127.6, 2.0, 0)
    assert C.assign_group(la, lo, groups)[0] is None           # g2 반지름 1 km 밖


def test_real_group_table_is_well_formed():
    ids = [g["id"] for g in C.GROUPS]
    assert len(ids) == len(set(ids)) >= 20
    for g in C.GROUPS:
        assert g["members"] and 0 < g["radius_km"] <= 5


# ---- 라이선스, 방향 -----------------------------------------------------------
@pytest.mark.parametrize("raw,short,want", [
    ("cc-by-sa-4.0", "CC BY-SA 4.0", "CC-BY-SA-4.0"),
    ("cc-by-sa-2.0-kr", "CC BY-SA 2.0 kr", "CC-BY-SA-2.0"),
    ("cc-by-2.0", "CC BY 2.0", "CC-BY-2.0"),
    ("cc0", "CC0", "CC0-1.0"),
    ("pd", "Public domain", "PD"),
    ("cc-by-nc-sa-2.0", "CC BY-NC-SA 2.0", None),
    ("cc-by-nd-4.0", "CC BY-ND 4.0", None),
    ("gfdl", "GFDL", None),
    ("", "", None),
    ("cc-by-sa-1.0", "CC BY-SA 1.0", None),
])
def test_normalize_license(raw, short, want):
    assert C.normalize_license(raw, short) == want


@pytest.mark.parametrize("text,want", [
    ("{{Location|37|30|0|N|127|0|0|E|heading:NE}}", 45.0),
    ("{{Location dec|1.0|2.0|heading:123.5}}", 123.5),
    ("{{Location|1|2|3|N|4|5|6|E|region:KR_type:landmark_heading:270}}", 270.0),
    ("{{Object location|1.0|2.0|heading:90}}", None),    # 대상 위치 틀은 촬영 방향이 아님
    ("{{Location dec|1.0|2.0}}", None),
    ("", None),
])
def test_parse_heading(text, want):
    assert C.parse_heading(text) == want


# ---- 위키미디어 한 쪽 풀기 -----------------------------------------------------
def _page(**kw):
    p = {
        "pageid": 11, "title": "File:Fake ridge.jpg",
        "imageinfo": [{
            "width": 4000, "height": 3000, "size": 4_000_000, "mime": "image/jpeg", "user": "Uploader1",
            "extmetadata": {"License": {"value": "cc-by-4.0"}, "LicenseShortName": {"value": "CC BY 4.0"},
                            "Artist": {"value": "<a href='x'>Some Person</a>"},
                            "DateTimeOriginal": {"value": "2019-01-05 10:00:00"}},
            "commonmetadata": [{"name": "FocalLength", "value": "24/1"}, {"name": "Model", "value": "Cam"},
                               {"name": "GPSImgDirection", "value": "1800/10"}],
        }],
        "coordinates": [{"lat": 1.0, "lon": 2.0, "primary": True}],
        "categories": [{"title": "Category:Ridges"}],
    }
    p.update(kw)
    return p


def test_parse_wiki_page_good():
    r = C.parse_wiki_page(_page())
    assert r["reject"] == []
    assert r["license"] == "CC-BY-4.0" and r["use"] == "train_ok"
    assert r["artist"] == "Some Person"
    assert r["month"] == 1 and r["focal_mm"] == 24.0 and r["exif_direction"] == 180.0
    assert r["thumb_width"] == 1920
    assert r["est_thumb_bytes"] == int(4_000_000 * (1920 / 4000) ** 2)
    assert not r["nonscene_flag"]


def test_parse_wiki_page_rejects():
    p = _page(coordinates=[], categories=[{"title": "Category:Flowers of Korea"},
                                          {"title": "Category:Deletion requests December 2026"}])
    p["imageinfo"][0]["extmetadata"]["License"]["value"] = "cc-by-nc-2.0"
    p["imageinfo"][0]["width"] = 800
    r = C.parse_wiki_page(p)
    assert {"license", "deletion", "no_camera_location", "small"} <= set(r["reject"])
    assert r["nonscene_flag"]


def test_bysa_is_eval_only():
    p = _page()
    p["imageinfo"][0]["extmetadata"]["License"]["value"] = "cc-by-sa-3.0"
    assert C.parse_wiki_page(p)["use"] == "eval_only"
    assert C.parse_mly({"id": 1, "computed_geometry": {"coordinates": [2.0, 1.0]}})["use"] == "eval_only"


# ---- 비밀값 지키기 -----------------------------------------------------------
class FakeResp:
    def __init__(self, status=200, payload=None, headers=None):
        self.status_code = status
        self._p = payload if payload is not None else {}
        self.content = json.dumps(self._p).encode()
        self.headers = headers or {}

    def json(self):
        return self._p


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": dict(params or {}), "headers": dict(headers or {})})
        return self.responses.pop(0)


def _client(tmp_path, responses, **budget):
    prog = C.Progress(tmp_path / "progress.log")
    sess = FakeSession(responses)
    sleeps = []
    return C.Client(sess, C.Budget(**budget), prog, sleep=sleeps.append), sess, sleeps, prog


def test_env_values_never_reach_log_or_url(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(f"SANGEURIME_CONTACT_EMAIL={FAKE_EMAIL}\nMAPILLARY_CLIENT_TOKEN={FAKE_TOKEN}\n", encoding="utf-8")
    vals = C.load_env(env)
    assert vals["MAPILLARY_CLIENT_TOKEN"] == FAKE_TOKEN
    ua = C.user_agent(vals["SANGEURIME_CONTACT_EMAIL"])
    assert ua.startswith("sangeurime-collector/0.1 (+") and FAKE_EMAIL in ua

    client, sess, _, prog = _client(tmp_path, [FakeResp(200, {"data": []}), FakeResp(429, {}, {"Retry-After": "7"}),
                                               FakeResp(200, {"data": []})])
    C.mly_images(client, FAKE_TOKEN, 1.0, 2.0, 1.0)
    call = sess.calls[0]
    assert FAKE_TOKEN not in call["url"] and all(FAKE_TOKEN not in str(v) for v in call["params"].values())
    assert call["headers"]["Authorization"] == f"OAuth {FAKE_TOKEN}"
    C.mly_images(client, FAKE_TOKEN, 1.0, 2.0, 1.0)     # 429 한 번 → 실패 기록
    prog.write(f"oops {FAKE_TOKEN} {FAKE_EMAIL} {ua}")
    log = (tmp_path / "progress.log").read_text(encoding="utf-8")
    assert FAKE_TOKEN not in log and FAKE_EMAIL not in log and "MLY|" not in log
    assert "<redacted>" in log


def test_user_agent_requires_contact():
    with pytest.raises(RuntimeError):
        C.user_agent("")


def test_client_refuses_token_in_url(tmp_path):
    client, *_ = _client(tmp_path, [])
    with pytest.raises(C.StopRun):
        client.get("mapillary", "https://graph.mapillary.com/images?access_token=x")
    with pytest.raises(C.StopRun):
        client.get("mapillary", "https://graph.mapillary.com/images", params={"access_token": "x"})


def test_client_retry_after_then_success(tmp_path):
    client, sess, sleeps, _ = _client(tmp_path, [FakeResp(429, {}, {"Retry-After": "12"}), FakeResp(200, {"ok": 1})])
    assert client.get("wikimedia", "https://x", delay=0) == {"ok": 1}
    assert 12.0 in sleeps and len(sess.calls) == 2


def test_client_stops_after_three_failures(tmp_path):
    client, *_ = _client(tmp_path, [FakeResp(503), FakeResp(503), FakeResp(503), FakeResp(503)])
    with pytest.raises(C.StopRun):
        client.get("wikimedia", "https://x", delay=0)
        client.get("wikimedia", "https://x", delay=0)


def test_client_call_cap(tmp_path):
    client, *_ = _client(tmp_path, [FakeResp(200, {})] * 5, max_calls=2)
    client.get("wikimedia", "https://x", delay=0)
    client.get("wikimedia", "https://x", delay=0)
    with pytest.raises(C.StopRun):
        client.get("wikimedia", "https://x", delay=0)


def test_wiki_member_pages_merges_continuation(tmp_path):
    first = {"continue": {"clcontinue": "11|B", "continue": "||"},
             "query": {"pages": [_page(categories=[{"title": "Category:A"}])]}}
    second = {"continue": {"gsroffset": 50, "continue": "gsroffset||"},
              "query": {"pages": [{"pageid": 11, "categories": [{"title": "Category:B"}]}]}}
    third = {"query": {"pages": [_page(pageid=12)]}}
    client, sess, *_ = _client(tmp_path, [FakeResp(200, first), FakeResp(200, second), FakeResp(200, third)])
    pages, _, trunc = C.wiki_member_pages(client, 1.0, 2.0, 3.0)
    assert set(pages) == {11, 12} and not trunc
    assert [c["title"] for c in pages[11]["categories"]] == ["Category:A", "Category:B"]
    assert sess.calls[1]["params"]["clcontinue"] == "11|B"


def test_summarize_has_no_coordinates():
    wiki = [{**C.parse_wiki_page(_page()), "group": "g1", "dem": "dem_ok", "heading": 10.0}]
    mly = [{**C.parse_mly({"id": 5, "computed_geometry": {"coordinates": [2.0, 1.0]}, "computed_compass_angle": 3,
                           "sequence": "s"}), "group": "g1", "dem": "dem_edge"}]
    s = C.summarize(wiki, mly, [{"id": "g1", "name": "가"}])
    g = s["g1"]
    assert g["wiki_total"] == 1 and g["wiki_train_ok"] == 1 and g["wiki_heading"] == 1
    assert g["mly_total"] == 1 and g["mly_compass"] == 1
    text = json.dumps(s)
    assert "lat" not in text and "lon" not in text


def test_wiki_details_reads_heading_and_exif(tmp_path):
    payload = {"query": {"pages": [{
        "pageid": 11,
        "revisions": [{"slots": {"main": {"content": "{{Location dec|1.0|2.0|heading:SW}}"}}}],
        "imageinfo": [{"commonmetadata": [{"name": "FocalLength", "value": "50/1"},
                                          {"name": "GPSImgDirection", "value": "90"}]}]}]}}
    client, sess, *_ = _client(tmp_path, [FakeResp(200, payload)])
    out = C.wiki_details(client, [11])
    assert out[11]["heading"] == 225.0 and out[11]["focal_mm"] == 50.0 and out[11]["exif_direction"] == 90.0
    assert sess.calls[0]["params"]["pageids"] == "11"


def test_wiki_heading_ids_search_only(tmp_path):
    first = {"continue": {"sroffset": 500, "continue": "-||"}, "query": {"search": [{"pageid": 1}, {"pageid": 2}]}}
    second = {"query": {"search": [{"pageid": 3}]}}
    client, sess, *_ = _client(tmp_path, [FakeResp(200, first), FakeResp(200, second)])
    assert C.wiki_heading_ids(client, 1.0, 2.0, 3.0) == {1, 2, 3}
    assert 'insource:"heading"' in sess.calls[0]["params"]["srsearch"]
    assert sess.calls[0]["params"]["srprop"] == ""
    assert sess.calls[1]["params"]["sroffset"] == 500


def test_mly_count_ids_dedupes_and_keeps_partial(tmp_path):
    groups = [{"id": "g1", "name": "가", "radius_km": 1.0, "members": [{"name": "a", "lat": 1.0, "lon": 2.0}]},
              {"id": "g2", "name": "나", "radius_km": 1.0, "members": [{"name": "b", "lat": 1.0, "lon": 2.01}]},
              {"id": "g3", "name": "다", "radius_km": 1.0, "members": [{"name": "c", "lat": 3.0, "lon": 4.0}]}]
    resp = [FakeResp(200, {"data": [{"id": "1"}, {"id": "2"}]}), FakeResp(200, {"data": [{"id": "2"}, {"id": "3"}]})]
    client, sess, _, prog = _client(tmp_path, resp, max_calls=2)
    out = {}
    with pytest.raises(C.StopRun):
        C.mly_count_ids(client, FAKE_TOKEN, groups, prog, out)
    assert out["g1"]["mly_count"] == 2 and out["g2"]["mly_count"] == 1 and "g3" not in out
    assert sess.calls[0]["params"]["fields"] == "id"
    assert all(FAKE_TOKEN not in str(c["params"]) and FAKE_TOKEN not in c["url"] for c in sess.calls)


def test_kowiki_coords_via_wikidata(tmp_path):
    ko = {"query": {"pages": [{"title": "가산", "pageprops": {"wikibase_item": "Q1"}},
                              {"title": "나산", "pageprops": {"wikibase_item": "Q2", "disambiguation": ""}}]}}
    wd = {"claims": {"P625": [{"mainsnak": {"datavalue": {"value": {"latitude": 1.5, "longitude": 2.5}}}}]}}
    client, sess, *_ = _client(tmp_path, [FakeResp(200, ko), FakeResp(200, wd)])
    assert C.kowiki_coords(client, ["가산", "나산"]) == {"가산": (1.5, 2.5)}
    assert len(sess.calls) == 2 and sess.calls[1]["params"]["entity"] == "Q1"


def test_parse_mly_falls_back_to_raw_geometry_and_compass():
    r = C.parse_mly({"id": 9, "geometry": {"coordinates": [2.0, 1.0]}, "compass_angle": 33.0, "is_pano": True})
    assert (r["lat"], r["lon"]) == (1.0, 2.0) and r["compass"] == 33.0
    assert r["computed_geo"] is False and r["computed_compass"] is False and r["is_pano"]
    r2 = C.parse_mly({"id": 9, "geometry": {"coordinates": [0.0, 0.0]}, "computed_geometry": {"coordinates": [2.0, 1.0]},
                      "compass_angle": 1.0, "computed_compass_angle": 5.0})
    assert (r2["lat"], r2["lon"]) == (1.0, 2.0) and r2["compass"] == 5.0 and r2["computed_geo"] and r2["computed_compass"]
