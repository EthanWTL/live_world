HELP = "WASD move, mouse look, E or click to feed the ducks; explore the pond and sit by the bench."
def setup(w):
    w.state["fed"] = False
    w.hud = "Park stroll | Ducks fed: no | Find a duck and press E or click"
def update(w, inp, dt):
    c = w.cam
    speed = 2.8 if "shift" in inp.held else 1.4
    yaw = c.yaw * pi / 180
    forward = ("w" in inp.held) - ("s" in inp.held)
    side = ("d" in inp.held) - ("a" in inp.held)
    dx = (sin(yaw) * forward + cos(yaw) * side) * speed * dt
    dz = (cos(yaw) * forward - sin(yaw) * side) * speed * dt
    c.x, c.z = w.collide(c.x + dx, c.z + dz)
    c.yaw += inp.mouse_dx * 0.15 + (("right" in inp.held) - ("left" in inp.held)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in inp.held) - ("down" in inp.held)) * 70 * dt))
    if inp.pressed and ("e" in inp.pressed or inp.click):
        for name in ("duck1", "duck2", "duck3"):
            if w.looking_at(name, 4) or w.near(name, 2):
                w.state["fed"] = True
                w.say("The ducks paddle over for a snack!")
                break
    for i, name in enumerate(("duck1", "duck2", "duck3")):
        phase = w.t * 0.45 + i * 2.1
        x = 12 + 2.5 * sin(phase + i)
        z = 11 + 2.4 * cos(phase)
        w.place(name, x, z, phase * 30)
    w.hud = "Park stroll | Ducks fed: " + ("yes" if w.state["fed"] else "no") + " | E/click near a duck to feed"
