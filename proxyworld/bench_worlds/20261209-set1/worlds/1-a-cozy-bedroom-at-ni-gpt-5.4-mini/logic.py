HELP = "WASD walk, mouse or arrows look. E or click: record player, lamp, cat. Enjoy the sleepy bedroom."

def setup(w):
    w.state.update(lamp=False, playing=False, fan=0.0, cat_sleep=0.0, cat_phase=0.0, drawer=0.0)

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
        if w.looking_at("recordplayer") or w.looking_at("recordplayer.base"):
            st["playing"] = not st["playing"]
            w.say("The record player starts softly." if st["playing"] else "The record player falls silent.")
        elif w.looking_at("lamp") or w.looking_at("lamp.shade"):
            st["lamp"] = not st["lamp"]
            w.obj("lamp.shade").color = "#f3df9c" if st["lamp"] else "#d8c79b"
            w.say("You switch the lamp on." if st["lamp"] else "You switch the lamp off.")
        elif w.looking_at("cat") or w.near("cat", 1.2):
            st["cat_sleep"] = 2.5
            w.say("The cat wakes for a moment, then curls back up.")
    if st["playing"]:
        st["fan"] += dt * 110
    else:
        st["fan"] *= max(0.0, 1 - 2.5 * dt)
    w.swing("fan.blade1", 3.5, 3.0, st["fan"])
    w.swing("fan.blade2", 3.5, 3.0, st["fan"] + 60)
    w.swing("fan.blade3", 3.5, 3.0, st["fan"] + 120)
    w.swing("fan.blade4", 3.5, 3.0, st["fan"] + 180)
    w.swing("fan.blade5", 3.5, 3.0, st["fan"] + 240)
    w.swing("fan.blade6", 3.5, 3.0, st["fan"] + 300)
    if st["cat_sleep"] > 0:
        st["cat_sleep"] -= dt
        y = 0.02 + 0.02 * math.sin(w.t * 2.2)
        w.offset("cat.body", 0, y, 0)
        w.offset("cat.head", 0, y, 0)
        w.offset("cat.ear1", 0, y, 0)
        w.offset("cat.ear2", 0, y, 0)
        w.offset("cat.tail", 0, y, 0)
    else:
        y = 0.02 + 0.04 * math.sin(w.t * 3.5)
        w.offset("cat.body", 0, y, 0)
        w.offset("cat.head", 0, y, 0)
        w.offset("cat.ear1", 0, y, 0)
        w.offset("cat.ear2", 0, y, 0)
        w.offset("cat.tail", 0, y, 0)
    w.hud = "Lamp: {}  Record player: {}  Cat: sleeping".format("on" if st["lamp"] else "off", "playing" if st["playing"] else "stopped")
