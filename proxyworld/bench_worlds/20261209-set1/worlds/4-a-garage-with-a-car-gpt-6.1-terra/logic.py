HELP = "WASD walk, Shift run, mouse or arrows look. E or click opens car doors, garage door, or toolbox."

def setup(w):
    w.state.update(left=0.0, left_to=0.0, right=0.0, right_to=0.0,
                   garage=0.0, garage_to=0.0, toolbox=0.0, toolbox_to=0.0)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 +
                           (("up" in h) - ("down" in h)) * 60 * dt))
    f = ("w" in h) - ("s" in h)
    s = ("d" in h) - ("a" in h)
    if f or s:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))

    if "e" in inp.pressed or inp.click:
        if w.looking_at("car_door_left"):
            st["left_to"] = 1 - st["left_to"]
            w.say("The left car door opens." if st["left_to"] else "The left car door closes.")
        elif w.looking_at("car_door_right"):
            st["right_to"] = 1 - st["right_to"]
            w.say("The right car door opens." if st["right_to"] else "The right car door closes.")
        elif w.looking_at("garage_door") or w.looking_at("switch"):
            st["garage_to"] = 1 - st["garage_to"]
            w.obj("switch.button").color = "#63c878" if st["garage_to"] else "#d14a3c"
            w.say("The garage door rolls up." if st["garage_to"] else "The garage door rolls down.")
        elif w.looking_at("toolbox") or w.looking_at("toolbox_lid"):
            st["toolbox_to"] = 1 - st["toolbox_to"]
            w.say("You slide the toolbox lid open." if st["toolbox_to"] else "You close the toolbox.")

    for key in ("left", "right", "garage", "toolbox"):
        delta = st[key + "_to"] - st[key]
        st[key] += max(-2 * dt, min(2 * dt, delta))
    w.swing("car_door_left", 3.58, 6.975, -70 * st["left"])
    w.swing("car_door_right", 5.42, 6.975, 70 * st["right"])
    w.offset("garage_door", 0, 2.85 * st["garage"], 0)
    w.obj("garage_door.panel").h = 3.0 - 2.85 * st["garage"]
    w.offset("garage_door", 0, 0, 0)
    w.obj("garage_door.strip1").y = 0.75 + 2.25 * st["garage"]
    w.obj("garage_door.strip2").y = 1.5 + 1.5 * st["garage"]
    w.obj("garage_door.strip3").y = 2.25 + 0.75 * st["garage"]
    w.offset("toolbox_lid", 0, 0, -0.25 * st["toolbox"])
