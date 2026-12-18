import hashlib
import json

import pytest

import make_key


def test_user_key_writes_link_and_hash_only(tmp_path, capsys):
    inv, hashes = tmp_path / "inv", tmp_path / "k" / "key_hashes.json"
    p = make_key.make_user("u01", "https://example.invalid", inv, hashes)
    link = p.read_text(encoding="utf-8").strip()
    assert link.startswith("https://example.invalid/#k=")
    key = link.split("#k=")[1]
    assert len(key) >= 43
    h = json.loads(hashes.read_text(encoding="utf-8"))
    assert h == {"u01": hashlib.sha256(key.encode()).hexdigest()}
    assert key not in hashes.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        make_key.make_user("u01", "https://example.invalid", inv, hashes)
    make_key.make_user("u01", "https://example.invalid", inv, hashes, replace=True)
    assert json.loads(hashes.read_text(encoding="utf-8"))["u01"] != h["u01"]


def test_bad_inputs(tmp_path):
    with pytest.raises(ValueError):
        make_key.make_user("bob", "https://example.invalid", tmp_path, tmp_path / "h.json")
    with pytest.raises(ValueError):
        make_key.make_user("u02", "not a url", tmp_path, tmp_path / "h.json")


def test_cli_never_prints_key(tmp_path, capsys):
    rc = make_key.main(["user", "--id", "u03", "--base-url", "https://example.invalid",
                        "--invites-dir", str(tmp_path / "i"), "--hashes-file", str(tmp_path / "h.json")])
    assert rc == 0
    key = (tmp_path / "i" / "u03.txt").read_text(encoding="utf-8").split("#k=")[1].strip()
    out = capsys.readouterr()
    assert key not in out.out + out.err
    rc = make_key.main(["admin", "--out-dir", str(tmp_path / "a")])
    admin = (tmp_path / "a" / "admin_key.txt").read_text(encoding="utf-8").strip()
    out = capsys.readouterr()
    assert admin not in out.out + out.err
    assert (tmp_path / "a" / "admin_key_hash.txt").read_text(encoding="utf-8").strip() == hashlib.sha256(admin.encode()).hexdigest()


def test_dev_vars_contains_hashes_not_keys(tmp_path, capsys):
    v, k = make_key.make_dev_vars(tmp_path)
    keys = json.loads(k.read_text(encoding="utf-8"))
    text = v.read_text(encoding="utf-8")
    for key in [*keys["users"].values(), keys["admin"]]:
        assert key not in text
        assert hashlib.sha256(key.encode()).hexdigest() in text
    assert "DEV_TEST_HOOKS=1" in text
    assert v.name == ".dev.vars" and k.name.startswith(".dev.vars.")  # .gitignore 의 .dev.vars, .dev.vars.* 에 걸림
