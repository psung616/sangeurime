// 테스트용 작은 JPEG(EXIF만 있는 껍데기). 실제 사진이 아니며 좌표는 가짜입니다.
interface Entry { tag: number; type: number; count: number; data: Uint8Array }
const SIZE: Record<number, number> = { 1: 1, 2: 1, 3: 2, 4: 4, 5: 8 };

const ascii = (tag: number, s: string): Entry => {
  const b = new TextEncoder().encode(s + "\0");
  return { tag, type: 2, count: b.length, data: b };
};
const long = (tag: number, v: number): Entry => {
  const b = new Uint8Array(4); new DataView(b.buffer).setUint32(0, v, true);
  return { tag, type: 4, count: 1, data: b };
};
const rationals = (tag: number, vals: [number, number][]): Entry => {
  const b = new Uint8Array(8 * vals.length); const dv = new DataView(b.buffer);
  vals.forEach(([n, d], i) => { dv.setUint32(i * 8, n, true); dv.setUint32(i * 8 + 4, d, true); });
  return { tag, type: 5, count: vals.length, data: b };
};
const bytes = (tag: number, vals: number[]): Entry => ({ tag, type: 1, count: vals.length, data: new Uint8Array(vals) });

function dms(v: number): [number, number][] {
  const a = Math.abs(v); const d = Math.floor(a); const m = Math.floor((a - d) * 60);
  const s = Math.round(((a - d) * 60 - m) * 60 * 100);
  return [[d, 1], [m, 1], [s, 100]];
}

function writeTiff(ifds: Entry[][]): Uint8Array {
  // ifds[0]=IFD0, ifds[1]=Exif, ifds[2]=GPS (있으면). IFD0에 포인터를 붙임
  const buf = new Uint8Array(8192); const dv = new DataView(buf.buffer);
  buf.set([0x49, 0x49, 0x2a, 0x00]); dv.setUint32(4, 8, true);
  let off = 8;
  const pointerPos: Record<number, number> = {};
  const starts: number[] = [];
  ifds.forEach((entries, idx) => {
    entries = [...entries].sort((a, b) => a.tag - b.tag);
    starts[idx] = off;
    dv.setUint16(off, entries.length, true);
    let dataOff = off + 2 + entries.length * 12 + 4;
    entries.forEach((e, i) => {
      const p = off + 2 + i * 12;
      dv.setUint16(p, e.tag, true); dv.setUint16(p + 2, e.type, true); dv.setUint32(p + 4, e.count, true);
      const len = SIZE[e.type]! * e.count;
      if (e.tag === 0x8769 || e.tag === 0x8825) pointerPos[e.tag] = p + 8;
      if (len <= 4) buf.set(e.data, p + 8);
      else { dv.setUint32(p + 8, dataOff, true); buf.set(e.data, dataOff); dataOff += len + (len % 2); }
    });
    dv.setUint32(off + 2 + entries.length * 12, 0, true);
    off = dataOff;
  });
  if (pointerPos[0x8769] !== undefined) dv.setUint32(pointerPos[0x8769], starts[1]!, true);
  if (pointerPos[0x8825] !== undefined) dv.setUint32(pointerPos[0x8825], starts[2]!, true);
  return buf.slice(0, off);
}

export function makeJpeg(opts: { gps?: [number, number]; date?: string; make?: string; model?: string; pad?: number } = {}): Uint8Array {
  const ifd0: Entry[] = [ascii(0x010f, opts.make ?? "TestMake"), ascii(0x0110, opts.model ?? "TestModel"), long(0x8769, 0)];
  const exif: Entry[] = [ascii(0x9003, opts.date ?? "2026:10:03 09:15:00")];
  const ifds = [ifd0, exif];
  if (opts.gps) {
    ifd0.push(long(0x8825, 0));
    const [lat, lon] = opts.gps;
    ifds.push([bytes(0x0000, [2, 3, 0, 0]), ascii(0x0001, lat >= 0 ? "N" : "S"), rationals(0x0002, dms(lat)),
      ascii(0x0003, lon >= 0 ? "E" : "W"), rationals(0x0004, dms(lon))]);
  }
  const tiff = writeTiff(ifds);
  const app1Len = 2 + 6 + tiff.length;
  const pad = opts.pad ?? 0;
  const out = new Uint8Array(2 + 4 + 6 + tiff.length + pad + 2);
  out.set([0xff, 0xd8, 0xff, 0xe1, (app1Len >> 8) & 0xff, app1Len & 0xff]);
  out.set(new TextEncoder().encode("Exif\0\0"), 6);
  out.set(tiff, 12);
  // pad: 큰 파일 흉내 (내용은 0)
  out.set([0xff, 0xd9], out.length - 2);
  return out;
}
