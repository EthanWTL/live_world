HELP = "WASD move, mouse look, E/click to feed ducks, toggle the campfire, or open the picnic basket."
def setup(w):
    w.state["picnic_open"] = False
    w.state["picnic_phase"] = 0.0
    w.hud = "Park stroll | Ducks fed: no | Campfire: burning | Picnic basket: closed"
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
        if w.looking_at("picnic", 3) or w.near("picnic", 1.8):
            w.state["picnic_open"] = not w.state["picnic_open"]
            w.say("You open the picnic basket." if w.state["picnic_open"] else "You close the picnic basket.")
            acted = True
        if not acted and (w.looking_at("campfire", 3) or w.near("campfire", 1.8)):
            w.state["fire_on"] = not w.state["fire_on"]
            w.say("The campfire " + ("flares to life." if w.state["fire_on"] else "dies down."))
            acted = True
        if not acted:
            for name in ("duck1", "duck2", "duck3"):
                if w.looking_at(name, 4) or w.near(name, 2):
                    w.state["fed"] = True
                    w.say("The ducks paddle over for a snack!")
                    acted = True
                    break
    for i, name in enumerate(("duck1", "duck2", "duck3")):
        phase = w.t * 0.45 + i * 2.1
        x = 12 + 2.5 * math.sin(phase + i)
        z = 11 + 2.4 * math.cos(phase)
        w.place(name, x, z, phase * 30)
    w.state["fire_phase"] += dt * 9
    if w.has("campfire.flame"):
        flame = w.obj("campfire.flame")
        flame.visible = w.state["fire_on"]
        flame.h = 0.22 + 0.06 * math.sin(w.state["fire_phase"])
    if w.has("campfire.glow"):
        w.obj("campfire.glow").visible = w.state["fire_on"]
    w.state["picnic_phase"] += dt * 3
    if w.has("picnic.lid"):
        w.offset("picnic.lid", 0, 0.22 if w.state["picnic_open"] else 0, 0)
    w.hud = "Park stroll | Ducks fed: " + ("yes" if w.state.get("fed", False) else "no") + " | Campfire: " + ("burning" if w.state.get("fire_on", True) else "out") + " | Picnic basket: " + ("open" if w.state["picnic_open"] else "closed") + " | E/click to interact"
