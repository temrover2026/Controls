#!/usr/bin/env python3
"""Laptop tool: save one Pico recording as a tidy "attempt" folder (CSV + PNG + info).

    python3 tools/save_attempt.py <fetched slots folder> <output folder> [--slot new|old] [--name PREFIX]

    e.g. python3 tools/save_attempt.py ~/imu_data/picoTX_20261123_155115_slots \\
                                       ~/imu_data/2026-11-23_attempt_1_TX --name 2026-11-23_attempt_1_TX

Writes, in the output folder (PREFIX defaults to the folder name):
  PREFIX_imu_data.csv          all IMU data in readable units: time, accelerometer (m/s^2, magnitude,
                               tilt), calibrated gyro (deg/s), calibrated magnetometer (uT, magnitude),
                               and the magnetometer, gyro and Kalman headings (deg, 0-360)
  PREFIX_pico_raw_record.csv   the slot file exactly as the Pico wrote it (m/s^2, rad/s, T)
  PREFIX_kalman_heading.png    Kalman heading plot
  PREFIX_imu_sensors.png       gyro, magnetometer, accelerometer plot
  PREFIX_tilt.png              roll and pitch plot (tilt.py)
  PREFIX_info.txt              board, length, units, how it ended and a short summary
"""

import argparse
import csv
import json
import os
import shutil
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plot_pico_results as p   # noqa: E402


def save_attempt(src, dst, slot="new", prefix=None, open_plots=True):
    src, dst = os.path.expanduser(src), os.path.expanduser(dst)
    prefix = prefix or os.path.basename(os.path.normpath(dst))
    os.makedirs(dst, exist_ok=True)
    state = json.load(open(os.path.join(src, "slots.json")))
    info = state.get(slot, {})
    board = state.get("board", os.path.basename(os.path.normpath(src)).split("_")[0])
    rec = p.load(os.path.join(src, "slot_%s.csv" % slot))
    t = rec["t"]
    mag_rad = np.arctan2(rec["mag_y"], rec["mag_x"])
    gyro_h = np.degrees(mag_rad[0] + np.concatenate([[0], np.cumsum(rec["gyro_z"][1:] * np.diff(t))])) % 360
    kal = np.degrees(p.kalman_heading(t, rec["gyro_z"], mag_rad)) % 360
    a = np.sqrt(rec["accel_x"] ** 2 + rec["accel_y"] ** 2 + rec["accel_z"] ** 2)
    B = np.sqrt(rec["mag_x"] ** 2 + rec["mag_y"] ** 2 + rec["mag_z"] ** 2)
    tilt = np.degrees(np.arccos(np.clip(rec["accel_z"] / a, -1, 1)))

    # 1. All IMU data in one CSV, readable units
    cols = [("time_s", t),
            ("accel_x_ms2", rec["accel_x"]), ("accel_y_ms2", rec["accel_y"]), ("accel_z_ms2", rec["accel_z"]),
            ("accel_magnitude_ms2", a), ("tilt_deg", tilt),
            ("gyro_x_dps", np.degrees(rec["gyro_x"])), ("gyro_y_dps", np.degrees(rec["gyro_y"])),
            ("gyro_z_dps", np.degrees(rec["gyro_z"])),
            ("mag_x_uT", rec["mag_x"] * 1e6), ("mag_y_uT", rec["mag_y"] * 1e6), ("mag_z_uT", rec["mag_z"] * 1e6),
            ("mag_magnitude_uT", B * 1e6),
            ("mag_heading_deg", np.degrees(mag_rad) % 360), ("gyro_heading_deg", gyro_h), ("kalman_heading_deg", kal)]
    with open(os.path.join(dst, prefix + "_imu_data.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([c for c, _ in cols])
        for i in range(len(t)):
            w.writerow(["%.4g" % v[i] if np.isfinite(v[i]) else "" for _, v in cols])
    # 2. The file as the Pico wrote it
    shutil.copy(os.path.join(src, "slot_%s.csv" % slot), os.path.join(dst, prefix + "_pico_raw_record.csv"))
    # 3. Plots
    title = "%s - %s recording #%s, %d rows, %.0f s" % (prefix, board, info.get("seq", "?"), len(t), t[-1])
    tmp = os.path.join(dst, "_attempt.csv")
    shutil.copy(os.path.join(src, "slot_%s.csv" % slot), tmp)
    images = p.plot_log(dst, "_attempt.csv", title)
    os.remove(tmp)
    names = []
    for img in images:                                  # _kalman, _sensors and (newer plotter) _tilt images
        kind = {"kalman": "_kalman_heading.png", "sensors": "_imu_sensors.png",
                "tilt": "_tilt.png"}.get(img.rsplit("_", 1)[-1].replace(".png", ""), "_" + os.path.basename(img))
        new = os.path.join(dst, prefix + kind)
        os.replace(img, new)
        names.append(new)
    # 4. Summary
    moving = np.degrees(np.abs(np.vstack([rec["gyro_x"], rec["gyro_y"], rec["gyro_z"]]))).max(0) > 5
    reason = {"power lost": "power lost (unplugged or power bank off)", "size": "slot full (complete)",
              "stopped": "stopped by a laptop connection"}.get(info.get("reason"), info.get("reason", "?"))
    valid = kal[np.isfinite(kal)]
    text = ("%s\n"
            "Board: %s (Pico H + Pimoroni ICM-20948)\n"
            "Recording #%s from slot_%s, %d rows, %.1f s at %.1f Hz, gaps > 0.3 s: %d\n"
            "Ended by: %s\n"
            "Data: accelerometer as measured; gyro and magnetometer calibrated on the Pico with its own calibration\n"
            "Headings (deg, anticlockwise +, 0-360): mag = atan2(mag_y, mag_x); gyro = gyro z integrated from\n"
            "      the first mag heading; kalman = Controls HeadingKalmanFilter, gyro-weighted rover settings\n"
            "Summary: |a| %.2f m/s^2, tilt median %.0f deg, moving %.0f%% of the time, |B| %.1f +- %.1f uT,\n"
            "         Kalman heading start %.0f deg, end %.0f deg\n"
            "Files:\n"
            "  %s_imu_data.csv         all data in readable units + headings\n"
            "  %s_pico_raw_record.csv  the file as the Pico wrote it (m/s^2, rad/s, T)\n"
            "  %s_kalman_heading.png   Kalman heading plot\n"
            "  %s_imu_sensors.png      gyro, magnetometer, accelerometer plot\n"
            "  %s_tilt.png             roll and pitch plot\n"
            % (prefix, board, info.get("seq", "?"), slot, len(t), t[-1], (len(t) - 1) / t[-1],
               (np.diff(t) > 0.3).sum(), reason, a.mean(), np.median(tilt), 100 * moving.mean(),
               B.mean() * 1e6, B.std() * 1e6, valid[0] if len(valid) else np.nan,
               valid[-1] if len(valid) else np.nan, prefix, prefix, prefix, prefix, prefix))
    with open(os.path.join(dst, prefix + "_info.txt"), "w") as f:
        f.write(text)
    print(text)
    if open_plots:
        p.open_images(names)
    return names


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("src")
    parser.add_argument("dst")
    parser.add_argument("--slot", choices=("new", "old"), default="new")
    parser.add_argument("--name", help="file name prefix (default: the output folder name)")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    save_attempt(args.src, args.dst, args.slot, args.name, not args.no_open)
