HELP = "WASD laufen, Shift sprintet, Maus/Pfeile sehen. E oder Klick beim Ball: kicken; beobachte Wellen und Möwen."

def setup(w):
    w.state.update(ball_vx=0.0, ball_vz=0.0, wave=0.0, gulls=[
        (7, 5.2, 12), (13, 6.2, 17), (17, 4.7, 13)
    ])
    for name, x, z in (("wave1", 11, 5), ("wave2", 11, 7), ("wave3", 11, 9)):
        w.add("box", name, x, 0.035, z, (22, 0.025, 1.2), "#8ad8df", solid=False)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(
            c.x + step * (f * math.sin(a) + s * math.cos(a)),
            c.z + step * (f * math.cos(a) - s * math.sin(a))
        )

    if "e" in inp.pressed or inp.click:
        if w.looking_at("ball", 3.5) or w.near("ball", 1.4):
            b = w.obj("ball")
            dx, dz = b.x - c.x, b.z - c.z
            length = max(0.01, math.hypot(dx, dz))
            st["ball_vx"] = dx / length * 5.5
            st["ball_vz"] = dz / length * 5.5
            w.say("Kicked! The beach ball bounces away.")
        elif w.near("bucket", 1.5):
            w.say("A little sand trickles from the bucket.")

    st["wave"] += dt * 0.65
    for i, name in enumerate(("wave1", "wave2", "wave3")):
        z = 5.0 + ((st["wave"] * 2.0 + i * 2.8) % 15.0)
        w.obj(name).z = z

    b = w.obj("ball")
    st["ball_vx"] *= max(0, 1 - 1.4 * dt)
    st["ball_vz"] *= max(0, 1 - 1.4 * dt)
    b.x = max(0.35, min(w.W - 0.35, b.x + st["ball_vx"] * dt))
    b.z = max(0.35, min(w.D - 0.35, b.z + st["ball_vz"] * dt))
    b.y = 0.22 + abs(math.sin(w.t * 8)) * min(0.12, math.hypot(st["ball_vx"], st["ball_vz"]) * 0.025)

    for i, name in enumerate(("gull1", "gull2", "gull3")):
        gx0, gy0, gz0 = st["gulls"][i]
        phase = w.t * (2.0 + i * 0.35) + i * 1.7
        angle = w.t * 0.16 + i * 2.1
        x = 11 + 7.5 * math.cos(angle)
        z = 13 + 7.0 * math.sin(angle)
        y = gy0 + 0.35 * math.sin(phase)
        yaw = math.degrees(math.atan2(-7.0 * math.cos(angle), -7.5 * math.sin(angle)))
        w.place(name, x, z, yaw, dy=y - gy0)
        w.obj(name + ".wing_l").y = y + 0.18 + 0.14 * math.sin(phase)
        w.obj(name + ".wing_r").y = y + 0.18 - 0.14 * math.sin(phase)
