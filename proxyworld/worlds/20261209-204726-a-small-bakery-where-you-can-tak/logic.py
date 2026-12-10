HELP = "WASD walk, Shift run, mouse/arrows look. E or click while looking at bread to take it."

def setup(w):
    w.state.update(bread_count=6)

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
        for name in ("bread.lower1", "bread.lower2", "bread.middle1",
                     "bread.middle2", "bread.upper1", "bread.upper2"):
            if w.has(name) and w.obj(name).visible and w.looking_at(name, 3.0):
                w.obj(name).visible = False
                st["bread_count"] -= 1
                w.hud = "Bread taken: %d / 6" % (6 - st["bread_count"])
                w.say("You take a loaf of fresh bread.")
                break
    w.hud = "Bread taken: %d / 6" % (6 - st["bread_count"])
