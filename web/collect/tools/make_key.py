"""수집 웹페이지 접속 키 만들기 (표준 라이브러리만).

키는 무작위 32바이트(base64url 43자). 서버(Worker)에는 SHA-256 해시만 넣습니다.
키와 초대 링크는 파일에만 쓰고 화면에는 절대 출력하지 않습니다.

  # 동료 1명 키 (실제 배포용. 배포 주소가 정해진 뒤 대표님이 실행)
  python web/collect/tools/make_key.py user --id u01 --base-url https://<주소>
      → data/private/invites/u01.txt (초대 링크), data/private/collect_keys/key_hashes.json (해시 목록)
  # 노트북 pull용 관리자 키
  python web/collect/tools/make_key.py admin
      → data/private/collect_keys/admin_key.txt (키), admin_key_hash.txt (해시)
  # 노트북 시험용 가짜 키 (wrangler dev 전용)
  python web/collect/tools/make_key.py dev-vars
      → web/collect/.dev.vars (해시만), web/collect/.dev.vars.keys.json (가짜 키). 둘 다 git 제외
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLLECT = HERE.parent
REPO = COLLECT.parent.parent
PRIVATE = REPO / "data" / "private"
ID_RE = re.compile(r"^u\d{2,3}$")


def new_key() -> str:
    return secrets.token_urlsafe(32)


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("ascii")).hexdigest()


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def make_user(key_id: str, base_url: str, invites_dir: Path, hashes_file: Path, replace: bool = False) -> Path:
    if not ID_RE.match(key_id):
        raise ValueError("키 ID는 u01 같은 모양이어야 합니다")
    if not re.match(r"^https?://[^\s#]+$", base_url):
        raise ValueError("주소 모양이 아닙니다")
    hashes = json.loads(hashes_file.read_text(encoding="utf-8")) if hashes_file.exists() else {}
    if key_id in hashes and not replace:
        raise ValueError(f"{key_id}는 이미 있습니다 (--replace 로 새로 만들면 예전 링크는 끊김)")
    key = new_key()
    invite = invites_dir / f"{key_id}.txt"
    _write_private(invite, f"{base_url.rstrip('/')}/#k={key}\n")
    hashes[key_id] = key_hash(key)
    _write_private(hashes_file, json.dumps(hashes, indent=2, sort_keys=True) + "\n")
    return invite


def make_admin(out_dir: Path) -> Path:
    key = new_key()
    _write_private(out_dir / "admin_key.txt", key + "\n")
    _write_private(out_dir / "admin_key_hash.txt", key_hash(key) + "\n")
    return out_dir / "admin_key.txt"


def make_dev_vars(collect_dir: Path, test_ids: tuple[str, ...] = ("u90", "u91")) -> tuple[Path, Path]:
    """노트북 wrangler dev 전용 가짜 키. 해시는 .dev.vars, 키는 .dev.vars.keys.json (둘 다 .gitignore)."""
    keys = {i: new_key() for i in test_ids}
    admin = new_key()
    hashes = {i: key_hash(k) for i, k in keys.items()}
    dev_vars = collect_dir / ".dev.vars"
    _write_private(dev_vars, "\n".join([
        "# 노트북 시험용 가짜 키의 해시 (make_key.py dev-vars). 실제 키 아님. git 제외",
        f"KEY_HASHES='{json.dumps(hashes, separators=(',', ':'))}'",
        f"ADMIN_KEY_HASH={key_hash(admin)}",
        "DEV_TEST_HOOKS=1",
        "",
    ]))
    keys_file = collect_dir / ".dev.vars.keys.json"
    _write_private(keys_file, json.dumps({"users": keys, "admin": admin}, indent=2) + "\n")
    return dev_vars, keys_file


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("user")
    u.add_argument("--id", required=True)
    u.add_argument("--base-url", required=True)
    u.add_argument("--invites-dir", type=Path, default=PRIVATE / "invites")
    u.add_argument("--hashes-file", type=Path, default=PRIVATE / "collect_keys" / "key_hashes.json")
    u.add_argument("--replace", action="store_true")
    a = sub.add_parser("admin")
    a.add_argument("--out-dir", type=Path, default=PRIVATE / "collect_keys")
    d = sub.add_parser("dev-vars")
    d.add_argument("--dir", type=Path, default=COLLECT)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "user":
            p = make_user(args.id, args.base_url, args.invites_dir, args.hashes_file, args.replace)
            print(f"{args.id} 키를 만들었습니다. 초대 링크 파일: {p} (화면에는 내지 않음)")
            print(f"해시 목록: {args.hashes_file} → 배포 때 KEY_HASHES 비밀값으로 등록")
        elif args.cmd == "admin":
            p = make_admin(args.out_dir)
            print(f"관리자 키를 만들었습니다. 키 파일: {p} (화면에는 내지 않음)")
        else:
            v, k = make_dev_vars(args.dir)
            print(f"시험용 가짜 키를 만들었습니다: {v.name}(해시), {k.name}(가짜 키). 둘 다 git 제외")
    except ValueError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
