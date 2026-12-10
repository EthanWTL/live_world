HELP = "WASD walk, Shift run, mouse or arrows look. E or click the fridge or stove."

def setup(w):
    w.state.update(door=0.0, door_to=0.0, heat=0.0, heat_to=0.0)
    w.obj("steam.one").visible = False
    w.obj("steam.two").visible = False
    w.hud = "Stove: off"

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
        if w.looking_at("fridge_door") or w.looking_at("fridge"):
            st["door_to"] = 1.0 - st["door_to"]
            w.say("The fridge opens." if st["door_to"] else "The fridge closes.")
        elif w.looking_at("stove") or w.looking_at("burner") or w.looking_at("kettle"):
            st["heat_to"] = 1.0 - st["heat_to"]
            w.hud = "Stove: on" if st["heat_to"] else "Stove: off"
            w.say("The stove warms up and the kettle starts steaming." if st["heat_to"] else "The stove and kettle cool down.")

    st["door"] += max(-2 * dt, min(2 * dt, st["door_to"] - st["door"]))
    w.swing("fridge_door", 5.15, 4.62, -95 * st["door"])

    st["heat"] += max(-2 * dt, min(2 * dt, st["heat_to"] - st["heat"]))
    w.obj("burner.ring").color = "#e34e20" if st["heat"] > 0.5 else "#34383a"
    for i, name in enumerate(("steam.one", "steam.two")):
        p = w.obj(name)
        p.visible = st["heat"] > 0.05
        phase = (w.t * 0.7 + i * 0.5) % 1.0
        p.x = p.base[0] + 0.08 * math.sin(phase * 5 + i)
        p.y = p.base[1] + phase * 0.48 * st["heat"]
        p.z = p.base[2] + 0.04 * math.cos(phase * 5 + i)
