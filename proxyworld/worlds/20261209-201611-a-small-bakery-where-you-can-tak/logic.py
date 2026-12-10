HELP = "WASD walk, mouse look. E or click: take bread from shelves or baskets"

def setup(w):
    w.state.update(taken=0, breads={"loaves1","loaves2","loaves3","loaves4","loaves5","loaves6","loaves7","loaves8","loaves9","loaves10","loaves11","loaves12","basket1.bread","basket2.bread","breadcrate.loaf","breadcrate.loaf2"}, last_msg=0)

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
        got = None
        for name in list(st["breads"]):
            if w.looking_at(name, 2.5) or w.near(name, 1.0):
                got = name
                break
        if got:
            st["breads"].remove(got)
            if w.has(got):
                w.remove(got)
            st["taken"] += 1
            w.hud = f"Bread taken: {st['taken']}"
            w.say("You take a loaf of bread.")
        else:
            w.say("Nothing to take here.")
    w.obj("lamp").color = "#fff2c2" if int(w.t * 2) % 2 == 0 else "#fff6dc"
