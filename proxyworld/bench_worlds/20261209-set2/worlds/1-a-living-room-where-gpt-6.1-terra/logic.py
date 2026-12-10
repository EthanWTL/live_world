HELP = "WASD walk, Shift run, mouse or arrows look. E or click the TV to turn it on or off."

def setup(w):
    w.state.update(tv=False, glow=0.0)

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
        if w.looking_at("tv") or w.looking_at("tv_screen"):
            st["tv"] = not st["tv"]
            w.say("The TV turns on." if st["tv"] else "The TV turns off.")
    target = 1.0 if st["tv"] else 0.0
    st["glow"] += max(-2 * dt, min(2 * dt, target - st["glow"]))
    g = st["glow"]
    pulse = 0.85 + 0.15 * math.sin(w.t * 2)
    r = int(21 + 55 * g * pulse)
    green = int(27 + 105 * g * pulse)
    b = int(32 + 140 * g * pulse)
    w.obj("tv_screen.panel").color = "#%02x%02x%02x" % (r, green, b)
    t = w.t
    w.place("fish_gold", 7.35 + 0.07 * math.sin(t * 0.8),
            4.5 + 0.47 * math.sin(t * 0.65),
            0 if math.cos(t * 0.65) >= 0 else 180,
            dy=0.05 * math.sin(t * 1.1))
    w.place("fish_blue", 7.5 + 0.06 * math.sin(t * 0.9 + 1),
            4.5 + 0.42 * math.sin(t * 0.75 + 2),
            0 if math.cos(t * 0.75 + 2) >= 0 else 180,
            dy=0.04 * math.sin(t * 1.3 + 1))
