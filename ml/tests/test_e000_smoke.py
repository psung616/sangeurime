"""E000 시험 학습 스크립트 테스트: 몇 단계만 돌려 끝까지 도는지, 기록 파일이 생기는지 확인. GPU가 없으면 건너뜀."""

import json

import pytest
import torch

from ml.e000_smoke import DEFAULT_CONFIG, SmallUNet, run


def test_small_unet_shape_and_size():
    m = SmallUNet(base=16, levels=4)
    n = sum(p.numel() for p in m.parameters())
    assert 400_000 < n < 600_000                     # 약 0.5M
    assert m(torch.zeros(1, 3, 64, 64)).shape == (1, 1, 64, 64)


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA GPU 없음")
def test_e000_short_run(tmp_path):
    cfg = json.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))
    m = run(cfg, tmp_path, steps=5, write_plot=False)
    assert m["steps_done"] == 5
    assert m["nan_steps"] == []
    assert m["overlap_check"]["overlap"] == 0
    assert m["weights_saved"] is False
    for name in ("config.json", "metrics.json", "train.log", "status.json"):
        assert (tmp_path / name).exists()
    assert not list(tmp_path.glob("*.pt"))
