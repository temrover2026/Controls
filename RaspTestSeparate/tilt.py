# tilt.py - vertical changes of the ICM-20948: roll and pitch.
#
# Plain Python using only `math`, so it runs both on the Pico (MicroPython) and on the laptop tools.
# The heading stays horizontal only (gyro z + flat magnetometer, as before); nothing here changes it.
# Roll and pitch are a separate measurement, plotted and saved separately.
#
# Axes are the ICM-20948 accelerometer/gyro axes, z up: lying flat and face up, accel z reads +9.81.
#   roll  = rotation about x (positive: the +y side goes up)
#   pitch = rotation about y (positive: the +x end goes down - the nose dips)

import math

# Complementary filter: how much of each step comes from the integrated gyro (rest from the accel).
# The time constant is about dt * alpha / (1 - alpha): 0.1 s * 0.95 / 0.05 = 1.9 s at 10 Hz.
TILT_ALPHA = 0.95


def accel_roll_pitch(accel):
    """Roll and pitch (rad) from the accelerometer alone. Only right while not accelerating."""
    ax, ay, az = accel
    roll = math.atan2(ay, az)
    pitch = math.atan2(-ax, math.sqrt(ay * ay + az * az))
    return roll, pitch


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


class TiltFilter:
    """Roll and pitch from the gyro (smooth, drifts) corrected by the accelerometer (noisy, no drift).

    update(accel, gyro, t) -> (roll, pitch) in rad. Gyro in rad/s (calibrated), accel in m/s^2.
    """

    def __init__(self, alpha=TILT_ALPHA, max_dt=0.5):
        self.alpha = alpha
        self.max_dt = max_dt
        self.roll = None
        self.pitch = None
        self.t = None

    def update(self, accel, gyro, t):
        acc_roll, acc_pitch = accel_roll_pitch(accel)
        dt = None if self.t is None else t - self.t
        self.t = t
        if self.roll is None or dt is None or not 0.0 < dt <= self.max_dt:
            self.roll, self.pitch = acc_roll, acc_pitch     # Start (or restart after a gap) on the accel
            return self.roll, self.pitch
        gx, gy, gz = gyro
        # Body rates -> roll and pitch rates (Euler angles, roll then pitch)
        cr, sr = math.cos(self.roll), math.sin(self.roll)
        tp = math.tan(self.pitch) if abs(self.pitch) < 1.5 else 0.0
        roll_rate = gx + (sr * gy + cr * gz) * tp
        pitch_rate = cr * gy - sr * gz
        a = self.alpha
        # Blend on the wrapped difference so roll does not jump at +-180 deg (IMU upside down)
        gyro_roll = self.roll + roll_rate * dt
        self.roll = wrap(gyro_roll + (1.0 - a) * wrap(acc_roll - gyro_roll))
        self.pitch = a * (self.pitch + pitch_rate * dt) + (1.0 - a) * acc_pitch
        return self.roll, self.pitch
