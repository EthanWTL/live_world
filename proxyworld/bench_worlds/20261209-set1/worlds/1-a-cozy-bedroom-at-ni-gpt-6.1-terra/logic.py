HELP = "WASD walk, Shift run, mouse or arrows look. E or click: pet the cat, play the record, switch the lamp or fan."

def setup(w):
    w.state.update(lamp=False, playing=False, fan=True, fan_speed=0.0,
                   fan_angle=0.0, record_angle=0.0, arm=0.0, pet=0.0)
    w.hud = "A quiet bedroom at night"

def update(w, inp, dt):
    c, h, s = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 +
                           (("up" in h) - ("down" in h)) * 60 * dt))
    f, side = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or side:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, side)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + side * math.cos(a)),
                             c.z + step * (f * math.cos(a) - side * math.sin(a)))

    if "e" in inp.pressed or inp.click:
        if w.looking_at("cat"):
            s["pet"] = 3.0
            w.say("The sleepy cat stretches and settles back down.")
        elif w.looking_at("player") or w.looking_at("record") or w.looking_at("tonearm"):
            s["playing"] = not s["playing"]
            w.say("The record starts turning." if s["playing"] else "The record slows to a stop.")
        elif w.looking_at("lamp"):
            s["lamp"] = not s["lamp"]
            w.obj("lamp.shade").color = "#ffe2a0" if s["lamp"] else "#776d68"
            w.say("The lamp glows warmly." if s["lamp"] else "The lamp goes dark.")
        elif w.looking_at("fan_rotor") or w.looking_at("fan_mount"):
            s["fan"] = not s["fan"]
            w.say("The ceiling fan starts up." if s["fan"] else "The ceiling fan winds down.")

    s["fan_speed"] += max(-240 * dt, min(240 * dt,
                            (120.0 if s["fan"] else 0.0) - s["fan_speed"]))
    s["fan_angle"] = (s["fan_angle"] + s["fan_speed"] * dt) % 360
    w.place("fan_rotor", 3.3, 3.8, s["fan_angle"])

    target = 1.0 if s["playing"] else 0.0
    s["arm"] += max(-2 * dt, min(2 * dt, target - s["arm"]))
    w.swing("tonearm", 5.7, 5.92, -25 * s["arm"])
    s["record_angle"] = (s["record_angle"] + 200 * s["arm"] * dt) % 360
    w.place("record", 5.4, 5.55, s["record_angle"])

    if s["pet"] > 0:
        s["pet"] = max(0, s["pet"] - dt)
    stretch = min(1.0, s["pet"] * 2, (3.0 - s["pet"]) * 2) if s["pet"] > 0 else 0
    breathing = 0.008 * (1 + math.sin(w.t * 2.5))
    w.offset("cat", 0, breathing + 0.04 * stretch, 0)
