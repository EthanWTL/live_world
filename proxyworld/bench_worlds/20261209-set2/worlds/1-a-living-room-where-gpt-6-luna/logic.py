HELP = "WASD move, Shift run, mouse/arrows look. E or click the TV to turn it on or off; watch the aquarium fish."

def setup(w):
    w.state.update(tv=False, fish_phase=0.0)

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
        if w.looking_at("tv", 4) or w.looking_at("tv.screen", 4) or w.near("tv", 2.0):
            st["tv"] = not st["tv"]
            w.obj("tv.glass").color = "#4a82a3" if st["tv"] else "#263a4a"
            w.obj("tv.light").color = "#39d6e8" if st["tv"] else "#8a2323"
            w.say("The TV flickers on." if st["tv"] else "The TV goes dark.")
        elif w.looking_at("aquarium", 3) or w.near("aquarium", 1.5):
            w.say("Colorful fish glide through the clear blue water.")
        else:
            w.say("Nothing happens. Try the TV or aquarium.")

    st["fish_phase"] += dt
    p = st["fish_phase"]
    for name, ox, oz, speed in (("fish_a", 5.4, 3.0, 0.65), ("fish_b", 5.95, 3.25, -0.48)):
        x = ox + 0.22 * math.sin(p * speed)
        z = oz + 0.08 * math.sin(p * speed * 1.4)
        w.place(name, x, z, 90 if math.cos(p * speed) >= 0 else 270)
