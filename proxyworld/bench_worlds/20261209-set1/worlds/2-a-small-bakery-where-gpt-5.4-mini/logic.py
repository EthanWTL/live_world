HELP = "WASD walk, mouse look. E or click: take bread from the shelves. Look at the baker's shelves and rack to pick a loaf."

def setup(w):
    w.state.update(taken=0, taken_ids=[], bob=0.0)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        step = 1.4 * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))
    if "e" in inp.pressed or inp.click:
        targets = [oid for oid in [f"shelf.bread{i}" for i in range(1, 25)] + [f"rack.loaf{i}" for i in range(1, 17)] if w.has(oid) and w.obj(oid).visible]
        picked = None
        for oid in targets:
            if w.looking_at(oid, 3.2):
                picked = oid
                break
        if picked:
            w.obj(picked).visible = False
            st["taken"] += 1
            st["taken_ids"].append(picked)
            w.hud = f"Bread taken: {st['taken']}"
            w.say("You take a loaf of bread.")
    st["bob"] += dt
    w.obj("sign").yaw = 6 * math.sin(st["bob"] * 2)
    for i, oid in enumerate(st["taken_ids"]):
        if w.has(oid):
            p = w.obj(oid)
            p.visible = False
