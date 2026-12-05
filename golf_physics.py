"""Python port of the OpenShotGolf ball model (Physics/Aerodynamics.gd, BallPhysics.gd and Player/ball.gd).

The drag and lift tables are read straight from the .gd files in OpenShotGolf-main/Physics/LookupTables, so the
flight uses the same data as the game. Axes follow the game: x downrange, y up, z to the right of the target.
While the ball rolls it is kept on the floor instead of re-running the bounce model every frame.
"""
import math
import re
from bisect import bisect_right
from pathlib import Path

import numpy as np

MASS = 0.04592623
RADIUS = 0.021335
AREA = math.pi * RADIUS * RADIUS
INERTIA = 0.4 * MASS * RADIUS * RADIUS
GRAVITY = 9.80665
FLOOR = RADIUS  # ball-centre height when resting on the ground

GRASS_VISCOSITY = 0.035
ROLLING_FRICTION = 0.18
KINETIC_FRICTION = 0.42
FRICTION_BLEND_SPEED = 15.0
TANGENT_VEL_THRESHOLD = 0.05
RPM_TO_RAD = 0.10472
MPH_TO_MS = 0.44704
RE_SWITCH = 126000.0


def _block(text, name):
    m = re.search(rf"var\s+{name}\s*:[^=]*=\s*\[", text)
    depth = 0
    for i in range(m.end() - 1, len(text)):
        depth += (text[i] == "[") - (text[i] == "]")
        if depth == 0:
            return text[m.end():i]
    raise ValueError(f"unterminated array {name}")


def _numbers(s):
    return [float(x) for x in re.findall(r"-?\d+\.?\d*(?:[eE][-+]?\d+)?", s)]


def _array(text, name):
    inner = _block(text, name)
    rows = re.findall(r"\[([^\[\]]*)\]", inner)
    return [_numbers(r) for r in rows] if rows else _numbers(inner)


def _interp(x, xs, ys):
    """Linear interpolation that holds the end values off the table."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = bisect_right(xs, x)
    return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])


def _low_re(table, re_, spin):
    re_values, spin_rows, data_rows = table
    if re_ <= re_values[0]:
        return _interp(spin, spin_rows[0], data_rows[0])
    if re_ >= re_values[-1]:
        return _interp(spin, spin_rows[-1], data_rows[-1])
    i = bisect_right(re_values, re_)
    a = _interp(spin, spin_rows[i - 1], data_rows[i - 1])
    b = _interp(spin, spin_rows[i], data_rows[i])
    return a + (b - a) * (re_ - re_values[i - 1]) / (re_values[i] - re_values[i - 1])


def _high_re(table, spin):
    spins, data = table
    if spin <= spins[0]:
        return data[0]
    if spin >= spins[-1]:
        return data[-1]
    i = bisect_right(spins, spin)
    lo, hi = data[i - 1], data[i]
    if abs(lo - hi) < 0.001:
        return lo
    w = (spin - spins[i - 1]) / (spins[i] - spins[i - 1])
    return hi ** w * lo ** (1 - w)  # table is on a log scale


def viscosity(temp_c):
    """Dynamic viscosity of air (Sutherland), as in Aerodynamics.SetDynamicViscosity."""
    t = temp_c + 273.15
    return 1.716e-05 * (t / 273.15) ** 1.5 * (273.15 + 198.72) / (t + 198.72)


def _bounce(vel, omega):
    """Ball.bounce() for a flat floor (normal = +y); returns the new velocity and spin."""
    normal = np.array([0.0, 1.0, 0.0])
    speed = float(np.linalg.norm(vel))
    cross = np.cross(normal, vel)
    if speed < 1e-9 or np.linalg.norm(cross) < 1e-9:
        return np.array([vel[0], -vel[1] * 0.3, vel[2]]), omega
    local_y = cross / np.linalg.norm(cross)
    local_x = np.cross(local_y, normal)
    local_x /= np.linalg.norm(local_x)
    local_z = normal
    theta_1 = math.acos(max(-1.0, min(1.0, float(np.dot(normal, -vel)) / speed)))
    theta_c = 15.4 * speed * theta_1 / 18.6 / 44.4

    if theta_1 > 1.0:  # skimming shot
        normal_vel = np.dot(vel, normal) * normal * 0.5
        orth_vel = (vel - np.dot(vel, normal) * normal) * 0.7
        return -normal_vel + orth_vel, omega * 0.5

    def rotate(v, axis, a):
        return v * math.cos(a) + np.cross(axis, v) * math.sin(a) + axis * np.dot(axis, v) * (1 - math.cos(a))

    local_x_i = rotate(local_x, local_y, theta_c)
    local_z_i = rotate(local_z, local_y, theta_c)
    vel1_iz = abs(float(np.dot(vel, -local_z_i)))
    e = 0.12 if vel1_iz > 20.0 else 0.510 - 0.0375 * vel1_iz + 0.000903 * vel1_iz * vel1_iz
    vel2_iz = e * speed * math.cos(theta_1 - theta_c)
    vel2_ix = (5.0 * speed * math.sin(theta_1 - theta_c) - 2.0 * RADIUS * float(np.dot(omega, -local_y))) / 7.0
    vel2_iy = -2.0 * RADIUS * float(np.dot(omega, local_x)) / 7.0
    new_vel = vel2_iz * local_z_i + vel2_ix * local_x_i + vel2_iy * local_y
    new_omega = (np.sign(np.dot(omega, local_y)) * abs(vel2_ix / RADIUS) * local_y
                 + np.sign(np.dot(omega, local_x)) * abs(vel2_iy / RADIUS) * local_x
                 + np.dot(omega, local_z) * local_z)
    return new_vel, new_omega


class BallModel:
    def __init__(self, physics_folder):
        folder = Path(physics_folder) / "LookupTables"
        try:
            read = lambda name: (folder / name).read_text(encoding="utf-8")
            cd_low, cl_low = read("cd_data_low_re.gd"), read("cl_data_low_re.gd")
            cd_high, cl_high = read("cd_data_hi_re.gd"), read("cl_data_hi_re.gd")
        except OSError as e:
            raise FileNotFoundError(f"The golf physics tables were not found in {folder}") from e
        self.cd_low = (_array(cd_low, "reValues"), _array(cd_low, "spinValues"), _array(cd_low, "data"))
        self.cl_low = (_array(cl_low, "reValues"), _array(cl_low, "spinValues"), _array(cl_low, "data"))
        self.cd_high = (_array(cd_high, "spinValues"), _array(cd_high, "data"))
        self.cl_high = (_array(cl_high, "spinValues"), _array(cl_high, "data"))

    def cd(self, re_, spin):
        return _high_re(self.cd_high, spin) if re_ > RE_SWITCH else _low_re(self.cd_low, re_, spin)

    def cl(self, re_, spin):
        return _high_re(self.cl_high, spin) if re_ > RE_SWITCH else _low_re(self.cl_low, re_, spin)

    def _air_accel(self, v, w, rho, mu):
        vx, vy, vz = v
        wx, wy, wz = w
        speed = math.sqrt(vx * vx + vy * vy + vz * vz)
        if speed < 1e-6:
            return 0.0, -GRAVITY, 0.0
        wn = math.sqrt(wx * wx + wy * wy + wz * wz)
        re_ = rho * speed * 2.0 * RADIUS / mu
        spin = wn * RADIUS / speed
        k = 0.5 * rho * AREA / MASS
        drag = k * self.cd(re_, spin) * speed
        ax, ay, az = -drag * vx, -drag * vy - GRAVITY, -drag * vz
        if wn > 0.1:
            m = k * self.cl(re_, spin) * speed / wn
            ax += m * (wy * vz - wz * vy)
            ay += m * (wz * vx - wx * vz)
            az += m * (wx * vy - wy * vx)
        return ax, ay, az

    @staticmethod
    def _ground_accel(v, w):
        """Grass drag and friction on a flat floor, from BallPhysics.CalculateGroundForces."""
        vx, vy, vz = v
        wx, _, wz = w
        drag = -6.0 * math.pi * RADIUS * GRASS_VISCOSITY
        fx, fz = drag * vx, drag * vz
        cx, cz = vx - wz * RADIUS, vz + wx * RADIUS  # contact-point velocity
        tangent = math.hypot(cx, cz)
        if tangent >= 0.01:
            weight = -GRAVITY * MASS
            if tangent < TANGENT_VEL_THRESHOLD:
                ball_tan = math.hypot(vx, vz)
                if ball_tan >= 0.01:
                    fx += vx / ball_tan * ROLLING_FRICTION * weight
                    fz += vz / ball_tan * ROLLING_FRICTION * weight
            else:
                speed = math.sqrt(vx * vx + vy * vy + vz * vz)
                if speed < FRICTION_BLEND_SPEED:
                    b = (speed / FRICTION_BLEND_SPEED) ** 2
                    mu = ROLLING_FRICTION + (KINETIC_FRICTION - ROLLING_FRICTION) * b
                else:
                    mu = KINETIC_FRICTION
                fx += cx / tangent * mu * weight
                fz += cz / tangent * mu * weight
        return fx / MASS, -GRAVITY, fz / MASS

    def simulate(self, speed_mph, vla_deg, hla_deg, spin_rpm, axis_deg, density=1.2, temp_c=20.0,
                 dt=1 / 120, t_max=40.0):
        """Flies one shot until it stops; returns time and position arrays (metres) plus summary figures."""
        mu = viscosity(temp_c)
        v0 = speed_mph * MPH_TO_MS
        vla, hla, axis = math.radians(vla_deg), math.radians(hla_deg), math.radians(axis_deg)
        v = [v0 * math.cos(vla) * math.cos(hla), v0 * math.sin(vla), v0 * math.cos(vla) * math.sin(hla)]
        spin = spin_rpm * RPM_TO_RAD
        w = [0.0, -spin * math.sin(axis), spin * math.cos(axis)]  # backspin about z, tilted by the spin axis
        x, y, z = 0.0, FLOOR, 0.0
        air_decay = 8.0 * math.pi * mu * RADIUS ** 3 / INERTIA
        grass_decay = 8.0 * math.pi * GRASS_VISCOSITY * RADIUS ** 3 / INERTIA
        ts, xs, ys, zs = [0.0], [x], [y], [z]
        t, on_ground, calc_ground, landing = 0.0, False, False, None
        while t < t_max:
            was_on_ground = on_ground
            ax, ay, az = self._ground_accel(v, w) if calc_ground else self._air_accel(v, w, density, mu)
            decay = grass_decay if calc_ground else air_decay
            v[0] += ax * dt
            v[1] += ay * dt
            v[2] += az * dt
            w = [c * (1.0 - decay * dt) for c in w]
            ny = y + v[1] * dt
            if ny <= FLOOR:
                if v[1] < -0.5:  # a real impact: run the bounce model
                    frac = (y - FLOOR) / (y - ny) if y > ny else 0.0
                    x, z = x + v[0] * dt * frac, z + v[2] * dt * frac
                    new_v, new_w = _bounce(np.array(v), np.array(w))
                    v, w = list(map(float, new_v)), list(map(float, new_w))
                    if landing is None:
                        landing = (t + dt * frac, x, z)
                else:  # rolling contact
                    x, z = x + v[0] * dt, z + v[2] * dt
                    v[1] = 0.0
                y, on_ground = FLOOR, True
            else:
                x, y, z, on_ground = x + v[0] * dt, ny, z + v[2] * dt, False
            calc_ground = was_on_ground and on_ground
            t += dt
            ts.append(t)
            xs.append(x)
            ys.append(y)
            zs.append(z)
            if on_ground and math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) < 0.1:
                break
        xs, ys, zs = np.array(xs), np.array(ys), np.array(zs)
        if landing is None:
            landing = (t, xs[-1], zs[-1])
        return dict(t=np.array(ts), x=xs, y=ys, z=zs, flight_s=landing[0],
                    carry_m=math.hypot(landing[1], landing[2]), lateral_m=landing[2],
                    total_m=math.hypot(xs[-1], zs[-1]), apex_m=float(ys.max() - FLOOR))
