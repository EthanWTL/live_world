HELP = "WASD चलें, Shift दौड़ें, माउस/तीर से देखें। E या क्लिक: फ्रिज खोलें, स्टोव/केतली चालू-बंद करें।"

def setup(w):
    w.state.update(fridge=0.0, fridge_to=0.0, stove=False, steam=0.0)
    w.hud = "स्टोव और केतली बंद"

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 +
                           (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))

    if "e" in inp.pressed or inp.click:
        if w.looking_at("fridge_door") or w.near("fridge", 1.8):
            st["fridge_to"] = 1.0 - st["fridge_to"]
            w.say("फ्रिज खुल रहा है।" if st["fridge_to"] else "फ्रिज बंद हो रहा है।")
        elif w.looking_at("stove") or w.looking_at("kettle") or w.near("stove", 1.8):
            st["stove"] = not st["stove"]
            w.obj("stove.burner1").color = "#ff642e" if st["stove"] else "#55595a"
            w.obj("stove.burner2").color = "#ff642e" if st["stove"] else "#55595a"
            w.hud = "केतली में पानी गरम हो रहा है" if st["stove"] else "स्टोव और केतली बंद"
            w.say("स्टोव जल गया—केतली से भाप उठने लगी।" if st["stove"] else "स्टोव बंद; भाप थम रही है।")

    st["fridge"] += max(-2.0 * dt, min(2.0 * dt, st["fridge_to"] - st["fridge"]))
    w.swing("fridge_door", 4.58, 3.96, -95 * st["fridge"])
    st["steam"] = min(1.0, st["steam"] + dt) if st["stove"] else max(0.0, st["steam"] - dt)
    if st["steam"] > 0.02:
        if not w.has("steam"):
            w.add("sphere", "steam", 2.32, 1.45, 3.22, 0.055, "#e9eeee", solid=False)
        q = st["steam"]
        w.obj("steam").visible = True
        w.obj("steam").x = 2.32 + 0.035 * math.sin(w.t * 3)
        w.obj("steam").y = 1.4 + 0.35 * q + 0.04 * math.sin(w.t * 5)
        w.obj("steam").z = 3.22
    elif w.has("steam"):
        w.obj("steam").visible = False
