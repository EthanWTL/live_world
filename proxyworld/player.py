"""First-person walker: held keys + mouse deltas -> pose, with 2D collision.

The same step() is used live (keys from the browser) and offline (scripted
actions), so recorded trajectories and replays match exactly.
"""
from __future__ import annotations

import math

from .camera import Pose

# browser KeyboardEvent.code -> action
KEYMAP = {
    "KeyW": "fwd", "KeyS": "back", "KeyA": "left", "KeyD": "right",
    "KeyQ": "turn_l", "KeyE": "turn_r", "ArrowLeft": "turn_l", "ArrowRight": "turn_r",
    "ArrowUp": "look_u", "ArrowDown": "look_d", "ShiftLeft": "run", "ShiftRight": "run",
}


class Player:
    def __init__(self, scene, eye=1.6, radius=0.25, walk=1.4, run=2.8, turn=90.0, look=60.0,
                 mouse_deg_per_px=0.15):
        self.scene = scene
        self.eye, self.radius = eye, radius
        self.walk, self.run, self.turn, self.look, self.mouse = walk, run, turn, look, mouse_deg_per_px
        self.reset()

    def reset(self):
        x, z, yaw = self.scene.start_pose()
        self.pose = Pose(x, z, yaw, 0.0, self.eye)
        self.pose.x, self.pose.z = self.resolve(x, z, 0.0)

    def step(self, actions: set, mdx: float, mdy: float, dt: float, t: float):
        """Advance one tick. actions: set of KEYMAP values. Returns the per-tick action record."""
        p = self.pose
        a = lambda k: 1.0 if k in actions else 0.0
        dyaw = (a("turn_r") - a("turn_l")) * self.turn * dt + mdx * self.mouse
        dpitch = (a("look_u") - a("look_d")) * self.look * dt - mdy * self.mouse
        p.yaw = (p.yaw + dyaw + 180.0) % 360.0 - 180.0
        p.pitch = max(-80.0, min(80.0, p.pitch + dpitch))
        fwd, side = a("fwd") - a("back"), a("right") - a("left")
        n = math.hypot(fwd, side)
        x0, z0 = p.x, p.z
        if n > 0:
            v = (self.run if "run" in actions else self.walk) * dt / n
            y = math.radians(p.yaw)
            p.x += v * (fwd * math.sin(y) + side * math.cos(y))
            p.z += v * (fwd * math.cos(y) - side * math.sin(y))
        p.x, p.z = self.resolve(p.x, p.z, t)
        return {"move": [fwd, side], "run": int("run" in actions), "dyaw": round(dyaw, 4),
                "dpitch": round(dpitch, 4), "dx": round(p.x - x0, 5), "dz": round(p.z - z0, 5)}

    def resolve(self, x, z, t):
        """Push a circle of radius r out of solid footprints and keep it inside the scene."""
        r, sc = self.radius, self.scene
        fps = sc.footprints(t)
        for _ in range(3):
            for fp in fps:
                if fp[0] == "circ":
                    _, cx, cz, rr = fp
                    dx, dz = x - cx, z - cz
                    dist, m = math.hypot(dx, dz), r + rr
                    if dist < m:
                        if dist < 1e-6:
                            dx, dz, dist = 1.0, 0.0, 1.0
                        x, z = cx + dx / dist * m, cz + dz / dist * m
                    continue
                _, cx, cz, hx, hz, yaw = fp
                c, s = math.cos(yaw), math.sin(yaw)
                ox, oz = x - cx, z - cz
                lx, lz = ox * c - oz * s, ox * s + oz * c
                qx, qz = max(-hx, min(hx, lx)), max(-hz, min(hz, lz))
                dx, dz = lx - qx, lz - qz
                dist = math.hypot(dx, dz)
                if dist >= r:
                    continue
                if dist < 1e-6:          # center inside the box: leave along the shallow axis
                    if hx - abs(lx) < hz - abs(lz):
                        lx = math.copysign(hx + r, lx)
                    else:
                        lz = math.copysign(hz + r, lz)
                else:
                    lx, lz = qx + dx / dist * r, qz + dz / dist * r
                x, z = cx + lx * c + lz * s, cz - lx * s + lz * c
            if sc.kind in ("room", "area"):
                x = max(r, min(sc.W - r, x))
                z = max(r, min(sc.D - r, z))
        return x, z


def parse_script(text: str, fps: float):
    """Scripted actions -> per-tick action sets. Tokens like  W2  L90  R45  S1  A1.5  D1  U10  J10  P0.5
    (W/S/A/D/P take seconds; L/R/U/J take degrees at the key turn/look speed); 'W+L2' combines."""
    seq = []
    turn, look = 90.0, 60.0
    keyof = {"W": "fwd", "S": "back", "A": "left", "D": "right", "L": "turn_l", "R": "turn_r",
             "U": "look_u", "J": "look_d", "P": None, "X": "run"}
    for tok in text.replace(",", " ").split():
        head, num = tok.rstrip("0123456789."), tok[len(tok.rstrip("0123456789.")):]
        keys = [k for k in head.upper().split("+") if k]
        val = float(num) if num else 1.0
        if keys and keys[-1] in "LR" and all(k in "LR" for k in keys):
            secs = val / turn
        elif keys and all(k in "UJ" for k in keys):
            secs = val / look
        else:
            secs = val
        acts = {keyof[k] for k in keys if keyof.get(k)}
        seq += [acts] * max(1, round(secs * fps))
    return seq
