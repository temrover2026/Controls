# lg290p.py - read NMEA sentences from the LG290P GPS on a Pico UART (MicroPython).
#
# The receiver streams NMEA text (GGA, RMC, VTG, GSA, GSV, ... at 10 Hz) on its UART. This class
# collects the bytes without blocking, splits them into lines, and returns only sentences whose
# checksum is correct, so a half-received or garbled line is never forwarded.
#
# It can also write bytes to the receiver: RTCM corrections forwarded by the LattePanda (RTK), or
# configuration commands. The LG290P accepts RTCM on the same UART it outputs NMEA on.

from machine import UART, Pin


def nmea_checksum_ok(line):
    """True for a complete '$....*hh' sentence whose XOR checksum matches."""
    if len(line) < 9 or line[0] != "$" or "*" not in line:
        return False
    body, _, given = line[1:].partition("*")
    value = 0
    for ch in body:
        value ^= ord(ch)
    return given[:2].upper() == "%02X" % value


class LG290P:
    def __init__(self, uart_id, tx_pin, rx_pin, baud, rx_buffer=4096):
        self.uart = UART(uart_id, baudrate=baud, tx=Pin(tx_pin), rx=Pin(rx_pin), rxbuf=rx_buffer)
        self._partial = b""             # bytes of a line that has not ended yet
        self.bytes_in = 0               # counters for the status packet
        self.sentences = 0
        self.bad = 0
        self.last_gga = None            # latest valid GGA, for the status packet

    def read_sentences(self):
        """All complete, valid NMEA sentences received since the last call (list of str)."""
        waiting = self.uart.any()
        if not waiting:
            return []
        data = self.uart.read(waiting)
        if not data:
            return []
        self.bytes_in += len(data)
        data = self._partial + data
        lines = data.split(b"\n")
        self._partial = lines.pop()             # last piece has no newline yet
        if len(self._partial) > 512:            # never grow without limit on binary noise
            self._partial = b""
        out = []
        for raw in lines:
            try:
                line = raw.decode().strip()
            except UnicodeError:
                self.bad += 1
                continue
            if not line:
                continue
            if nmea_checksum_ok(line):
                out.append(line)
                self.sentences += 1
                if line[3:6] == "GGA":
                    self.last_gga = line
            else:
                self.bad += 1
        return out

    def write(self, data):
        """Send bytes to the receiver (RTCM corrections or commands)."""
        self.uart.write(data)

    def fix_summary(self):
        """(fix quality, satellites) from the latest GGA, or (None, None)."""
        if not self.last_gga:
            return None, None
        f = self.last_gga.split(",")
        try:
            return int(f[6] or 0), int(f[7] or 0)
        except (ValueError, IndexError):
            return None, None
