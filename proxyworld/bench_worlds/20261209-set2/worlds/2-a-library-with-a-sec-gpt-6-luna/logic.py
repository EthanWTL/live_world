HELP = "WASD քայլել, Shift վազել, մկնիկ/սլաքներ՝ նայել, E կամ click՝ գաղտնի դարակը բացել ու սեղանի գիրքը վերցնել։"

def setup(w):
    w.state.update(open=0.0, target=0.0, carrying=False)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 +
                           (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        speed = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + speed * (f * math.sin(a) + s * math.cos(a)),
                             c.z + speed * (f * math.cos(a) - s * math.sin(a)))

    if "e" in inp.pressed or inp.click:
        if w.looking_at("secret_door") or w.looking_at("secret.shelf") or w.near("secret_door", 2.2):
            st["target"] = 0.0 if st["target"] > 0.5 else 1.0
            w.say("The hidden bookshelf swings open." if st["target"] else "The bookshelf closes.")
        elif not st["carrying"] and (w.looking_at("book.rare") or w.near("book.rare", 1.5)):
            st["carrying"] = True
            w.obj("book.rare").visible = False
            w.hud = "Carrying: rare book"
            w.say("You take the rare book.")
        elif w.looking_at("lamp"):
            w.obj("lamp.shade").color = "#fff0a8" if w.obj("lamp.shade").color != "#fff0a8" else "#d4b65d"
            w.say("The desk lamp flickers on." if w.obj("lamp.shade").color == "#fff0a8" else "The lamp goes dark.")

    st["open"] += max(-2.0 * dt, min(2.0 * dt, st["target"] - st["open"]))
    w.swing("secret_door", 6.15, 8.58, -105 * st["open"])

    # Subtle idle light pulse in the quiet reading room.
    if w.has("lamp.shade") and not w.obj("lamp.shade").visible:
        w.obj("lamp.shade").visible = True
