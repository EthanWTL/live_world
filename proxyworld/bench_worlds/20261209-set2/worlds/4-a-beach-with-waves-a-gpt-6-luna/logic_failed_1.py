HELP = "WASD laufen, Shift sprintet, Maus/Pfeile sehen. E oder Klick beim Ball: kicken; beobachte Wellen und Möwen."

def setup(w):
    w.state.update(ball_vx=0.0, ball_vz=0.0, wave=0.0, gulls=[
        (7, 5.2, 12, 0.8, 0.4),
        (13, 6.2, 17, -0.65, -0.35),
        (17, 4.7, 13, 0.45, -0.75)
    ])

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))

    if ("e" in inp.pressed or inp.click) and (w.looking_at("ball", 3.5) or w.near("ball", 1.4)):
        dx, dz = c.x - w.obj("ball").x, c.z - w.obj("ball").z
        length = max(0.01, math.hypot(dx, dz))
        st["ball_vx"] = -dx / length * 5.5
        st["ball_vz"] = -dz / length * 5.5
        w.say("Kicked! The beach ball bounces away.")
    elif ("e" in inp.pressed or inp.click):
        if w.near("bucket", 1.5):
            w.say("A little sand trickles from the bucket.")

    # Gentle rolling surf: successive shallow-water bands move toward shore.
    st["wave"] += dt * 0.65
    for i, name in enumerate(("wave1", "wave2", "wave3")):
        if not w.has(name):
            w.add("box", name, 11, 0.035, 15 + i * 2, (22, 0.025, 1.2), "#8ad8df", solid=False)
        z = 5.0 + ((st["wave"] * 2.0 + i * 2.8) % 15.0)
        w.obj(name).z = z
        w.obj(name).visible = z > 5.0 and z < 19.0

    b = w.obj("ball")
    st["ball_vx"] *= max(0, 1 - 1.4 * dt)
    st["ball_vz"] *= max(0, 1 - 1.4 * dt)
    nx = max(0.35, min(w.W - 0.35, b.x + st["ball_vx"] * dt))
    nz = max(0.35, min(w.D - 0.35, b.z + st["ball_vz"] * dt))
    b.x, b.z = nx, nz
    b.y = 0.22 + abs(math.sin(w.t * 8)) * min(0.12, math.hypot(st["ball_vx"], st["ball_vz"]) * 0.025)

    for i, name in enumerate(("gull1", "gull2", "gull3")):
        gx0, gy0, gz0, vx, vz = st["gulls"][i]
        phase = w.t * (2.0 + i * 0.35) + i * 1.7
        x = 11 + 7.5 * math.cos(w.t * 0.16 + i * 2.1)
        z = 13 + 7.0 * math.sin(w.t * 0.16 + i * 2.1)
        y = gy0 + 0.35 * math.sin(phase)
        w.place(name, x, z, math.degrees(math.atan2(-7.0 * math.cos(w.t * 0.16 + i * 2.1), -7.5 * math.sin(w.t * 0.16 + i * 2.1))), dy=y - gy0)
        for part in w.objs(name):
            if "wing_l" in part:
                w.obj(part).y = y + 0.18 + 0.14 * math.sin(phase)
            elif "wing_r" in part:
                w.obj(part).y = y + 0.18 - 0.14 * math.sin(phase)
