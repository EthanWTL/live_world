HELP = "WASD walk, Shift run, mouse or arrows look. E or click: wardrobe, lamp, book, dog"

def setup(w):
    w.state.update(door=0.0, door_to=0.0, lamp=False, book=False, pet=0.0, walk=0.0, dog=(3.4, 2.4))

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    # look and walk
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))
    # interact with what the player looks at
    if "e" in inp.pressed or inp.click:
        if w.looking_at("wardrobe_door") or w.looking_at("wardrobe"):
            st["door_to"] = 1 - st["door_to"]
            w.say("The wardrobe door creaks open." if st["door_to"] else "You close the wardrobe.")
        elif w.looking_at("lamp"):
            st["lamp"] = not st["lamp"]
            w.obj("lamp.shade").color = "#fff1a8" if st["lamp"] else "#77746a"
            w.say("Click. The lamp is on." if st["lamp"] else "The lamp goes dark.")
        elif w.looking_at("book") and not st["book"]:
            st["book"] = True
            w.obj("book").visible = False
            w.hud = "Carrying: red book"
            w.say("You pick up the red book.")
        elif w.looking_at("dog") or w.near("dog", 1.0):
            st["pet"] = 2.5
            w.say("The dog stops, looks at you and wags its tail.")
    # the wardrobe door eases toward open/closed, turning on its hinge
    st["door"] += max(-2 * dt, min(2 * dt, st["door_to"] - st["door"]))
    w.swing("wardrobe_door", 4.38, 2.92, -100 * st["door"])
    # the dog walks a loop on the rug; when petted it stops, faces you and hops
    if st["pet"] > 0:
        st["pet"] -= dt
        x, z = st["dog"]
        w.place("dog", x, z, math.degrees(math.atan2(c.x - x, c.z - z)), dy=abs(math.sin(w.t * 9)) * 0.08)
    else:
        st["walk"] += dt * 0.45
        a = st["walk"]
        st["dog"] = (2.4 + 1.0 * math.cos(a), 2.4 + 0.7 * math.sin(a))
        w.place("dog", st["dog"][0], st["dog"][1], math.degrees(math.atan2(-1.0 * math.sin(a), 0.7 * math.cos(a))))
