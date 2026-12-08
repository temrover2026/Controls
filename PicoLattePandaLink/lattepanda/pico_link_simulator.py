#!/usr/bin/env python3
"""Pretend to be Picos sending IMU, NMEA and status packets, to test pico_link_receiver.py without hardware.

    python3 pico_link_simulator.py --seconds 10 --target 127.0.0.1
Sends from picoTX (RTK fixed) and picoRX (standalone) in the same packet format as pico/main.py.
"""
import argparse, json, math, socket, time


def nmea(body):
    c = 0
    for ch in body:
        c ^= ord(ch)
    return "$%s*%02X" % (body, c)


def gga(quality, sats, hdop):
    return nmea("GNGGA,%s.00,3747.9073,S,14457.6093,E,%d,%02d,%.2f,42.9,M,4.4,M,1.0,0000"
                % (time.strftime("%H%M%S", time.gmtime()), quality, sats, hdop))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5005)
    ap.add_argument("--seconds", type=float, default=10)
    a = ap.parse_args()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    boards = {"picoTX": {"n": 0, "q": 4}, "picoRX": {"n": 0, "q": 1}}
    start = time.time(); next_gps = next_status = start
    while time.time() - start < a.seconds:
        now = time.time()
        for name, b in boards.items():
            def send(p):
                b["n"] += 1
                p.update(b=name, n=b["n"], ms=int((now - start) * 1000))
                s.sendto(json.dumps(p).encode(), (a.target, a.port))
            send({"type": "imu", "a": [0, 0.1, 9.81], "g": [0.0, 0.0, 0.01 * math.sin(now)], "m": [1.2e-5, 2.3e-5, -4.5e-5],
                  "gr": [0.02, -0.01, 0.0], "mr": [3e-5, 1e-5, -6e-5]})
            if now >= next_gps:
                send({"type": "nmea", "s": gga(b["q"], 28, 0.45)})
                send({"type": "nmea", "s": nmea("GNRMC,%s.00,A,3747.9073,S,14457.6093,E,0.01,90.0,081226,,,R,V" % time.strftime("%H%M%S", time.gmtime()))})
            if now >= next_status:
                send({"type": "status", "ip": "10.0.0.1x", "link": True, "imu": True, "fix_quality": b["q"]})
        if now >= next_gps: next_gps += 0.1
        if now >= next_status: next_status += 1.0
        time.sleep(0.02)                                     # 50 Hz IMU


if __name__ == "__main__":
    main()
