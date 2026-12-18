"""download 테스트 (네트워크 없음, 가짜 사진만)."""

import hashlib
import io
import json

import pytest
from PIL import Image

from pipeline import candidates as C
from pipeline import download as D


def _jpeg(color=(10, 20, 30)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(b, "JPEG")
    return b.getvalue()


class R:
    def __init__(self, status=200, content=b"", headers=None):
        self.status_code, self.content, self.headers = status, content, headers or {}


class Sess:
    def __init__(self, responses):
        self.responses = responses
        self.headers = {}
        self.urls = []

    def get(self, url, timeout=None):
        self.urls.append(url)
        return self.responses.pop(0)


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "DATA", tmp_path)
    return tmp_path


def _dl(tmp_path, responses, **kw):
    sess = Sess(responses)
    sleeps = []
    d = D.Downloader("UA-test", C.Progress(tmp_path / "p.log"), session_factory=lambda: sess, sleep=sleeps.append, **kw)
    return d, sess, sleeps


def test_dest_dir_keeps_eval_apart(data_dir):
    assert D.dest_dir("eval", "wikimedia") == data_dir / "eval_private" / "inbox" / "wikimedia"
    assert D.dest_dir("train", "mapillary") == data_dir / "inbox" / "mapillary"


def test_fetch_saves_by_sha256(data_dir):
    img = _jpeg()
    d, sess, _ = _dl(data_dir, [R(200, img)])
    saved = []
    d.fetch({"source": "wikimedia", "pageid": 5, "split": "eval", "group": "g1"}, "https://x/a.jpg", saved.append)
    pid = hashlib.sha256(img).hexdigest()
    assert saved[0]["photo_id"] == pid and saved[0]["key"] == "wikimedia:5"
    assert (data_dir / "eval_private" / "inbox" / "wikimedia" / f"{pid}.jpg").read_bytes() == img
    assert sess.headers["User-Agent"] == "UA-test"


def test_fetch_retry_after_and_not_jpeg(data_dir):
    d, _, sleeps = _dl(data_dir, [R(429, headers={"Retry-After": "9"}), R(200, _jpeg())])
    saved = []
    d.fetch({"source": "wikimedia", "pageid": 1, "split": "train", "group": "g"}, "u", saved.append)
    assert len(saved) == 1 and 9.0 in sleeps
    d2, _, _ = _dl(data_dir, [R(200, b"<html>"), R(200, b"nope")])
    d2.fetch({"source": "wikimedia", "pageid": 2, "split": "train", "group": "g"}, "u", saved.append)
    assert d2.failed == ["wikimedia:2"] and len(saved) == 1


def test_three_failures_stop_everything(data_dir):
    d, _, _ = _dl(data_dir, [R(500)] * 4)
    for i in range(2):
        d.fetch({"source": "wikimedia", "pageid": i, "split": "train", "group": "g"}, "u", lambda r: None)
    assert d.stop.is_set() and "3번" in d.stop_reason


def test_caps(data_dir):
    d, sess, _ = _dl(data_dir, [R(200, _jpeg())], max_photos=1, already_n=1)
    d.fetch({"source": "wikimedia", "pageid": 1, "split": "train", "group": "g"}, "u", lambda r: None)
    assert d.stop.is_set() and sess.urls == []
    d2, sess2, _ = _dl(data_dir, [R(200, _jpeg())], max_mb=1.0, already_bytes=2_000_000)
    d2.fetch({"source": "wikimedia", "pageid": 1, "split": "train", "group": "g"}, "u", lambda r: None)
    assert d2.stop.is_set() and sess2.urls == []


def test_load_state_skips_missing_files(tmp_path):
    f = tmp_path / "s.jsonl"
    real = tmp_path / "a.jpg"
    real.write_bytes(b"x")
    f.write_text(json.dumps({"key": "wikimedia:1", "path": str(real), "bytes": 1}) + "\n" +
                 json.dumps({"key": "wikimedia:2", "path": str(tmp_path / "gone.jpg"), "bytes": 1}) + "\n",
                 encoding="utf-8")
    assert set(D.load_state(f)) == {"wikimedia:1"}


def test_mly_thumb_urls_token_only_in_header(tmp_path):
    from pipeline.tests.test_candidates import FAKE_TOKEN, FakeResp, _client
    client, sess, *_ = _client(tmp_path, [FakeResp(200, {"data": [{"id": "7", "thumb_2048_url": "https://cdn/x"}]})])
    assert D.mly_thumb_urls(client, FAKE_TOKEN, ["7"]) == {"7": "https://cdn/x"}
    c = sess.calls[0]
    assert FAKE_TOKEN not in c["url"] and FAKE_TOKEN not in str(c["params"])
    assert c["params"]["image_ids"] == "7"
