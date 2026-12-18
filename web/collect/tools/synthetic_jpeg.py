"""시험용 가짜 JPEG 만들기 (실제 사진 아님). 단색 그림 + 가짜 EXIF(GPS 포함 가능).

  .venv/Scripts/python web/collect/tools/synthetic_jpeg.py <출력.jpg> [--gps LAT LON] [--size-mb N]
좌표는 시험용 가짜 값만 넣습니다. 화면에 좌표를 출력하지 않습니다.
"""
from __future__ import annotations

import argparse
import io
import sys
from fractions import Fraction
from pathlib import Path

from PIL import Image
from PIL.TiffImagePlugin import IFDRational


def _dms(v: float) -> tuple:
    a = abs(v)
    d = int(a)
    m = int((a - d) * 60)
    s = Fraction(round(((a - d) * 60 - m) * 60 * 1000), 1000)
    return (IFDRational(d, 1), IFDRational(m, 1), IFDRational(s.numerator, s.denominator))


def make_jpeg(gps: tuple[float, float] | None = None, color=(120, 150, 200), size=(320, 240),
              taken: str = "2026:10:03 09:15:00", pad_bytes: int = 0) -> bytes:
    img = Image.new("RGB", size, color)
    exif = Image.Exif()
    exif[0x010F] = "SyntheticMake"
    exif[0x0110] = "SyntheticModel"
    exif.get_ifd(0x8769)[0x9003] = taken
    if gps:
        lat, lon = gps
        g = exif.get_ifd(0x8825)
        g[0] = b"\x02\x03\x00\x00"
        g[1] = "N" if lat >= 0 else "S"
        g[2] = _dms(lat)
        g[3] = "E" if lon >= 0 else "W"
        g[4] = _dms(lon)
        g[5] = b"\x00"
        g[6] = IFDRational(1234, 10)
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif, quality=85)
    data = buf.getvalue()
    if pad_bytes:
        # 큰 파일 흉내: JPEG 끝(EOI) 뒤에 0을 붙임. 이미지 뷰어는 무시함
        data += b"\x00" * pad_bytes
    return data


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--gps", nargs=2, type=float)
    ap.add_argument("--size-mb", type=float, default=0)
    a = ap.parse_args(argv)
    data = make_jpeg(tuple(a.gps) if a.gps else None)
    pad = max(0, int(a.size_mb * 1_000_000) - len(data))
    a.out.write_bytes(data + b"\x00" * pad)
    print(f"만듦: {a.out.name} ({(len(data) + pad) / 1_000_000:.2f}MB, GPS {'있음' if a.gps else '없음'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
