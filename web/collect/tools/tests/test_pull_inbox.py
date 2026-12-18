import csv
import hashlib
import json

import pull_inbox
from pipeline.manifest import COLUMNS, validate_manifest
from synthetic_jpeg import make_jpeg

FAKE_GPS = (10.123456, 20.654321)  # 시험용 가짜 좌표


def meta_for(data: bytes, key_id="u90", live=False, orientation=None, location=None, ext="jpg"):
    pid = hashlib.sha256(data).hexdigest()
    return {
        "schema": "sangeurime.collect.meta.v1", "photo_id": pid, "ext": ext, "size": len(data), "mime": "image/jpeg",
        "consent": {"version": "v1", "at": "2026-12-18T05:00:00Z",
                    "items": {"collect": True, "exif_location": True, "overseas": True, "age14": True, "live_location": live}},
        "exif": {"has_gps": True, "taken_at": "2026-10-03T00:15:00.000Z", "make": None, "model": None},
        "live": {"location": location, "orientation": orientation, "location_status": "off", "orientation_status": "off"},
        "upload_at": "2026-10-03T00:16:30.000Z", "key_id": key_id, "received_at": "2026-12-18T05:00:01Z",
    }


class FakeClient:
    def __init__(self, entries, page_size=2):
        self.entries = entries  # list of (data, meta, uploaded, ext)
        self.page_size = page_size
        self.calls = []

    def get_json(self, path):
        self.calls.append(path.split("?")[0])
        if path.startswith("/admin/list"):
            from urllib.parse import parse_qs, urlsplit
            q = parse_qs(urlsplit(path).query)
            since = q.get("since", [""])[0]
            start = int(q.get("cursor", ["0"])[0])
            items = [{"photo_id": m["photo_id"], "ext": ext, "size": len(d), "uploaded": up}
                     for d, m, up, ext in self.entries if up > since]
            page = items[start:start + self.page_size]
            more = start + self.page_size < len(items)
            return {"items": page, "truncated": more, "cursor": str(start + self.page_size) if more else None}
        if path.startswith("/admin/meta/"):
            pid = path.rsplit("/", 1)[1]
            for d, m, up, ext in self.entries:
                if m["photo_id"] == pid:
                    return m
            raise RuntimeError("서버 응답 404")
        raise AssertionError(path)

    def get_bytes(self, path):
        name = path.rsplit("/", 1)[1]
        for d, m, up, ext in self.entries:
            if name == f"{m['photo_id']}.{ext}":
                return d
        raise RuntimeError("404")


def rows(p):
    with p.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_pull_writes_inbox_manifest_locations(tmp_path):
    a = make_jpeg(gps=FAKE_GPS)
    b = make_jpeg(gps=None, color=(1, 2, 3))
    c = make_jpeg(gps=None, color=(4, 5, 6))
    orient = {"heading_deg": 123.4, "heading_accuracy_deg": 10, "beta_deg": 88.0, "gamma_deg": 1.0,
              "source": "ios_webkit", "at": "2026-10-03T00:16:30Z"}
    loc = {"lat": 1.5, "lon": 2.5, "accuracy_m": 8.0, "alt_m": 500.0, "alt_accuracy_m": 5.0, "at": "2026-10-03T00:16:30Z"}
    entries = [
        (a, meta_for(a), "2026-12-18T05:00:01.000Z", "jpg"),
        (b, meta_for(b, live=True, orientation=orient, location=loc), "2026-12-18T05:00:02.000Z", "jpg"),
        (c, meta_for(c), "2026-12-18T05:00:03.000Z", "jpg"),
    ]
    s = pull_inbox.pull(FakeClient(entries), tmp_path, today="2026-12-18")
    assert s["saved"] == 3 and s["bad_hash"] == 0 and s["manifest_rejected"] == 0
    assert s["with_exif_location"] == 1 and s["with_upload_location"] == 1 and s["no_location"] == 1
    assert s["with_sensors"] == 1
    for d, m, _, _ in entries:
        f = tmp_path / "inbox" / "collect_web" / f"{m['photo_id']}.jpg"
        assert f.read_bytes() == d  # 바이트 그대로
    man = rows(tmp_path / "manifest" / "photos.csv")
    assert list(man[0].keys()) == COLUMNS
    assert {r["author"] for r in man} == {"u90"}
    assert all(r["source"] == "collect_web" and r["license"] == "CONSENT" and r["use"] == "train_ok"
               and r["split"] == "inbox" and r["face_check"] == "unchecked" for r in man)
    assert validate_manifest(tmp_path / "manifest" / "photos.csv") == {}  # theo의 파일 전체 검사 통과
    locs = rows(tmp_path / "private" / "locations.csv")
    by = {r["photo_id"]: r for r in locs}
    ea = by[entries[0][1]["photo_id"]]
    assert ea["loc_source"] == "exif"
    assert abs(float(ea["lat"]) - FAKE_GPS[0]) < 1e-4 and abs(float(ea["lon"]) - FAKE_GPS[1]) < 1e-4
    assert ea["alt_m"] == "123.4"
    assert ea["captured_at"] == "2026-10-03T09:15:00"
    assert by[entries[1][1]["photo_id"]]["loc_source"] == "upload"
    sens = rows(tmp_path / "private" / "phone_sensors.csv")
    assert sens[0]["heading_deg"] == "123.4" and sens[0]["taken_to_upload_s"] == "90"
    # 좌표는 출처 목록에 없음
    assert "10.12" not in (tmp_path / "manifest" / "photos.csv").read_text(encoding="utf-8")
    log = (tmp_path / "pipeline" / "log.csv").read_text(encoding="utf-8").splitlines()
    assert log[0] == "date,step,count,seconds,bytes,note" and log[1].startswith("2026-12-18,collect_web_pull,3,")


def test_second_pull_is_incremental_and_skips_duplicates(tmp_path):
    a = make_jpeg(gps=FAKE_GPS)
    entries = [(a, meta_for(a), "2026-12-18T05:00:01.000Z", "jpg")]
    pull_inbox.pull(FakeClient(entries), tmp_path, today="2026-12-18")
    s2 = pull_inbox.pull(FakeClient(entries), tmp_path, today="2026-12-19")
    assert s2["saved"] == 0 and s2["listed"] == 0  # since 이후 새것 없음
    (tmp_path / "pipeline" / "collect_web_pull_state.json").unlink()
    s3 = pull_inbox.pull(FakeClient(entries), tmp_path, today="2026-12-19")
    assert s3["already"] == 1 and s3["saved"] == 0
    assert len(rows(tmp_path / "manifest" / "photos.csv")) == 1


def test_bad_hash_is_dropped(tmp_path):
    a = make_jpeg(gps=FAKE_GPS)
    m = meta_for(a)
    broken = a[:-5] + b"xxxxx"
    s = pull_inbox.pull(FakeClient([(broken, m, "2026-12-18T05:00:01.000Z", "jpg")]), tmp_path, today="2026-12-18")
    assert s["bad_hash"] == 1 and s["saved"] == 0
    assert not (tmp_path / "inbox" / "collect_web").exists() or not any((tmp_path / "inbox" / "collect_web").iterdir())


def test_upload_location_ignored_without_consent(tmp_path):
    b = make_jpeg(gps=None)
    loc = {"lat": 1.5, "lon": 2.5, "accuracy_m": 8.0, "alt_m": None, "alt_accuracy_m": None, "at": "x"}
    s = pull_inbox.pull(FakeClient([(b, meta_for(b, live=False, location=loc), "2026-12-18T05:00:01.000Z", "jpg")]),
                        tmp_path, today="2026-12-18")
    assert s["with_upload_location"] == 0 and s["no_location"] == 1


def test_heic_counted_unreadable(tmp_path):
    fake_heic = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 100
    m = meta_for(fake_heic, ext="heic")
    s = pull_inbox.pull(FakeClient([(fake_heic, m, "2026-12-18T05:00:01.000Z", "heic")]), tmp_path, today="2026-12-18")
    assert s["saved"] == 1 and s["unreadable_exif"] == 1


def test_meta_saved_privately(tmp_path):
    a = make_jpeg(gps=FAKE_GPS)
    m = meta_for(a)
    pull_inbox.pull(FakeClient([(a, m, "2026-12-18T05:00:01.000Z", "jpg")]), tmp_path, today="2026-12-18")
    saved = json.loads((tmp_path / "private" / "collect_web_meta" / f"{m['photo_id']}.json").read_text(encoding="utf-8"))
    assert saved["consent"]["version"] == "v1"
