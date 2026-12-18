"""받은 위키미디어 사진의 위치 틀 방향(heading)과 EXIF 값 조회 (D-025). 결과는 data/ 안에만.

    .venv/Scripts/python -m pipeline.fetch_headings

- 대상: 받은 사진 중 검색에서 방향 표시가 있던 것(heading_tag)
- 상한: 요청 20회, 5 MB (승인 약 6회, 1~2 MB). 넘으려 하면 멈춤
- 출력: data/pipeline/wiki_headings.jsonl (photo_id, pageid, heading, 초점거리 등. 좌표 없음)
"""

from __future__ import annotations

import json
import sys

from pipeline import candidates as C

STATE_FILE = C.DATA / "pipeline" / "download_state.jsonl"
OUT = C.DATA / "pipeline" / "wiki_headings.jsonl"
WIKI_FILE = C.OUT_DIR / "wikimedia_2026-12-18.jsonl"


def main(argv: list[str] | None = None) -> int:
    import requests
    env = C.load_env()
    prog = C.Progress()
    wiki = {r["pageid"]: r for r in map(json.loads, WIKI_FILE.read_text(encoding="utf-8").splitlines())}
    state = [json.loads(l) for l in STATE_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    targets = {}
    for s in state:
        if s["source"] == "wikimedia":
            pid = int(s["key"].split(":", 1)[1])
            if wiki[pid].get("heading_tag"):
                targets[pid] = s["photo_id"]
    sess = requests.Session()
    sess.headers["User-Agent"] = C.user_agent(env.get("SANGEURIME_CONTACT_EMAIL", ""))
    client = C.Client(sess, C.Budget(max_calls=20, max_bytes=5 * 1024 * 1024), prog)
    prog.write(f"[headings] 시작: 대상 {len(targets)}장 (예상 요청 {(len(targets) + 49) // 50}회)")
    try:
        det = C.wiki_details(client, sorted(targets))
    except C.StopRun as e:
        prog.write(f"[headings] 멈춤: {e} | {client.status()}")
        return 3
    rows = [{"photo_id": targets[p], "pageid": p, **v} for p, v in det.items() if p in targets]
    C._write_jsonl(OUT, rows)
    n = sum(1 for r in rows if r.get("heading") is not None)
    prog.write(f"[headings] 끝: 방향 값 {n}장 / 대상 {len(targets)}장 | {client.status()}")
    print(f"방향 값 {n} / {len(targets)}, {client.status()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
