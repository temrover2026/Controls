#!/usr/bin/env python3
"""Receive the Picos' IMU and GPS data on the LattePanda: publish ROS 2 topics and write CSV logs.

Each Pico (PicoLattePandaLink/pico/main.py) sends small JSON packets over UDP. This program listens on
one port for all boards and, per board name (picoTX, picoRX, ...), publishes

    /<board>/imu         sensor_msgs/Imu            calibrated gyro (rad/s) + accelerometer (m/s^2)
    /<board>/mag         sensor_msgs/MagneticField  calibrated magnetometer (T)
    /<board>/gps/fix     sensor_msgs/NavSatFix      from the LG290P's GGA sentences
    /<board>/gps/nmea    std_msgs/String            every NMEA sentence as received
    /<board>/status      std_msgs/String            the Pico's health report (JSON, 1 Hz)

<board> is the name in lower case with an underscore: picoTX -> pico_tx. The NavSatFix status and
covariance follow nmea_navsat_driver (status 2 = RTK; covariance 0.02 m x HDOP when RTK fixed, 4 m x HDOP
when float), so tools that read the rover's /gps/fix read these the same way.

CSV logs (one folder per run): ~/pico_link_logs/<date_time>/<board>_imu.csv, <board>_nmea.csv, <board>_status.csv

    source /opt/ros/humble/setup.bash
    python3 pico_link_receiver.py                 # ROS topics + CSV
    python3 pico_link_receiver.py --no-ros        # CSV only (no ROS needed)
    python3 pico_link_receiver.py --port 5005 --log-dir ~/pico_link_logs
"""

import argparse
import csv
import json
import math
import os
import re
import signal
import socket
import time

# nmea_navsat_driver's GGA quality -> (NavSatStatus.status, position error per unit HDOP in m)
GGA_QUALITY = {0: (-1, 1000000.0), 1: (0, 4.0), 2: (1, 0.1), 4: (2, 0.02), 5: (2, 4.0), 9: (2, 3.0)}


def topic_name(board):
    """picoTX -> pico_tx (ROS names must be lower case with underscores)."""
    name = re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", board).lower()
    return re.sub(r"[^a-z0-9_]", "_", name) or "pico"


def parse_gga(sentence):
    """GGA -> dict(lat, lon, alt_ellipsoid, quality, satellites, hdop, age) or None without a position."""
    f = sentence.split("*")[0].split(",")
    if len(f) < 15 or not f[0].endswith("GGA") or not f[2] or not f[4]:
        return None
    try:
        lat = int(f[2][:2]) + float(f[2][2:]) / 60.0
        lon = int(f[4][:3]) + float(f[4][3:]) / 60.0
        return {"lat": -lat if f[3] == "S" else lat, "lon": -lon if f[5] == "W" else lon,
                "alt": float(f[9] or 0) + float(f[11] or 0),        # ellipsoidal, as nmea_navsat_driver
                "quality": int(f[6] or 0), "satellites": int(f[7] or 0), "hdop": float(f[8] or 0),
                "age": float(f[13]) if f[13] else None}
    except ValueError:
        return None


class CsvLogs:
    """Per-board CSV files, opened when a board first appears."""

    COLUMNS = {
        "imu": ["recv_time", "pico_ms", "n", "ax", "ay", "az", "gx", "gy", "gz", "mx", "my", "mz",
                "gx_raw", "gy_raw", "gz_raw", "mx_raw", "my_raw", "mz_raw"],
        "nmea": ["recv_time", "pico_ms", "n", "sentence"],
        "status": ["recv_time", "pico_ms", "n", "json"],
    }

    def __init__(self, folder):
        self.folder = os.path.expanduser(folder)
        os.makedirs(self.folder, exist_ok=True)
        self.files = {}
        self.last_flush = time.time()

    def writer(self, board, kind):
        key = (board, kind)
        if key not in self.files:
            f = open(os.path.join(self.folder, "%s_%s.csv" % (board, kind)), "w", newline="")
            w = csv.writer(f)
            w.writerow(self.COLUMNS[kind])
            self.files[key] = (f, w)
        return self.files[key][1]

    def flush(self):
        if time.time() - self.last_flush > 1.0:
            for f, _ in self.files.values():
                f.flush()
            self.last_flush = time.time()

    def close(self):
        for f, _ in self.files.values():
            f.close()


class RosOutput:
    """ROS 2 publishers per board (created on first packet)."""

    def __init__(self):
        import rclpy
        from rclpy.node import Node
        from sensor_msgs.msg import Imu, MagneticField, NavSatFix, NavSatStatus
        from std_msgs.msg import String
        self.rclpy, self.Imu, self.MagneticField = rclpy, Imu, MagneticField
        self.NavSatFix, self.NavSatStatus, self.String = NavSatFix, NavSatStatus, String
        from rclpy.signals import SignalHandlerOptions
        # Keep Ctrl+C as Python's KeyboardInterrupt: this program never spins, so ROS's own handler
        # would swallow it and the receiver could not be stopped
        rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
        self.node = Node("pico_link_receiver")
        self.pubs = {}

    def pub(self, board, suffix, cls):
        key = (board, suffix)
        if key not in self.pubs:
            self.pubs[key] = self.node.create_publisher(cls, "/%s/%s" % (topic_name(board), suffix), 10)
        return self.pubs[key]

    def stamp(self, header, board, link):
        header.stamp = self.node.get_clock().now().to_msg()
        header.frame_id = "%s_%s" % (topic_name(board), link)

    def imu(self, board, p):
        m = self.Imu()
        self.stamp(m.header, board, "imu_link")
        m.orientation_covariance[0] = -1.0                       # no orientation estimate
        # JSON may turn 0.0 into 0; ROS message fields need floats
        m.linear_acceleration.x, m.linear_acceleration.y, m.linear_acceleration.z = map(float, p["a"])
        m.angular_velocity.x, m.angular_velocity.y, m.angular_velocity.z = map(float, p["g"])
        self.pub(board, "imu", self.Imu).publish(m)
        f = self.MagneticField()
        self.stamp(f.header, board, "imu_link")
        f.magnetic_field.x, f.magnetic_field.y, f.magnetic_field.z = map(float, p["m"])
        self.pub(board, "mag", self.MagneticField).publish(f)

    def nmea(self, board, sentence, gga):
        self.pub(board, "gps/nmea", self.String).publish(self.String(data=sentence))
        if gga is None:
            return
        status, epe = GGA_QUALITY.get(gga["quality"], (0, 4.0))
        m = self.NavSatFix()
        self.stamp(m.header, board, "gps_link")
        m.status.status, m.status.service = status, self.NavSatStatus.SERVICE_GPS
        m.latitude, m.longitude, m.altitude = gga["lat"], gga["lon"], gga["alt"]
        h = (gga["hdop"] * epe) ** 2
        m.position_covariance = [h, 0.0, 0.0, 0.0, h, 0.0, 0.0, 0.0, (2 * gga["hdop"] * epe) ** 2]
        m.position_covariance_type = self.NavSatFix.COVARIANCE_TYPE_APPROXIMATED
        self.pub(board, "gps/fix", self.NavSatFix).publish(m)

    def status(self, board, text):
        self.pub(board, "status", self.String).publish(self.String(data=text))

    def close(self):
        self.node.destroy_node()
        self.rclpy.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=5005, help="UDP port the Picos send to")
    parser.add_argument("--bind", default="0.0.0.0", help="address to listen on (e.g. 10.0.0.2)")
    parser.add_argument("--log-dir", default="~/pico_link_logs")
    parser.add_argument("--no-ros", action="store_true", help="CSV only")
    args = parser.parse_args()

    # Ctrl+C and service stops (SIGTERM) both end the loop cleanly, so the CSV files are closed properly.
    # SIGINT is set explicitly because a program started in the background inherits it ignored.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    run_folder = os.path.join(os.path.expanduser(args.log_dir), time.strftime("%Y%m%d_%H%M%S"))
    logs = CsvLogs(run_folder)
    ros = None if args.no_ros else RosOutput()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((args.bind, args.port))
    sock.settimeout(0.5)
    print("listening on %s:%d, logging to %s%s" % (args.bind, args.port, run_folder,
                                                    "" if ros else " (no ROS)"), flush=True)
    boards = {}                         # board -> counters for the 10 s summary
    last_report = time.time()
    try:
        while True:
            try:
                data, sender = sock.recvfrom(4096)
            except socket.timeout:
                data = None
            now = time.time()
            if data:
                try:
                    p = json.loads(data.decode())
                    board, kind = str(p["b"]), p["type"]
                except (ValueError, KeyError, UnicodeError):
                    continue
                info = boards.setdefault(board, {"from": sender[0], "imu": 0, "nmea": 0, "lost": 0,
                                                 "last_n": None, "fix": None, "sats": None})
                if info["last_n"] is not None and p["n"] > info["last_n"] + 1:
                    info["lost"] += p["n"] - info["last_n"] - 1
                info["last_n"] = p["n"]
                if kind == "imu":
                    info["imu"] += 1
                    raw = (p.get("gr") or [""] * 3) + (p.get("mr") or [""] * 3)
                    logs.writer(board, "imu").writerow([round(now, 4), p["ms"], p["n"], *p["a"], *p["g"], *p["m"], *raw])
                    if ros:
                        ros.imu(board, p)
                elif kind == "nmea":
                    info["nmea"] += 1
                    gga = parse_gga(p["s"]) if p["s"][3:6] == "GGA" else None
                    if gga:
                        info["fix"], info["sats"] = gga["quality"], gga["satellites"]
                    logs.writer(board, "nmea").writerow([round(now, 4), p["ms"], p["n"], p["s"]])
                    if ros:
                        ros.nmea(board, p["s"], gga)
                elif kind == "status":
                    text = json.dumps({k: v for k, v in p.items() if k not in ("b", "n", "ms", "type")})
                    logs.writer(board, "status").writerow([round(now, 4), p["ms"], p["n"], text])
                    if ros:
                        ros.status(board, text)
                logs.flush()
            if now - last_report >= 10:
                for board, i in sorted(boards.items()):
                    names = {0: "no fix", 1: "standalone", 2: "DGPS", 4: "RTK fixed", 5: "RTK float"}
                    print("%-8s from %s: %.0f IMU/s, %.1f NMEA/s, lost %d, GPS %s, %s satellites"
                          % (board, i["from"], i["imu"] / (now - last_report), i["nmea"] / (now - last_report),
                             i["lost"], names.get(i["fix"], i["fix"]), i["sats"]), flush=True)
                    i["imu"] = i["nmea"] = 0
                last_report = now
    except KeyboardInterrupt:
        pass
    finally:
        logs.close()
        if ros:
            ros.close()
        print("logs in", run_folder)


if __name__ == "__main__":
    main()
