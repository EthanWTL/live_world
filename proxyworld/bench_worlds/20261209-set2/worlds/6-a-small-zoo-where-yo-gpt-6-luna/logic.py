HELP = "WASD to explore, Shift to run, mouse/arrows to look. Press E or click near an animal to feed it."

def setup(w):
    w.state.update(food=3, fed={"goat": 0, "duck": 0, "rabbit": 0}, mood=0.0, bob=0.0)
    w.hud = "Animal treats: 3"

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

    if ("e" in inp.pressed or inp.click) and st["food"] > 0:
        target = None
        for animal in ("goat", "duck", "rabbit"):
            if w.looking_at(animal, 3.0) or w.near(animal, 1.8):
                target = animal
                break
        if target:
            st["food"] -= 1
            st["fed"][target] += 1
            st["mood"] = 1.0
            if target == "goat":
                w.obj("goat.food").visible = False
            elif target == "duck":
                w.obj("duck.bill").color = "#ffb34d"
            else:
                w.obj("rabbit.body").color = "#e4d9c8"
            w.hud = "Animal treats: " + str(st["food"])
            w.say("You feed the " + target + "! It happily munches.")
    elif ("e" in inp.pressed or inp.click) and st["food"] <= 0:
        w.say("No treats left. The animals are still enjoying the zoo.")

    # Gentle autonomous animal movements; their parts move together.
    st["bob"] += dt * 3
    for animal, x, z, phase in (("goat", 6.5, 6.5, 0), ("duck", 3.0, 9.8, 2), ("rabbit", 12.7, 6.5, 4)):
        dy = 0.025 * abs(math.sin(st["bob"] + phase))
        w.place(animal, x + 0.12 * math.sin(st["bob"] * 0.45 + phase),
                z + 0.12 * math.cos(st["bob"] * 0.45 + phase), dy=dy)
    if st["mood"] > 0:
        st["mood"] = max(0, st["mood"] - dt)
