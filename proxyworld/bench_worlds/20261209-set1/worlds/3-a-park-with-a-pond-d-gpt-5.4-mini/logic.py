HELP = "WASD walk, Shift run, mouse or arrows look. E or click: sit by the bench, watch the ducks."

def setup(w):
    w.state.update(t=0.0, ducks=[(6.8,6.6,0.2),(9.0,6.9,2.1),(8.4,9.3,3.8),(7.0,8.9,5.0)], sit=0.0, sitting=False, wake=0.0)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    speed = 0.55 if st["sitting"] else (2.8 if "shift" in h else 1.4)
    if f or s:
        step = speed * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))
    if "e" in inp.pressed or inp.click:
        if w.near("bench", 1.6):
            st["sitting"] = not st["sitting"]
            st["sit"] = 1.0 if st["sitting"] else 0.0
            w.say("You sit on the bench and watch the pond." if st["sitting"] else "You stand up from the bench.")
        elif w.looking_at("pond.water", 6):
            w.say("The ducks paddle lazily across the water.")
    if st["sitting"]:
        bx, bz = 3.1, 11.3
        c.x = bx + 0.05
        c.z = bz + 0.35
        c.yaw = 180
    st["t"] += dt
    names = ["duck1", "duck2", "duck3", "duck4"]
    for i, n in enumerate(names):
        a0 = st["ducks"][i][2] + dt * (0.45 + 0.08 * i)
        r = 2.1 + 0.25 * math.sin(st["t"] * 0.7 + i)
        x = 8 + r * math.cos(a0)
        z = 8 + r * math.sin(a0)
        st["ducks"][i] = (x, z, a0)
        bob = 0.03 + 0.015 * math.sin(st["t"] * 6 + i)
        w.place(n, x, z, math.degrees(a0) + 90, dy=bob)
    if st["wake"] > 0:
        st["wake"] = max(0.0, st["wake"] - dt)
    w.hud = "Duck pond" + (" | sitting on bench" if st["sitting"] else "")
