"""매칭 코드 테스트: 정답을 아는 합성 하늘선 (실데이터 없이)."""

import numpy as np

from ml.proto0.skyline_match import (Camera, CompassPrior, MatchConfig, RidgeInput, angle_diff, cost_at,
                                     match_skyline, render_photo_skyline, ridge_distance_map,
                                     ridge_inlier_ratio, truth_in_prior_window)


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


def test_compass_window_inside_and_outside():
    """나침반 창이 정답을 포함하면 정답을 찾고, 창 밖이면 답이 창 안에 머물며 '정답이 창 밖'임이 표시됨 (E002)."""
    az, el = synth_ref(3)
    yaw, hfov, pitch, roll = 101.7, 60.0, 1.0, -0.5
    cam = Camera(800, 600, hfov, yaw, pitch, roll)
    y, valid = render_photo_skyline(cam, az, el)
    # 나침반이 12° 틀림, 창 ±30°: 정답이 창 안 -> 찾음
    good = CompassPrior(compass_deg=yaw + 12.0, mode="window", window_deg=30.0)
    res = match_skyline(y, valid, 800, 600, hfov, pitch, roll, az, el, MatchConfig(), prior=good)
    assert truth_in_prior_window(yaw, good)
    assert abs(angle_diff(res.yaw_deg, yaw)) < 0.05, res
    assert not res.prior_edge
    # 나침반이 100° 틀림, 창 ±30°: 정답이 창 밖 -> 답은 창 안(틀림), 표시됨, 전 방향 1단계 최선은 정답 근처
    bad = CompassPrior(compass_deg=yaw - 100.0, mode="window", window_deg=30.0)
    res = match_skyline(y, valid, 800, 600, hfov, pitch, roll, az, el, MatchConfig(), prior=bad)
    assert not truth_in_prior_window(yaw, bad)
    assert abs(angle_diff(res.yaw_deg, bad.compass_deg)) <= 30.0 + 1e-6
    assert abs(angle_diff(res.global_coarse_yaw, yaw)) < 1.0
    assert res.coarse_ratio > 1.0


def test_ridges_resolve_ambiguous_skyline():
    """하늘선이 180° 주기라 정답과 반대 방향이 똑같이 맞는 장면에서, 한쪽에만 있는 능선을 쓰면 정답을 찾음 (E003)."""
    n = 3600
    az = np.arange(n) * 0.1
    el = -0.5 + 0.3 * np.sin(np.radians(2 * az)) + 0.15 * np.sin(np.radians(6 * az) + 1.0)  # 180° 주기
    # 기준 능선: 방위 40~140° 에만 있는 한 겹 (하늘선 아래 약 3°)
    m = (az >= 40) & (az <= 140)
    r_az = az[m]
    r_el = -3.5 + 0.6 * np.sin(np.radians(5 * r_az))
    rmap = ridge_distance_map(r_az, r_el, 0.1, n, 3.0, -30.0, 0.02, 1.0)
    yaw, hfov, pitch, roll = 90.0, 60.0, 0.5, -0.3
    cam = Camera(800, 600, hfov, yaw, pitch, roll)
    y, valid = render_photo_skyline(cam, az, el)
    x_r, y_r = cam.dir_to_pixel(r_az, r_el)
    ok = np.isfinite(x_r) & (x_r >= 0) & (x_r < 800) & (y_r >= 0) & (y_r < 600)
    ridge = RidgeInput(x_r[ok], y_r[ok], rmap, weight=1.0, tau_deg=0.5)
    cfg = MatchConfig()
    # 하늘선만: 정답과 반대 방향의 비용이 같음 (모호)
    c_true = cost_at(y, valid, 800, 600, yaw, hfov, pitch, roll, az, el, cfg)
    c_opp = cost_at(y, valid, 800, 600, yaw + 180.0, hfov, pitch, roll, az, el, cfg)
    assert abs(c_true - c_opp) < 1e-9
    # 능선을 더하면 반대 방향 비용이 커지고, 매칭이 정답을 찾음
    assert cost_at(y, valid, 800, 600, yaw + 180.0, hfov, pitch, roll, az, el, cfg, ridge=ridge) > \
        cost_at(y, valid, 800, 600, yaw, hfov, pitch, roll, az, el, cfg, ridge=ridge) + 0.01
    res = match_skyline(y, valid, 800, 600, hfov, pitch, roll, az, el, cfg, ridge=ridge)
    assert abs(angle_diff(res.yaw_deg, yaw)) < 0.1, res
    # 능선 점이 없으면 하늘선만과 같은 결과 (연무로 능선이 다 빠진 경우 나빠지지 않음)
    empty = RidgeInput(np.zeros(0), np.zeros(0), rmap)
    r0 = match_skyline(y, valid, 800, 600, hfov, pitch, roll, az, el, cfg)
    r1 = match_skyline(y, valid, 800, 600, hfov, pitch, roll, az, el, cfg, ridge=empty)
    assert r0.yaw_deg == r1.yaw_deg and r0.cost == r1.cost


def test_ridge_confidence_gate():
    """E004: 진짜 능선이면 일치 비율이 높아 능선 결과를 쓰고, 가짜 능선(무작위 점)뿐이면 비율이 낮아 하늘선만 결과로 돌아감."""
    from ml.proto0.run_e004 import gated_err
    n = 3600
    az = np.arange(n) * 0.1
    el = -0.5 + 0.3 * np.sin(np.radians(2 * az)) + 0.15 * np.sin(np.radians(6 * az) + 1.0)
    m = (az >= 40) & (az <= 140)
    r_az, r_el = az[m], -3.5 + 0.6 * np.sin(np.radians(5 * az[m]))
    rmap = ridge_distance_map(r_az, r_el, 0.1, n, 3.0, -30.0, 0.02, 1.0)
    yaw, hfov, pitch, roll = 90.0, 60.0, 0.5, -0.3
    cam = Camera(800, 600, hfov, yaw, pitch, roll)
    y, valid = render_photo_skyline(cam, az, el)
    cfg = MatchConfig()
    x_r, y_r = cam.dir_to_pixel(r_az, r_el)
    ok = np.isfinite(x_r) & (x_r >= 0) & (x_r < 800) & (y_r >= 0) & (y_r < 600)
    good = RidgeInput(x_r[ok], y_r[ok], rmap, weight=1.0, tau_deg=0.3, in_refine=False)
    res = match_skyline(y, valid, 800, 600, hfov, pitch, roll, az, el, cfg, ridge=good)
    q_good = ridge_inlier_ratio(y, valid, 800, 600, res.yaw_deg, res.hfov_deg, res.pitch_deg, res.roll_deg,
                                az, el, cfg, good)
    rng = np.random.default_rng(5)
    fake = RidgeInput(rng.uniform(0, 800, 200), rng.uniform(450, 600, 200), rmap, weight=1.0, tau_deg=0.3,
                      in_refine=False)
    res_f = match_skyline(y, valid, 800, 600, hfov, pitch, roll, az, el, cfg, ridge=fake)
    q_fake = ridge_inlier_ratio(y, valid, 800, 600, res_f.yaw_deg, res_f.hfov_deg, res_f.pitch_deg, res_f.roll_deg,
                                az, el, cfg, fake)
    assert q_good > 0.9 and q_fake < 0.2, (q_good, q_fake)
    thr = 0.3
    e, use = gated_err(dict(ratio=q_good, err_ridge=0.1, err_sky=180.0), thr)
    assert use and e == 0.1
    e, use = gated_err(dict(ratio=q_fake, err_ridge=150.0, err_sky=2.0), thr)
    assert not use and e == 2.0
    assert ridge_inlier_ratio(y, valid, 800, 600, yaw, hfov, pitch, roll, az, el, cfg,
                              RidgeInput(np.zeros(0), np.zeros(0), rmap)) == 0.0
