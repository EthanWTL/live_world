HELP = "WASD move, mouse look, E or click to feed the ducks; explore the pond and bench."
def setup(w):
    w.state["fed"] = False
    w.hud = "Park stroll | Ducks fed: no | Find a duck and press E or click"
def update(w, inp, dt):
    c = w.cam
    speed = 2.8 if "shift" in inp.held else 1.4
    yaw = c.yaw * 3.141592653589793 / 180
    forward = (1 if "w" in inp.held else 0) - (1 if "s" in inp.held else 0)
    side = (1 if "d" in inp.held else 0) - (1 if "a" in inp.held else 0)
    dx = (math.sin(yaw) * forward + math.cos(yaw) * side) * speed * dt
    dz = (math.cos(yaw) * forward - math.sin(yaw) * side) * speed * dt
    c.x, c.z = w.collide(c.x + dx, c.z + dz)
    c.yaw += inp.mouse_dx * 0.15 + ((1 if "right" in inp.held else 0) - (1 if "left" in inp.held else 0)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + ((1 if "up" in inp.held else 0) - (1 if "down" in inp.held else 0)) * 70 * dt))
    if "e" in inp.pressed or inp.click:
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
    w.hud = "Park stroll | Ducks fed: " + ("yes" if w.state["fed"] else "no") + " | E/click near a duck to feed"
