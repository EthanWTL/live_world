HELP = "WASD walk, mouse or arrows look. E or click: inspect the bookshelf door and the lamp."

def setup(w):
    w.state.update(door=0.0, target=0.0, lamp=False, hint=0.0)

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
        if w.looking_at("secret_door") or w.near("secret_shelf", 1.6):
            st["target"] = 1 - st["target"]
            w.say("A hidden passage opens behind the shelf." if st["target"] else "The secret bookshelf closes.")
        elif w.looking_at("lamp") or w.near("lamp", 1.2):
            st["lamp"] = not st["lamp"]
            w.obj("lamp.shade").color = "#fff0a6" if st["lamp"] else "#d7c27a"
            w.say("The reading lamp glows warm." if st["lamp"] else "The reading lamp clicks off.")
    st["door"] += max(-2 * dt, min(2 * dt, st["target"] - st["door"]))
    w.swing("secret_door", 8.55, 4.8, -88 * st["door"])
    w.offset("secret_shelf", -0.7 * st["door"], 0, 0)
    w.offset("secret_door", -0.7 * st["door"], 0, 0)
    if st["door"] > 0.85:
        w.obj("exit_hallway").visible = True
    else:
        w.obj("exit_hallway").visible = False
