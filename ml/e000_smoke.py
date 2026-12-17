"""E000 시험 학습 (M0-5): 노트북 GPU에서 fp16 작은 U-Net 학습이 끝까지 도는지 확인.

설계: docs/research/M0-4-pytorch-install-plan.md 7절. 설정: ml/configs/e000_smoke.json
(yaml 패키지가 없어 json으로 씀. 새 패키지는 설치하지 않음)

실행 (저장소 루트에서):
    .venv\\Scripts\\python.exe -m ml.e000_smoke
    .venv\\Scripts\\python.exe -m ml.e000_smoke --steps 20 --out <임시 폴더>   # 짧게 확인

규칙
- 데이터는 스크립트 안에서 난수로 만든 그림과 "곡선 위는 하늘, 아래는 지형" 마스크. 파일을 읽지 않음.
  외부 데이터, Claude 출력, 사전학습 가중치 없음. 학습한 가중치는 저장하지 않음.
- 그래도 평가셋 겹침 검사(eval.overlap)는 그대로 부르고 결과를 기록. 겹치면 멈춤.
- 시드 0, cudnn.benchmark=False. 제한 시간(기본 600초)을 넘기면 스스로 멈추고 "timeout"으로 기록.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F

REPO = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO / "ml" / "configs" / "e000_smoke.json"
DEFAULT_OUT = REPO / "experiments" / "runs" / "E000"
EVAL_HASHES = REPO / "eval" / "hashes"


# ---------------------------------------------------------------- 모델
class DoubleConv(nn.Sequential):
    def __init__(self, cin: int, cout: int):
        super().__init__(
            nn.Conv2d(cin, cout, 3, padding=1, bias=False), nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
            nn.Conv2d(cout, cout, 3, padding=1, bias=False), nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
        )


class SmallUNet(nn.Module):
    """4단 U-Net (채널 c, 2c, 4c, 8c). c=16이면 약 0.48M 파라미터."""

    def __init__(self, in_ch: int = 3, out_ch: int = 1, base: int = 16, levels: int = 4):
        super().__init__()
        chs = [base * 2 ** i for i in range(levels)]
        self.downs = nn.ModuleList()
        prev = in_ch
        for c in chs:
            self.downs.append(DoubleConv(prev, c))
            prev = c
        self.ups = nn.ModuleList()
        self.up_convs = nn.ModuleList()
        for c in reversed(chs[:-1]):
            self.ups.append(nn.ConvTranspose2d(prev, c, 2, stride=2))
            self.up_convs.append(DoubleConv(2 * c, c))
            prev = c
        self.head = nn.Conv2d(prev, out_ch, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        skips = []
        for i, d in enumerate(self.downs):
            x = d(x)
            if i < len(self.downs) - 1:
                skips.append(x)
                x = F.max_pool2d(x, 2)
        for up, conv in zip(self.ups, self.up_convs):
            x = up(x)
            x = conv(torch.cat([x, skips.pop()], dim=1))
        return self.head(x)


# ---------------------------------------------------------------- 난수 데이터
def make_batch(gen: torch.Generator, batch: int, size: int, num_sines: int, noise: float,
               device: torch.device) -> tuple[torch.Tensor, torch.Tensor]:
    """난수 하늘선 곡선 하나로 그림과 마스크(하늘=1)를 만듦. 파일을 읽지 않음."""
    def rand(*shape):
        return torch.rand(*shape, generator=gen, device=device)

    x = torch.linspace(0, 1, size, device=device).view(1, 1, size)          # (1,1,W)
    freq = 1 + rand(batch, num_sines, 1) * 6
    phase = rand(batch, num_sines, 1) * 2 * math.pi
    amp = rand(batch, num_sines, 1) * 0.08
    curve = 0.45 + (amp * torch.sin(2 * math.pi * freq * x + phase)).sum(1, keepdim=True)  # (B,1,W)
    curve = curve + (rand(batch, 1, 1) - 0.5) * 0.3
    curve = curve.clamp(0.1, 0.9)
    y = torch.linspace(0, 1, size, device=device).view(1, size, 1)          # (1,H,1)
    mask = (y < curve).float().unsqueeze(1)                                  # (B,1,H,W), 위가 하늘

    yy = y.unsqueeze(0)                                                      # (1,1,H,1)
    sky = 0.55 + rand(batch, 3, 1, 1) * 0.4 - yy * rand(batch, 1, 1, 1) * 0.3
    ground = 0.1 + rand(batch, 3, 1, 1) * 0.45 + yy * rand(batch, 1, 1, 1) * 0.2
    img = mask * sky + (1 - mask) * ground
    img = img + torch.randn(img.shape, generator=gen, device=device) * noise
    return img.clamp(0, 1), mask


# ---------------------------------------------------------------- 기록용 정보
def git_head() -> dict:
    def run(args):
        try:
            return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True,
                                  timeout=10).stdout.strip()
        except Exception:
            return ""
    return {"commit": run(["rev-parse", "HEAD"]) or "unknown",
            "dirty": bool(run(["status", "--porcelain"]))}


def driver_version() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=15).stdout.strip()
        return out.splitlines()[0] if out else "unknown"
    except Exception:
        return "unknown"


def overlap_check() -> dict:
    """평가셋 겹침 검사. 이 실험은 파일을 읽지 않으므로 학습 파일 목록은 비어 있음."""
    sys.path.insert(0, str(REPO))
    from eval.overlap import assert_no_overlap, load_eval_hashes
    eval_ids = load_eval_hashes(EVAL_HASHES)
    n = assert_no_overlap([], eval_ids)   # 겹치면 OverlapError로 멈춤
    return {"eval_hash_list": "목록 없음" if not eval_ids else f"{len(eval_ids)}개",
            "train_files_checked": n, "overlap": 0, "result": "통과"}


# ---------------------------------------------------------------- 학습
def run(cfg: dict, out_dir: Path, steps: int | None = None, write_plot: bool = True) -> dict:
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU가 없음. E000은 GPU 확인용이라 CPU로 돌리지 않음")
    out_dir.mkdir(parents=True, exist_ok=True)
    tr, dc, mc, lim = cfg["train"], cfg["data"], cfg["model"], cfg["limits"]
    steps = int(steps if steps is not None else tr["steps"])
    log_every = int(tr["log_every"])
    timeout = float(lim["timeout_sec"])

    overlap = overlap_check()
    git = git_head()
    device = torch.device("cuda")
    env = {"gpu": torch.cuda.get_device_name(0), "capability": list(torch.cuda.get_device_capability(0)),
           "torch": torch.__version__, "cuda": torch.version.cuda, "cudnn": torch.backends.cudnn.version(),
           "driver": driver_version(), "python": platform.python_version()}

    # 시드와 결정성
    seed = int(cfg["seed"])
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.benchmark = bool(tr["cudnn_benchmark"])
    gen = torch.Generator(device=device).manual_seed(seed)

    model = SmallUNet(mc["in_channels"], mc["out_channels"], mc["base_channels"], mc["levels"]).to(device)
    n_params = sum(p.numel() for p in model.parameters())
    opt = torch.optim.AdamW(model.parameters(), lr=tr["lr"], weight_decay=tr["weight_decay"])
    scaler = torch.amp.GradScaler("cuda")
    amp_dtype = getattr(torch, tr["amp_dtype"])
    loss_fn = nn.BCEWithLogitsLoss()

    run_cfg = {**cfg, "run": {"steps": steps, "git": git, "env": env, "n_params": n_params,
                              "started": time.strftime("%Y-%m-%d %H:%M:%S")}}
    (out_dir / "config.json").write_text(json.dumps(run_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    status_path = out_dir / "status.json"
    status_path.write_text(json.dumps({"state": "running", "started": run_cfg["run"]["started"],
                                       "pid": os.getpid()}), encoding="utf-8")

    log = open(out_dir / "train.log", "w", encoding="utf-8")

    def say(msg: str):
        print(msg, flush=True)
        log.write(msg + "\n")
        log.flush()

    say(f"E000 시작: {env['gpu']}, torch {env['torch']} (CUDA {env['cuda']}), 커밋 {git['commit'][:10]}"
        f"{' (작업 중 변경 있음)' if git['dirty'] else ''}")
    say(f"평가셋 겹침 검사: {overlap['result']} (해시 목록: {overlap['eval_hash_list']})")
    say(f"모델 파라미터 {n_params:,}개, 배치 {tr['batch_size']}, {steps}단계, {tr['amp_dtype']} autocast + GradScaler")

    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    losses: list[float] = []
    nan_steps: list[int] = []
    scale_skips = 0
    state = "done"
    t0 = time.perf_counter()
    t_mark = t0
    per100: list[float] = []
    model.train()
    for step in range(1, steps + 1):
        img, mask = make_batch(gen, tr["batch_size"], dc["image_size"], dc["num_sines"],
                               dc["pixel_noise_std"], device)
        with torch.autocast("cuda", dtype=amp_dtype):
            logits = model(img)
            loss = loss_fn(logits.float(), mask)
        opt.zero_grad(set_to_none=True)
        scale_before = scaler.get_scale()
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        if scaler.get_scale() < scale_before:
            scale_skips += 1
        lv = loss.item()
        losses.append(lv)
        if not math.isfinite(lv):
            nan_steps.append(step)
            say(f"단계 {step}: 손실이 NaN/inf. 멈춤")
            state = "failed"
            break
        if step % 100 == 0:
            torch.cuda.synchronize()
            now = time.perf_counter()
            per100.append(now - t_mark)
            t_mark = now
        if step % log_every == 0 or step == 1:
            say(f"단계 {step:4d}  손실 {lv:.4f}  경과 {time.perf_counter() - t0:6.1f}초")
        if time.perf_counter() - t0 > timeout:
            say(f"단계 {step}: 제한 시간 {timeout:.0f}초 초과. 멈춤")
            state = "timeout"
            break
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - t0

    w = min(int(lim["loss_window_steps"]), max(1, len(losses) // 2))
    first_avg = sum(losses[:w]) / w
    last_avg = sum(losses[-w:]) / w
    ratio = last_avg / first_avg if first_avg > 0 else float("nan")
    gb = 1024 ** 3
    peak_alloc = torch.cuda.max_memory_allocated() / gb
    peak_reserved = torch.cuda.max_memory_reserved() / gb

    criteria = {
        "끝까지_돎": state == "done" and len(losses) == steps,
        "NaN_없음": not nan_steps,
        "끝_손실_처음의_50%_이하": bool(ratio <= lim["final_over_initial_max"]),
        "최대_VRAM_2GB_이하": bool(peak_reserved <= lim["max_vram_gb"]),
        "10분_이내": bool(elapsed <= timeout),
    }
    success = all(criteria.values())
    if state == "done" and not success:
        state = "failed"

    metrics = {
        "experiment_id": cfg["experiment_id"], "state": state, "success": success, "criteria": criteria,
        "steps_done": len(losses), "steps_planned": steps,
        "loss_first_step": losses[0], "loss_last_step": losses[-1],
        "loss_first_avg": first_avg, "loss_last_avg": last_avg, "loss_window_steps": w,
        "loss_ratio_last_over_first_avg": ratio,
        "nan_steps": nan_steps, "grad_scaler_skips": scale_skips, "final_loss_scale": scaler.get_scale(),
        "peak_vram_allocated_gb": round(peak_alloc, 4), "peak_vram_reserved_gb": round(peak_reserved, 4),
        "elapsed_sec": round(elapsed, 2), "sec_per_100_steps": [round(s, 2) for s in per100],
        "n_params": n_params, "env": env, "git": git, "overlap_check": overlap,
        "weights_saved": False,
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "losses.json").write_text(json.dumps([round(v, 6) for v in losses]), encoding="utf-8")
    status_path.write_text(json.dumps({"state": state, "started": run_cfg["run"]["started"],
                                       "ended": time.strftime("%Y-%m-%d %H:%M:%S"), "pid": os.getpid()}),
                           encoding="utf-8")
    say(f"끝: 상태 {state}, 성공 {success}, 손실 {first_avg:.4f} -> {last_avg:.4f} (비율 {ratio:.3f}), "
        f"최대 VRAM 할당 {peak_alloc:.3f}GB / 예약 {peak_reserved:.3f}GB, {elapsed:.1f}초")
    log.close()

    if write_plot:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(6, 3.5), dpi=120)
            ax.plot(range(1, len(losses) + 1), losses, lw=1.2, color="#2a6f97")
            ax.set_xlabel("step")
            ax.set_ylabel("BCE loss")
            ax.set_title("E000 smoke run (random sky/terrain masks, fp16)")
            ax.grid(alpha=0.3)
            fig.tight_layout()
            fig.savefig(out_dir / "loss.png")
            plt.close(fig)
        except Exception as e:  # 그림은 있으면 좋은 것. 실패해도 결과는 그대로
            print(f"손실 그림 못 만듦: {e}")
    return metrics


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="E000 시험 학습")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--steps", type=int, default=None)
    a = ap.parse_args(argv)
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    m = run(cfg, Path(a.out), steps=a.steps)
    return 0 if m["success"] else 1


if __name__ == "__main__":
    sys.exit(main())
