"""매칭 코드 테스트: 정답을 아는 합성 하늘선 (실데이터 없이)."""

import numpy as np

from ml.proto0.skyline_match import (Camera, MatchConfig, angle_diff, match_skyline,
                                     render_photo_skyline)


def synth_ref(seed=0, n=3600):
    """매끈한 무작위 360° 하늘선 (여러 주파수 사인 합, 올려본 각 -3~+1° 정도)."""
    rng = np.random.default_rng(seed)
    az = np.arange(n) * (360.0 / n)
    el = np.full(n, -1.0)
    for k in range(1, 40):
        el += rng.normal(0, 0.8 / k) * np.sin(np.radians(az) * k + rng.uniform(0, 2 * np.pi))
    return az, el


def test_camera_roundtrip():
    cam = Camera(800, 600, 63.0, yaw_deg=211.0, pitch_deg=3.0, roll_deg=-2.5)
    x = np.array([10.5, 400.0, 790.2])
    y = np.array([20.0, 300.0, 580.0])
    az, el = cam.pixel_to_dir(x, y)
    x2, y2 = cam.dir_to_pixel(az, el)
    assert np.allclose(x, x2, atol=1e-6) and np.allclose(y, y2, atol=1e-6)


def test_finds_known_rotation_exactly():
    """알려진 방위(yaw)와 롤, 피치로 찍은 하늘선에서, 측정값이 정확하면 방위를 0.05° 안으로 찾음."""
    az, el = synth_ref(1)
    for yaw, hfov, pitch, roll in [(17.3, 55.0, 2.0, -1.5), (250.85, 78.0, -3.0, 1.0)]:
        cam = Camera(800, 600, hfov, yaw, pitch, roll)
        y, valid = render_photo_skyline(cam, az, el)
        res = match_skyline(y, valid, 800, 600, hfov, pitch, roll, az, el, MatchConfig())
        assert abs(angle_diff(res.yaw_deg, yaw)) < 0.05, (yaw, res)


def test_finds_rotation_with_sensor_errors():
    """화각 +4%, 롤 +2.5°, 피치 -1.5° 틀린 측정값을 받아도 탐색으로 방위를 0.5° 안으로 찾음."""
    az, el = synth_ref(2)
    yaw, hfov, pitch, roll = 133.4, 66.0, 1.0, 0.5
    cam = Camera(800, 600, hfov, yaw, pitch, roll)
    y, valid = render_photo_skyline(cam, az, el)
    res = match_skyline(y, valid, 800, 600, hfov * 1.04, pitch - 1.5, roll + 2.5, az, el, MatchConfig())
    assert abs(angle_diff(res.yaw_deg, yaw)) < 0.5, res
