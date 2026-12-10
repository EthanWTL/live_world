HELP = "WASD walk on the beach, mouse look. E or click near the ball to kick it. Watch the waves and seagulls."

def setup(w):
    w.state.update(ball_vx=0.0, ball_vz=0.0, t=0.0, gulls=[(6.0, 4.8, 15.0, 0.0), (16.0, 5.2, 13.0, 1.8), (19.0, 4.6, 17.0, 3.4)], kick=0.0)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        sp = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + sp * (f * math.sin(a) + s * math.cos(a)),
                             c.z + sp * (f * math.cos(a) - s * math.sin(a)))
    if "e" in inp.pressed or inp.click:
        if w.near("ball", 1.6) or w.looking_at("ball", 3):
            a = math.radians(c.yaw)
            st["ball_vx"] += math.sin(a) * 2.8
            st["ball_vz"] += math.cos(a) * 2.8
            st["kick"] = 0.25
            w.say("You kick the beach ball.")
    st["t"] += dt
    # waves
    for name, ph, amp, spd in [("wave1", 0.0, 0.06, 1.2), ("wave2", 1.3, 0.05, 1.5), ("wave3", 2.1, 0.045, 1.8)]:
        o = 0.05 + amp * (0.5 + 0.5 * math.sin(st["t"] * 3.5 + ph))
        w.obj(name).y = o
        w.obj(name).h = 0.12 + amp * 1.4
    # ball physics
    bx, bz = w.obj("ball").x, w.obj("ball").z
    st["ball_vx"] *= max(0.0, 1 - 0.6 * dt)
    st["ball_vz"] *= max(0.0, 1 - 0.6 * dt)
    bx += st["ball_vx"] * dt
    bz += st["ball_vz"] * dt
    if bx < 0.6 or bx > 23.4:
        bx = max(0.6, min(23.4, bx)); st["ball_vx"] *= -0.7
    if bz < 6.3:
        bz = 6.3; st["ball_vz"] *= -0.65
    if bz > 23.0:
        bz = 23.0; st["ball_vz"] *= -0.65
    if bx < 0.5 or bx > 23.5:
        bx = max(0.5, min(23.5, bx))
    w.obj("ball").x, w.obj("ball").z = bx, bz
    w.obj("ball").y = 0.2 + 0.12 * abs(math.sin(st["t"] * 8 + bx * 0.7))
    # gulls fly in lazy loops
    for i, name in enumerate(["gull1", "gull2", "gull3"]):
        x, y, z, ph = st["gulls"][i]
        a = st["t"] * (0.6 + 0.12 * i) + ph
        x = 12 + 6.5 * math.cos(a)
        z = 14 + 4.2 * math.sin(a * 1.2 + ph)
        y = 4.4 + 0.8 * math.sin(a * 1.7)
        w.place(name, x, z, math.degrees(math.atan2(math.cos(a * 1.2 + ph), -math.sin(a))), dy=y - 4.8)
        w.obj(name + ".body").y = y
        w.obj(name + ".wing_l").y = y + 0.05 * math.sin(st["t"] * 12 + i)
        w.obj(name + ".wing_r").y = y + 0.05 * math.sin(st["t"] * 12 + i + 1.5)
        w.obj(name + ".head").y = y + 0.08
    if st["kick"] > 0:
        st["kick"] -= dt
    w.hud = "Ball: move it with kicks" if st["kick"] <= 0 else "Ball kicked!"
