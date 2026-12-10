HELP = "WASD walk, Shift run, mouse or arrows look. E or click near the beach ball to kick it."

def setup(w):
    w.state.update(bx=10.0, bz=5.0, vx=0.0, vz=0.0, bounce=0.0)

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

    if ("e" in inp.pressed or inp.click) and w.near("ball", 1.4):
        dx, dz = st["bx"] - c.x, st["bz"] - c.z
        length = math.hypot(dx, dz)
        if length < 0.01:
            dx, dz, length = math.sin(math.radians(c.yaw)), math.cos(math.radians(c.yaw)), 1
        st["vx"], st["vz"] = 5 * dx / length, 5 * dz / length
        st["bounce"] = 1.0
        w.say("You kick the beach ball!")

    nx = max(0.4, min(w.W - 0.4, st["bx"] + st["vx"] * dt))
    nz = max(0.4, min(w.D - 0.4, st["bz"] + st["vz"] * dt))
    px, pz = w.collide(nx, nz, 0.35)
    if abs(px - nx) > 0.01 or nx == 0.4 or nx == w.W - 0.4:
        st["vx"] *= -0.55
    if abs(pz - nz) > 0.01 or nz == 0.4 or nz == w.D - 0.4:
        st["vz"] *= -0.55
    st["bx"], st["bz"] = px, pz
    drag = max(0, 1 - 1.2 * dt)
    st["vx"] *= drag
    st["vz"] *= drag
    st["bounce"] = max(0, st["bounce"] - dt * 0.8)
    w.place("ball", px, pz, w.t * 120, dy=st["bounce"] * abs(math.sin(w.t * 8)) * 0.3)

    for name, phase in (("wave1", 0), ("wave2", 3.3), ("wave3", 6.7), ("wave4", 9.7)):
        z = 10.2 + ((phase - w.t * 0.7) % 11.5)
        w.place(name, 10, z)
    for name, cx, cz, radius, speed, phase in (
        ("gull1", 6, 14, 2.0, 0.35, 0),
        ("gull2", 14, 16, 2.5, 0.28, 2),
        ("gull3", 10, 18, 2.0, 0.32, 4)):
        a = w.t * speed + phase
        w.place(name, cx + radius * math.cos(a), cz + radius * math.sin(a),
                -math.degrees(a), dy=0.18 * math.sin(w.t * 3 + phase))
