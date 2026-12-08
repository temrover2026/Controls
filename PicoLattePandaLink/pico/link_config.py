# link_config.py - settings for the Pico H -> LattePanda link (PicoLattePandaLink).
#
# What the Pico does with this: reads its ICM-20948 IMU (calibrated with its own calibration files,
# see RaspTestSeparate) and an LG290P GPS on a UART, and sends both to the LattePanda over Ethernet
# (UDP) through a WIZnet W5500 module. The LattePanda runs lattepanda/pico_link_receiver.py, which
# publishes ROS 2 topics and writes CSV logs.
#
# The IMU pins and calibration paths stay in config.py (copied from RaspTestSeparate).
# Change values here, then copy this file to the Pico again:  mpremote cp link_config.py :

# ---------------------------------------------------------------------------------------------
# Ethernet: WIZnet W5500 on SPI0. These are the W5500-EVB-Pico's own pins, so the same code runs
# on a W5500-EVB-Pico board or on a Pico H with a separate W5500 module wired the same way.
#
#   W5500 module   ->  Pico H
#   SCK            ->  GP18 (physical pin 24)
#   MOSI (MI/SI*)  ->  GP19 (physical pin 25)   *module labels vary: Pico TX -> W5500 MOSI
#   MISO           ->  GP16 (physical pin 21)
#   CS / SCS       ->  GP17 (physical pin 22)
#   RST            ->  GP20 (physical pin 26)
#   3V3 / GND      ->  3V3(OUT) pin 36 / any GND   (INT not used)
#
# MicroPython must be the WIZnet build (it contains network.WIZNET5K):
#   https://micropython.org/download/W5500_EVB_PICO/  - also correct for a Pico H + W5500 module
# ---------------------------------------------------------------------------------------------
SPI_ID = 0
SPI_SCK, SPI_MOSI, SPI_MISO, SPI_CS, W5500_RST = 18, 19, 16, 17, 20
SPI_BAUD = 2000000

# Fixed addresses on the rover's Ethernet (no DHCP between Pico and LattePanda).
# The LattePanda's Ethernet ("Wired connection 1") is 10.0.0.2/24 and the laptop's 10.0.0.1, as in the
# TEM-Rover network plan (direct Ethernet link 10.0.0.x).
# One Ethernet port on the LattePanda: with the laptop AND Picos connected, use a small switch.
PICO_IPS = {"picoTX": "10.0.0.10", "picoRX": "10.0.0.11"}   # by /board_name.txt
DEFAULT_PICO_IP = "10.0.0.12"                               # any other board name
NETMASK = "255.255.255.0"
LATTEPANDA_IP = "10.0.0.2"
LATTEPANDA_PORT = 5005          # the receiver listens here
PICO_PORT = 5006                # the Pico listens here (for RTCM corrections from the LattePanda)

# ---------------------------------------------------------------------------------------------
# GPS: Quectel LG290P on UART0, same receiver and settings as the rover's (NMEA, 460800 baud).
#   LG290P TXD -> GP1 (Pico RX, physical pin 2)
#   LG290P RXD -> GP0 (Pico TX, physical pin 1)   needed only to send it RTCM corrections
#   LG290P GND -> GND; power the LG290P board from its own supply as its datasheet says
# ---------------------------------------------------------------------------------------------
GPS_UART_ID = 0
GPS_TX_PIN, GPS_RX_PIN = 0, 1
GPS_BAUD = 460800
GPS_RX_BUFFER = 4096            # bytes buffered between loop passes (10 Hz NMEA is ~2-3 KB/s)

# ---------------------------------------------------------------------------------------------
# Rates
# ---------------------------------------------------------------------------------------------
IMU_HZ = 50                     # IMU packets per second (the sensor itself runs at 100/125 Hz)
STATUS_PERIOD_S = 1.0           # one status packet per second
INCLUDE_RAW = True              # also send raw gyro / magnetometer next to the calibrated values
