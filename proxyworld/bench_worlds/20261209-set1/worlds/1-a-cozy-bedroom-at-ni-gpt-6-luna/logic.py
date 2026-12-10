HELP = "WASD move, Shift run, mouse or arrows look. E/click: lamp, record player, fan, or cat."

def setup(w):
    w.state.update(lamp=False, music=False, fan=False, cat_awake=False, fan_angle=0.0)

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
        if w.looking_at("lamp") or w.near("lamp", 1.5):
            st["lamp"] = not st["lamp"]
            w.obj("lamp.shade").color = "#ffe5a3" if st["lamp"] else "#82766b"
            w.say("The bedside lamp glows softly." if st["lamp"] else "The lamp goes dark.")
        elif w.looking_at("record_player") or w.near("record_player", 1.5):
            st["music"] = not st["music"]
            w.obj("record_player.vinyl").color = "#5d2730" if st["music"] else "#171921"
            w.say("A gentle record begins to play." if st["music"] else "The record player falls quiet.")
        elif w.looking_at("fan") or w.near("fan", 2.0):
            st["fan"] = not st["fan"]
            w.say("The ceiling fan starts turning." if st["fan"] else "The fan slows to a stop.")
        elif w.looking_at("cat") or w.near("cat", 1.2):
            st["cat_awake"] = not st["cat_awake"]
            w.obj("cat.head").color = "#e0b77c" if st["cat_awake"] else "#c99a68"
            w.say("The cat opens one eye and purrs." if st["cat_awake"] else "The cat curls back to sleep.")

    # Record spins while playing; the fan turns gently when switched on.
    if st["music"]:
        w.place("record_player", 5.65, 2.0, w.t * 180)
    if st["fan"]:
        st["fan_angle"] += 70 * dt
        w.place("fan", 3.5, 3.2, st["fan_angle"])
    # Sleeping cat breathes gently; when awake, it shifts its head a little.
    breath = math.sin(w.t * 1.3) * 0.018
    w.offset("cat", 0, breath, 0)
