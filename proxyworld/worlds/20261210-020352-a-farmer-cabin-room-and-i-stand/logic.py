HELP = "WASD move, mouse look, E or click to light the lantern, open the chest, or open the farm gate and explore the fields."
def setup(w):
    w.state["lantern"] = 0
    w.state["chest"] = 0
    w.state["yard_door"] = 0
    w.state["farm_gate_open"] = 0
    w.hud = "Farmer's cabin | Explore the farm fields through the gate"
    w.add("box", "farm_gate.panel", 0.18, 1.05, -1.1, (0.12, 2.1, 1.4), "#68452c", solid=True)
def update(w, inp, dt):
    c = w.cam
    speed = 2.8 if "shift" in inp.held else 1.4
    yaw = math.radians(c.yaw)
    f = ("w" in inp.held) - ("s" in inp.held)
    r = ("d" in inp.held) - ("a" in inp.held)
    dx = (math.sin(yaw) * f + math.cos(yaw) * r) * speed * dt
    dz = (math.cos(yaw) * f - math.sin(yaw) * r) * speed * dt
    c.x, c.z = w.collide(c.x + dx, c.z + dz)
    c.yaw += inp.mouse_dx * 0.15 + (("right" in inp.held) - ("left" in inp.held)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in inp.held) - ("down" in inp.held)) * 70 * dt))
    if inp.pressed.intersection({"e"}) or inp.click:
        if w.looking_at("lantern", 3) or w.near("lantern", 1.7):
            w.state["lantern"] = 1 - w.state["lantern"]
            w.obj("lantern.glow").visible = bool(w.state["lantern"])
            w.say("The lantern flickers to life." if w.state["lantern"] else "The lantern goes dark.")
        elif w.looking_at("chest", 3) or w.near("chest", 1.7):
            w.state["chest"] = 1 - w.state["chest"]
            w.offset("chest", 0, 0.45 * w.state["chest"], 0)
            w.say("The chest opens." if w.state["chest"] else "The chest closes.")
        elif w.looking_at("farm_gate", 3) or w.near("farm_gate", 2):
            w.state["farm_gate_open"] = 1 - w.state["farm_gate_open"]
            w.swing("farm_gate", 0.18, -1.8, 95 * w.state["farm_gate_open"])
            w.say("The farm gate swings open." if w.state["farm_gate_open"] else "The farm gate closes.")
        elif w.near("door", 1.8):
            w.state["yard_door"] = 1 - w.state["yard_door"]
            w.say("The cabin doorway is clear." if w.state["yard_door"] else "You leave the doorway open.")
