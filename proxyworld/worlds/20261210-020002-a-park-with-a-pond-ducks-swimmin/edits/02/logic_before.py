HELP = "WASD move, mouse look, E or click to feed ducks or toggle the campfire."
def setup(w):
    w.state["fed"] = False
    w.state["fire_on"] = True
    w.state["fire_phase"] = 0.0
    w.hud = "Park stroll | Ducks fed: no | Campfire: burning"
def update(w, inp, dt):
    c = w.cam
    speed = 2.8 if "shift" in inp.held else 1.4
    yaw = c.yaw * math.pi / 180
    forward = (1 if "w" in inp.held else 0) - (1 if "s" in inp.held else 0)
    side = (1 if "d" in inp.held else 0) - (1 if "a" in inp.held else 0)
    dx = (math.sin(yaw) * forward + math.cos(yaw) * side) * speed * dt
    dz = (math.cos(yaw) * forward - math.sin(yaw) * side) * speed * dt
    c.x, c.z = w.collide(c.x + dx, c.z + dz)
    c.yaw += inp.mouse_dx * 0.15 + ((1 if "right" in inp.held else 0) - (1 if "left" in inp.held else 0)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + ((1 if "up" in inp.held else 0) - (1 if "down" in inp.held else 0)) * 70 * dt))
    if "e" in inp.pressed or inp.click:
        acted = False
        if w.looking_at("campfire", 3) or w.near("campfire", 1.8):
            w.state["fire_on"] = not w.state["fire_on"]
            w.say("The campfire " + ("flares to life." if w.state["fire_on"] else "dies down."))
            acted = True
        if not acted:
            for name in ("duck1", "duck2", "duck3"):
                if w.looking_at(name, 4) or w.near(name, 2):
                    w.state["fed"] = True
                    w.say("The ducks paddle over for a snack!")
                    break
    for i, name in enumerate(("duck1", "duck2", "duck3")):
        phase = w.t * 0.45 + i * 2.1
        x = 12 + 2.5 * math.sin(phase + i)
        z = 11 + 2.4 * math.cos(phase)
        w.place(name, x, z, phase * 30)
    w.state["fire_phase"] += dt * 9
    if w.has("campfire.flame"):
        w.obj("campfire.flame").visible = w.state["fire_on"]
        w.obj("campfire.flame").h = 0.22 + 0.06 * math.sin(w.state["fire_phase"])
    if w.has("campfire.glow"):
        w.obj("campfire.glow").visible = w.state["fire_on"]
    w.hud = "Park stroll | Ducks fed: " + ("yes" if w.state["fed"] else "no") + " | Campfire: " + ("burning" if w.state["fire_on"] else "out") + " | E/click to toggle"
