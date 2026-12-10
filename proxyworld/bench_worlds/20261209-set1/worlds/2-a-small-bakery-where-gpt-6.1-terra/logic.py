HELP = "WASD walk, Shift run, mouse or arrows look. Look at bread and press E or click to take it."

def setup(w):
    w.state.update(count=0, taking={}, taken=set())
    w.hud = "Bread: 0 / 4"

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
    if "e" in inp.pressed or inp.click:
        for name in ("bread1", "bread2", "bread3", "bread4"):
            if name not in st["taken"] and name not in st["taking"] and w.looking_at(name, 2.2):
                st["taking"][name] = 0.0
                st["count"] += 1
                w.hud = "Bread: %d / 4" % st["count"]
                w.say("You take a loaf of bread.")
                break
    for name in list(st["taking"]):
        t = min(1.0, st["taking"][name] + dt * 2)
        st["taking"][name] = t
        w.offset(name, 0, 0.12 * t, -0.5 * t)
        if t >= 1:
            for part in w.objs(name):
                part.visible = False
            st["taken"].add(name)
            del st["taking"][name]
