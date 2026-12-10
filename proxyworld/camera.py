"""Camera conventions.

World ("plan") frame: x right/east, y up, z forward/north (left-handed, the way
people and LLMs lay out a floor plan).  A first-person pose is (x, z, yaw, pitch)
plus eye height; yaw is clockwise seen from above (0 looks along +z, 90 along +x),
pitch > 0 looks up.

For export (video models, 3D tools) cameras are given in OpenCV convention
(camera x right, y down, z forward) in a right-handed world W' = (x, -y, z),
i.e. x east, y down, z north.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass


@dataclass
class Pose:
    x: float = 0.0
    z: float = 0.0
    yaw: float = 0.0      # degrees
    pitch: float = 0.0    # degrees
    eye: float = 1.6      # camera height above the floor (m)

    def as_list(self):
        return [round(self.x, 4), round(self.eye, 4), round(self.z, 4), round(self.yaw, 3), round(self.pitch, 3)]

    def to_dict(self):
        return asdict(self)


def basis(yaw: float, pitch: float):
    """forward, right, up unit vectors in the plan frame."""
    y, p = math.radians(yaw), math.radians(pitch)
    f = (math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p))
    r = (math.cos(y), 0.0, -math.sin(y))
    u = (-math.sin(p) * math.sin(y), math.cos(p), -math.sin(p) * math.cos(y))
    return f, r, u


def intrinsics(W: int, H: int, hfov: float):
    fx = (W / 2) / math.tan(math.radians(hfov) / 2)
    return [[fx, 0.0, W / 2], [0.0, fx, H / 2], [0.0, 0.0, 1.0]]


def c2w_opencv(pose: Pose):
    """4x4 camera-to-world, OpenCV camera axes, world W' = (x, -y, z)."""
    f, r, u = basis(pose.yaw, pose.pitch)
    fl = lambda v: (v[0], -v[1], v[2])
    X, Y, Z = fl(r), fl((-u[0], -u[1], -u[2])), fl(f)
    t = (pose.x, -pose.eye, pose.z)
    return [[X[0], Y[0], Z[0], t[0]],
            [X[1], Y[1], Z[1], t[1]],
            [X[2], Y[2], Z[2], t[2]],
            [0.0, 0.0, 0.0, 1.0]]


def overview(kind, W, D, H, t=0.0):
    """Camera that shows a whole scene from outside and above (used while the LLM builds it): behind the entrance
    wall z=0, looking in and down, swaying slowly.  Returns (pose, ids of shell parts to hide)."""
    if kind is None:
        return Pose(0.0, -6.0, 0.0, -25.0, 4.0), ()
    back = 0.45 * D + 1.0
    eye = (H if kind == "room" else 0.0) + 0.5 * max(W, D) + 1.0
    x = W / 2 + 0.12 * W * math.sin(t * 0.35)
    tx, tz = W / 2, D * 0.45
    yaw = math.degrees(math.atan2(tx - x, tz + back))
    pitch = -math.degrees(math.atan2(eye, math.hypot(tx - x, tz + back)))
    return Pose(x, -back, yaw, pitch, eye), ("ceiling", "wall_s")
