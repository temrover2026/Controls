# PicoLattePandaLink: Pico H IMU + GPS data to the LattePanda over Ethernet

Each Pico H (picoTX, picoRX) reads two sensors and sends their data to the LattePanda over Ethernet:
- its **ICM-20948 IMU**, calibrated with its own calibration files (from `RaspTestSeparate`);
- an **LG290P GPS** on a UART.

On the LattePanda, `pico_link_receiver.py` publishes the data as **ROS 2 topics** and writes **CSV logs**.

```
 Pico H (picoTX)                                        LattePanda (10.0.0.2)
  ICM-20948 --I2C1--+                                    lattepanda/pico_link_receiver.py
  LG290P  --UART0---+-- pico/main.py --W5500--Ethernet--> UDP :5005
                    (10.0.0.10)          (switch)     ├─ ROS 2: /pico_tx/imu, /pico_tx/mag,
 Pico H (picoRX) ... (10.0.0.11) ------------------>  │         /pico_tx/gps/fix, ...
                                                            └─ CSV:   ~/pico_link_logs/<date_time>/
```

## Hardware

**A Pico H has no Ethernet port.** Each board needs either:
- a **WIZnet W5500 Ethernet module** wired to SPI0, as below; or
- a **W5500-EVB-Pico** (a Pico with the W5500 built in, same pins) instead of the Pico H.

The **LattePanda has one Ethernet port.** With two Picos, and the laptop if it's used, connect them all through a **small Ethernet switch**.

| Part | Pico pins | Notes |
|---|---|---|
| ICM-20948 IMU | I2C1: SDA **GP2** (pin 4), SCL **GP3** (pin 5), 3V3 pin 36, GND | as in `RaspTestSeparate` |
| LG290P GPS | UART0: GPS TXD → **GP1** (pin 2), GPS RXD ← **GP0** (pin 1), GND | 460800 baud. Power the GPS board from its own supply. GP0 is only needed for sending it RTK corrections |
| W5500 Ethernet | SPI0: SCK **GP18**, MOSI **GP19**, MISO **GP16**, CS **GP17**, RST **GP20**, 3V3, GND | the W5500-EVB-Pico's own pins |

## Network (fixed addresses, no DHCP)

| Device | Address |
|---|---|
| LattePanda (`Wired connection 1`) | `10.0.0.2/24` |
| Laptop (when connected) | `10.0.0.1` |
| picoTX | `10.0.0.10` |
| picoRX | `10.0.0.11` |
| any other board name | `10.0.0.12` |

- **Which address a Pico uses:** it's chosen from the name in `/board_name.txt` on the board. Change the addresses in `pico/link_config.py`.
- **Ports:** the Picos send to UDP **5005**, and listen on **5006** for RTK corrections.

## Pico set-up

1. **Flash the WIZnet MicroPython build**, which has the Ethernet driver (`network.WIZNET5K`): https://micropython.org/download/W5500_EVB_PICO/. That build is also right for a Pico H with a W5500 module. The board keeps its files, including `/board_name.txt` and `/imu_calibration/`.
2. **Copy the files.** The IMU driver and calibration come from `RaspTestSeparate`; the link files come from `pico/`:
   ```bash
   cd ~/workspace/Controls
   mpremote cp RaspTestSeparate/config.py RaspTestSeparate/icm20948.py RaspTestSeparate/magfit.py \
               RaspTestSeparate/util.py RaspTestSeparate/calibration.py :
   mpremote cp PicoLattePandaLink/pico/link_config.py PicoLattePandaLink/pico/lg290p.py \
               PicoLattePandaLink/pico/main.py :
   ```
   This `main.py` **replaces** the RaspTestSeparate data logger (dual-slot recording) on that board. To go back, copy `RaspTestSeparate/main.py` (and `dualslot.py`, `logger.py`) again.
3. **Calibrate the IMU** if it hasn't been done on this board yet: `RaspTestSeparate/tools/live_calibrate.py`.

At power-on the Pico starts sending straight away. The LED means:

| LED | Meaning |
|---|---|
| fast flicker | no Ethernet link |
| slow blink | sending |
| on solid | the IMU couldn't start (GPS data is still sent) |

## LattePanda set-up and use

```bash
source /opt/ros/humble/setup.bash
python3 ~/workspace/Controls/PicoLattePandaLink/lattepanda/pico_link_receiver.py            # ROS topics + CSV
python3 ~/workspace/Controls/PicoLattePandaLink/lattepanda/pico_link_receiver.py --no-ros   # CSV only
```

Every 10 s it prints one line per board: the rates, lost packets, fix type and satellites.

### ROS 2 topics

`<board>` is the board name in lower case: `pico_tx` or `pico_rx`.

| Topic | Type | Content |
|---|---|---|
| `/<board>/imu` | `sensor_msgs/Imu` | calibrated gyro (rad/s) and accelerometer (m/s²); no orientation |
| `/<board>/mag` | `sensor_msgs/MagneticField` | calibrated magnetometer (T) |
| `/<board>/gps/fix` | `sensor_msgs/NavSatFix` | from the LG290P's GGA: same status and covariance as the rover's `/gps/fix` (status 2 = RTK; about ±1–2 cm when fixed) |
| `/<board>/gps/nmea` | `std_msgs/String` | every NMEA sentence |
| `/<board>/status` | `std_msgs/String` | the Pico's health as JSON: Ethernet link, IMU, GPS bytes and sentences, fix quality, satellites, send errors |

### CSV logs

One folder per run, `~/pico_link_logs/<date_time>/`, with per-board files:

| File | Columns |
|---|---|
| `<board>_imu.csv` | arrival time, Pico ms, packet number, accel x/y/z, calibrated gyro x/y/z, calibrated mag x/y/z, raw gyro x/y/z, raw mag x/y/z |
| `<board>_nmea.csv` | arrival time, Pico ms, packet number, NMEA sentence |
| `<board>_status.csv` | arrival time, Pico ms, packet number, status JSON |

## Packet format (UDP, one JSON object per packet)

Every packet carries:
- `"b"`: board name;
- `"n"`: packet number (a gap means a lost packet);
- `"ms"`: the Pico's millisecond clock (the Pico has no real-time clock).

| `"type"` | Rate | Fields |
|---|---|---|
| `imu` | 50 Hz | `"a"` accel m/s², `"g"` calibrated gyro rad/s, `"m"` calibrated mag T, `"gr"`/`"mr"` raw gyro/mag |
| `nmea` | every sentence (~10 Hz per type) | `"s"`: the sentence |
| `status` | 1 Hz | `"link"`, `"imu"`, `"imu_cal"`, `"gps_sentences"`, `"fix_quality"`, `"satellites"`, `"rtcm_bytes"`, `"sent"`, `"send_errors"`, ... |

**RTK for the cart GPS (prepared):** anything sent to a Pico's UDP port **5006** is written to its LG290P. A later step can forward the GS18's RTCM corrections from the LattePanda to the carts, giving them RTK fixes too.

## Testing without hardware

```bash
python3 lattepanda/pico_link_receiver.py &
python3 lattepanda/pico_link_simulator.py --seconds 20     # pretends to be picoTX (RTK fixed) and picoRX
```

Tested on the laptop with the simulator:
- **Topics:** all ten topics; IMU and magnetometer at about 49 Hz and GPS fix at 10 Hz per board.
- **Fix decoding:** RTK fixed → `status 2`, ±0.9 cm; standalone → `status 0`.
- **Reliability:** no lost packets; the CSV logs are written.
- **Stopping:** Ctrl+C and SIGTERM stop it cleanly.

**Not yet tested on the real Picos:** that needs the W5500 modules and LG290P receivers fitted.
