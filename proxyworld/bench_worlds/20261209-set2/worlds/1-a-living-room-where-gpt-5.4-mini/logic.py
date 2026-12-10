HELP = "WASD walk, mouse look. E or click: turn TV on/off. Watch the fish swim in the aquarium."

def setup(w):
    w.state.update(tv_on=False, tv_t=0.0, fish_a=0.0)

def update(w, inp, dt):
    c, h, s = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))

    f = ("w" in h) - ("s" in h)
    r = ("d" in h) - ("a" in h)
    if f or r:
        speed = 2.8 if "shift" in h else 1.4
        mag = math.hypot(f, r)
        step = speed * dt / mag
        a = math.radians(c.yaw)
        nx = c.x + step * (f * math.sin(a) + r * math.cos(a))
        nz = c.z + step * (f * math.cos(a) - r * math.sin(a))
        c.x, c.z = w.collide(nx, nz)

    if "e" in inp.pressed or inp.click:
        if w.looking_at("tv.screen", 4) or w.looking_at("tv.frame", 4) or w.near("tv.stand", 2.0):
            s["tv_on"] = not s["tv_on"]
            w.say("You turn the TV on." if s["tv_on"] else "You turn the TV off.")

    s["tv_t"] += dt
    glow = 0.0
    if s["tv_on"]:
        glow = 0.5 + 0.5 * math.sin(s["tv_t"] * 7.0)
        w.obj("tv.screen").color = "#2b5d9a" if glow > 0.5 else "#1f3f6d"
        w.obj("tv.glow").visible = True
        w.obj("tv.glow").color = "#7fc8ff" if glow > 0.5 else "#4a86c5"
    else:
        w.obj("tv.screen").color = "#1a1a1a"
        w.obj("tv.glow").visible = False

    s["fish_a"] += dt
    t = s["fish_a"]
    fish = [
        ("fish1", 1.15 + 0.34 * math.cos(t * 1.3), 1.05 + 0.16 * math.sin(t * 1.9), 25 * math.sin(t * 1.3)),
        ("fish2", 1.15 + 0.44 * math.cos(t * 1.0 + 2.1), 1.05 + 0.20 * math.sin(t * 1.5 + 1.0), -20 * math.sin(t * 1.0 + 2.1)),
        ("fish3", 1.15 + 0.28 * math.cos(t * 1.7 + 4.0), 1.05 + 0.14 * math.sin(t * 2.2 + 0.4), 35 * math.sin(t * 1.7 + 4.0)),
    ]
    for fid, x, z, yaw in fish:
        w.place(fid, x, z, yaw)
        if s["tv_on"]:
            # subtle shimmer in the aquarium glass when the TV is on
            pass
