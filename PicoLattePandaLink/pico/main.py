# main.py - Pico H -> LattePanda link: sends IMU and GPS data over Ethernet (UDP).
#
# Runs at power-on (MicroPython runs main.py at boot). Replaces RaspTestSeparate's main.py on a board
# that is wired to the LattePanda; the IMU driver, calibration and settings files are reused from
# RaspTestSeparate (icm20948.py, calibration.py, magfit.py, util.py, config.py stay on the Pico).
#
# Every loop pass:
#   - GPS: forward every valid NMEA sentence from the LG290P   -> {"type": "nmea", ...}
#   - IMU: at link_config.IMU_HZ, one calibrated sample          -> {"type": "imu", ...}
#   - once a second: board health                               -> {"type": "status", ...}
#   - RTCM: any UDP packet sent TO the Pico (port PICO_PORT) is written to the LG290P, so the
#     LattePanda can later forward RTK corrections to the cart's GPS.
#
# Packets are small JSON objects, one per UDP datagram, to LATTEPANDA_IP:LATTEPANDA_PORT. Each has
#   "b": board name (picoTX / picoRX, from /board_name.txt), "n": packet counter (gaps = lost packets),
#   "ms": the Pico's millisecond clock (no real-time clock; the LattePanda stamps arrival time).
# Units match the rover's ROS topics: acceleration m/s^2, gyro rad/s, magnetic field T.
#
# LED: fast flicker = no Ethernet link, slow blink = sending, 3 quick flashes repeated = IMU failed
# (GPS still sent if the IMU fails, and the other way round).

import json
import time

import network
import socket
from machine import I2C, Pin, SPI

import calibration
import config
import link_config as cfg
import util
from icm20948 import ICM20948
from lg290p import LG290P


def start_ethernet(board):
    """W5500 on SPI0 with a fixed address. Returns the network interface (link may still be down)."""
    spi = SPI(cfg.SPI_ID, baudrate=cfg.SPI_BAUD, sck=Pin(cfg.SPI_SCK), mosi=Pin(cfg.SPI_MOSI),
              miso=Pin(cfg.SPI_MISO))
    nic = network.WIZNET5K(spi, Pin(cfg.SPI_CS), Pin(cfg.W5500_RST))
    nic.active(True)
    ip = cfg.PICO_IPS.get(board, cfg.DEFAULT_PICO_IP)
    # (address, netmask, gateway, DNS): the LattePanda doubles as gateway; nothing is routed anyway
    nic.ifconfig((ip, cfg.NETMASK, cfg.LATTEPANDA_IP, cfg.LATTEPANDA_IP))
    return nic, ip


def start_imu():
    """The ICM-20948 and its calibration, exactly as RaspTestSeparate sets them up. None if it fails."""
    if config.IMU_GROUND_PIN is not None:
        Pin(config.IMU_GROUND_PIN, Pin.OUT, value=0)
        time.sleep_ms(50)
    i2c = I2C(config.I2C_ID, sda=Pin(config.I2C_SDA_PIN), scl=Pin(config.I2C_SCL_PIN), freq=config.I2C_FREQ)
    try:
        return ICM20948(i2c, config.IMU_ADDR, config.MAG_MODE), calibration.Calibration()
    except (OSError, RuntimeError) as exc:
        print("IMU start failed:", exc)
        return None, None


def rounded(values, digits):
    return [round(v, digits) for v in values]


def main():
    board = util.board_name()
    print("PicoLattePandaLink on %s starting" % board)
    nic, ip = start_ethernet(board)
    print("  Ethernet %s -> LattePanda %s:%d" % (ip, cfg.LATTEPANDA_IP, cfg.LATTEPANDA_PORT))

    out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    target = socket.getaddrinfo(cfg.LATTEPANDA_IP, cfg.LATTEPANDA_PORT)[0][-1]
    inbox = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)      # RTCM from the LattePanda
    inbox.bind(socket.getaddrinfo("0.0.0.0", cfg.PICO_PORT)[0][-1])
    inbox.setblocking(False)

    gps = LG290P(cfg.GPS_UART_ID, cfg.GPS_TX_PIN, cfg.GPS_RX_PIN, cfg.GPS_BAUD, cfg.GPS_RX_BUFFER)
    imu, cal = start_imu()
    if imu is None:
        util.led.on()

    counter = 0
    sent = send_errors = imu_errors = rtcm_bytes = 0
    imu_period_us = int(1000000 / cfg.IMU_HZ)
    next_imu = time.ticks_us()
    next_status = time.ticks_ms()
    next_led = time.ticks_ms()

    def send(packet):
        nonlocal counter, sent, send_errors
        counter += 1
        packet["b"], packet["n"], packet["ms"] = board, counter, time.ticks_ms()
        try:
            out.sendto(json.dumps(packet).encode(), target)
            sent += 1
        except OSError:
            send_errors += 1                    # cable out or LattePanda not there: keep going

    while True:
        # 1. GPS: forward every complete NMEA sentence straight away (10 Hz, several per epoch)
        for sentence in gps.read_sentences():
            send({"type": "nmea", "s": sentence})

        # 2. RTCM corrections sent to the Pico go to the LG290P
        try:
            data = inbox.recv(1500)
            if data:
                gps.write(data)
                rtcm_bytes += len(data)
        except OSError:
            pass                                # nothing waiting (non-blocking socket)

        # 3. IMU at a fixed rate
        if imu is not None and time.ticks_diff(time.ticks_us(), next_imu) >= 0:
            next_imu = time.ticks_add(next_imu, imu_period_us)
            if time.ticks_diff(time.ticks_us(), next_imu) > imu_period_us:
                next_imu = time.ticks_add(time.ticks_us(), imu_period_us)   # running late: resync
            try:
                accel, gyro, mag = imu.read_si()
                packet = {"type": "imu", "a": rounded(accel, 4), "g": rounded(cal.apply_gyro(gyro), 6),
                          "m": rounded(cal.apply_mag(mag), 10)}
                if cfg.INCLUDE_RAW:
                    packet["gr"], packet["mr"] = rounded(gyro, 6), rounded(mag, 10)
                send(packet)
            except OSError:
                imu_errors += 1                 # failed I2C read (the driver retries first): skip it

        # 4. Status once a second
        now = time.ticks_ms()
        if time.ticks_diff(now, next_status) >= 0:
            next_status = time.ticks_add(now, int(cfg.STATUS_PERIOD_S * 1000))
            quality, satellites = gps.fix_summary()
            send({"type": "status", "ip": ip, "link": bool(nic.isconnected()), "imu": imu is not None,
                  "imu_cal": bool(cal and cal.complete), "imu_errors": imu_errors,
                  "imu_resets": imu.resets if imu else 0, "gps_bytes": gps.bytes_in,
                  "gps_sentences": gps.sentences, "gps_bad": gps.bad, "fix_quality": quality,
                  "satellites": satellites, "rtcm_bytes": rtcm_bytes, "sent": sent,
                  "send_errors": send_errors})

        # 5. LED: fast flicker without Ethernet link, slow blink while sending
        if imu is not None and time.ticks_diff(now, next_led) >= 0:
            linked = nic.isconnected()
            next_led = time.ticks_add(now, 1000 if linked else 100)
            util.led.toggle()


main()
