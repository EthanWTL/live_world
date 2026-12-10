HELP = "WASD walk, mouse look. E or click: take feed at the kiosk, then feed the animals you look at."

def setup(w):
    w.state.update(feed=0, goat_anim=0.0, deer_anim=0.0, monkey_anim=0.0, duck_t=0.0, penguin=0.0, fed=0)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        step = 1.4 * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))
    if "e" in inp.pressed or inp.click:
        if w.near("feed.bucket", 1.6) or w.looking_at("kiosk", 4):
            st["feed"] = 3
            w.obj("feed.bucket").color = "#e88a53"
            w.say("You scoop up three servings of animal feed.")
        elif st["feed"] > 0:
            if w.looking_at("goat", 3) or w.near("goat", 1.5):
                st["feed"] -= 1
                st["goat_anim"] = 1.2
                st["fed"] += 1
                w.say("The goat munches the feed and nudges the fence.")
            elif w.looking_at("deer", 3) or w.near("deer", 1.8):
                st["feed"] -= 1
                st["deer_anim"] = 1.0
                st["fed"] += 1
                w.say("The deer takes the feed gently from your hand.")
            elif w.looking_at("monkey", 3) or w.near("monkey", 1.5):
                st["feed"] -= 1
                st["monkey_anim"] = 1.4
                st["fed"] += 1
                w.say("The monkey grabs the snack and chatters happily.")
            elif w.looking_at("penguin", 3) or w.near("penguin", 1.5):
                st["feed"] -= 1
                st["penguin"] = 1.0
                st["fed"] += 1
                w.say("The penguin pecks at the fishy treat.")
    st["goat_anim"] = max(0.0, st["goat_anim"] - dt)
    st["deer_anim"] = max(0.0, st["deer_anim"] - dt)
    st["monkey_anim"] = max(0.0, st["monkey_anim"] - dt)
    st["penguin"] = max(0.0, st["penguin"] - dt)
    st["duck_t"] += dt * 0.6
    g = 11.0 + 0.12 * math.sin(w.t * 8) if st["goat_anim"] <= 0 else 11.0 + 0.2 * math.sin(w.t * 18)
    w.place("goat", g, 5.5, 20 * math.sin(w.t * 1.6), dy=0.03 * math.sin(w.t * 12) + 0.08 * st["goat_anim"])
    d = 14.5 + 0.08 * math.sin(w.t * 1.3)
    w.place("deer", d, 5.3, -15 + 10 * math.sin(w.t * 0.8), dy=0.02 * math.sin(w.t * 10) + 0.05 * st["deer_anim"])
    mx = 6.0 + 0.18 * math.cos(w.t * 1.7) + 0.08 * math.sin(w.t * 5) * (1 if st["monkey_anim"] > 0 else 0)
    mz = 11.0 + 0.18 * math.sin(w.t * 1.4)
    w.place("monkey", mx, mz, 180 + 20 * math.sin(w.t * 3), dy=0.05 * abs(math.sin(w.t * 9)) + 0.12 * st["monkey_anim"])
    p = 9.6
    w.place("penguin", p, 11.2, 0, dy=0.03 * math.sin(w.t * 14) + 0.08 * st["penguin"])
    w.obj("pond.duck").x = 14.0 + 0.6 * math.cos(st["duck_t"])
    w.obj("pond.duck").z = 9.8 + 0.35 * math.sin(st["duck_t"] * 1.7)
    w.obj("pond.duck2").x = 14.4 + 0.5 * math.cos(st["duck_t"] * 1.2 + 1.0)
    w.obj("pond.duck2").z = 10.0 + 0.28 * math.sin(st["duck_t"] * 1.5 + 0.7)
    w.hud = f"Feed servings: {st['feed']}   Animals fed: {st['fed']}"
