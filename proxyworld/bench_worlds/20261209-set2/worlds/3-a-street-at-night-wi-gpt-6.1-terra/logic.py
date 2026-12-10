HELP = "WASD walk, Shift run, mouse or arrows look. E or click opens the shop door or changes the traffic light."

def setup(w):
    w.state.update(door=0.0, door_to=0.0, phase=0, timer=0.0, car1=3.0, car2=21.0)
    w.hud = "Cross the street and visit the shop."

def update(w, inp, dt):
    c, h, s = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))
    f, side = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or side:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, side)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + side * math.cos(a)),
                             c.z + step * (f * math.cos(a) - side * math.sin(a)))
    if "e" in inp.pressed or inp.click:
        if w.looking_at("door") or w.near("door", 1.2):
            s["door_to"] = 1.0 - s["door_to"]
            w.say("The shop door opens." if s["door_to"] else "The shop door closes.")
        elif w.looking_at("signal") or w.near("signal", 1.4):
            s["phase"] = (s["phase"] + 1) % 3
            s["timer"] = 0.0
            w.say("The traffic signal changes.")
    s["door"] += max(-2 * dt, min(2 * dt, s["door_to"] - s["door"]))
    w.swing("door", 11.2, 18.42, -100 * s["door"])
    s["timer"] += dt
    duration = (6.0, 2.0, 6.0)[s["phase"]]
    if s["timer"] >= duration:
        s["timer"] = 0.0
        s["phase"] = (s["phase"] + 1) % 3
    w.obj("signal.red").color = "#ff3535" if s["phase"] == 0 else "#592828"
    w.obj("signal.amber").color = "#ffc23b" if s["phase"] == 1 else "#705c29"
    w.obj("signal.green").color = "#50ef70" if s["phase"] == 2 else "#28583b"
    s["car1"] = (s["car1"] + 3.5 * dt + 2) % 28 - 2
    s["car2"] = (s["car2"] - 3.0 * dt + 2) % 28 - 2
    w.place("car1", s["car1"], 9.5)
    w.place("car2", s["car2"], 12.5)
