HELP = "WASD walk, mouse look. E or click: open fridge, turn stove on/off. Stand near the kettle to watch it steam."

def setup(w):
    w.state.update(fr=0.0, fr_to=0.0, stove=False, steam=0.0)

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
        if w.looking_at("fridge_door") or w.looking_at("fridge"):
            st["fr_to"] = 1.0 - st["fr_to"]
            w.say("You open the fridge." if st["fr_to"] else "You close the fridge.")
        elif w.looking_at("stove.top") or w.looking_at("stove.knob1") or w.looking_at("stove.knob2") or w.looking_at("stove.knob3") or w.looking_at("stove.knob4"):
            st["stove"] = not st["stove"]
            w.say("The stove clicks on." if st["stove"] else "The stove goes off.")
    st["fr"] += max(-2 * dt, min(2 * dt, st["fr_to"] - st["fr"]))
    w.swing("fridge_door", 0.28, 4.92, -95 * st["fr"])
    w.obj("fridge_door.handle").yaw = 0
    if st["stove"]:
        st["steam"] = min(1.0, st["steam"] + dt * 1.4)
    else:
        st["steam"] = max(0.0, st["steam"] - dt * 1.2)
    if st["steam"] > 0:
        if not w.has("steam1"):
            w.add("sphere", "steam1", 4.9, 1.25, 1.2, 0.06, "#f4f7fb", solid=False)
        if not w.has("steam2"):
            w.add("sphere", "steam2", 4.9, 1.38, 1.2, 0.05, "#f4f7fb", solid=False)
        if not w.has("steam3"):
            w.add("sphere", "steam3", 4.9, 1.5, 1.2, 0.04, "#f4f7fb", solid=False)
        p = st["steam"]
        for i, n in enumerate(("steam1", "steam2", "steam3")):
            o = w.obj(n)
            o.visible = True
            o.x = 4.9 + math.sin(w.t * 2.5 + i) * 0.03
            o.z = 1.2 + math.cos(w.t * 2.0 + i) * 0.03
            o.y = 1.24 + p * 0.55 + i * 0.08 + (w.t * 0.25 % 0.2)
            o.w = o.h = o.d = 0.05 + p * 0.05
            o.color = "#f2f6fb"
    else:
        for n in ("steam1", "steam2", "steam3"):
            if w.has(n):
                w.obj(n).visible = False
