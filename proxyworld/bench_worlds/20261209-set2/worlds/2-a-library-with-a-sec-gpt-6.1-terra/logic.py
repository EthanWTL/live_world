HELP = "WASD walk, Shift run, mouse or arrows look. E or click to inspect and interact."

def setup(w):
    w.state.update(door=0.0, target=0.0, lamp=False, journal=False)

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
        if w.looking_at("trigger") or w.looking_at("secret_door"):
            if st["target"] and w.near("secret_door", 1.2):
                w.say("Step away from the shelf before closing it.")
            else:
                st["target"] = 1.0 - st["target"]
                w.say("The red book releases a hidden bookshelf door." if st["target"] else "The bookshelf slides shut.")
        elif w.looking_at("lamp"):
            st["lamp"] = not st["lamp"]
            w.obj("lamp.shade").color = "#fff2ad" if st["lamp"] else "#d4b875"
            w.say("The reading lamp glows." if st["lamp"] else "The reading lamp goes dark.")
        elif w.looking_at("journal") and not st["journal"]:
            st["journal"] = True
            w.obj("journal.cover").visible = False
            w.hud = "Found: the hidden journal"
            w.say("You find a journal in the secret room.")
        elif w.looking_at("book"):
            w.obj("book.cover").color = "#7895ab"
            w.say("You open the library book.")

    st["door"] += max(-2 * dt, min(2 * dt, st["target"] - st["door"]))
    w.offset("secret_door", -2.15 * st["door"], 0, 0)
    w.offset("trigger", -2.15 * st["door"], 0, 0)
