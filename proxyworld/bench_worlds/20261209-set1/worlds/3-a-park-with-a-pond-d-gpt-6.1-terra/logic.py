HELP = "WASD walk, Shift run, mouse or arrows look. E or click: watch the ducks or sit on the bench."

def setup(w):
    w.state.update(sitting=False, ducks=0.0, target=0.0, seat=0.0, notice=0.0)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 +
                           (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if (f or s) and not st["sitting"]:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))
    if "e" in inp.pressed or inp.click:
        if w.looking_at("bench", 3) or w.near("bench", 1.1):
            st["sitting"] = not st["sitting"]
            st["target"] = 1.0 if st["sitting"] else 0.0
            w.say("You sit and enjoy the pond." if st["sitting"] else "You stand up.")
        elif (w.looking_at("duck1", 5) or w.looking_at("duck2", 5)
              or w.looking_at("duck3", 5)):
            st["notice"] = 3.0
            w.say("The ducks paddle closer to investigate.")
    st["seat"] += max(-2 * dt, min(2 * dt, st["target"] - st["seat"]))
    c.y = 1.6 - 0.5 * st["seat"]
    st["notice"] = max(0, st["notice"] - dt)
    st["ducks"] += dt * 0.35
    for i, name in enumerate(("duck1", "duck2", "duck3")):
        a = st["ducks"] + i * 2.1
        radius = 1.15 if st["notice"] > 0 else 2.0
        x = 8 + radius * math.cos(a)
        z = 11 + radius * math.sin(a)
        w.place(name, x, z, math.degrees(math.atan2(-math.sin(a), math.cos(a))),
                dy=0.025 * (1 + math.sin(w.t * 4 + i)))
