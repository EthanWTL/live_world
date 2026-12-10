HELP = "WASD move, mouse look, E/click to interact: feed ducks, toggle campfire, picnic basket, and open either cabin door."
def setup(w):
    w.state["picnic_open"] = False
    w.state["cabin_door_open"] = False
    w.state["cabin_door_phase"] = 0.0
    w.state["fire_on"] = True
    w.state["fire_phase"] = 0.0
    w.state["cabin_room_door_open"] = False
    w.state["cabin_room_door_phase"] = 0.0
    w.hud = "Park stroll | Explore both cabin rooms; E/click interacts"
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
        if w.looking_at("cabin_room.door", 3) or w.near("cabin_room.door", 1.8):
            w.state["cabin_room_door_open"] = not w.state["cabin_room_door_open"]
            w.say("You open the new cabin room door." if w.state["cabin_room_door_open"] else "You close the new cabin room door.")
        elif w.looking_at("cabin.door", 3) or w.near("cabin.door", 1.8):
            w.state["cabin_door_open"] = not w.state["cabin_door_open"]
            w.say("You open the cabin door." if w.state["cabin_door_open"] else "You close the cabin door.")
        elif w.looking_at("picnic", 3) or w.near("picnic", 1.8):
            w.state["picnic_open"] = not w.state["picnic_open"]
            w.say("You open the picnic basket." if w.state["picnic_open"] else "You close the picnic basket.")
        elif w.looking_at("campfire", 3) or w.near("campfire", 1.8):
            w.state["fire_on"] = not w.state["fire_on"]
            w.say("The campfire flares to life." if w.state["fire_on"] else "The campfire dies down.")
        else:
            for name in ("duck1", "duck2", "duck3"):
                if w.looking_at(name, 4) or w.near(name, 2):
                    w.state["fed"] = True
                    w.say("The ducks paddle over for a snack!")
                    break
    for i, name in enumerate(("duck1", "duck2", "duck3")):
        phase = w.t * 0.45 + i * 2.1
        w.place(name, 12 + 2.5 * math.sin(phase + i), 11 + 2.4 * math.cos(phase), phase * 30)
    w.state["fire_phase"] += dt * 9
    if w.has("campfire.flame"):
        flame = w.obj("campfire.flame")
        flame.visible = w.state["fire_on"]
        flame.h = 0.22 + 0.06 * math.sin(w.state["fire_phase"])
    if w.has("campfire.glow"):
        w.obj("campfire.glow").visible = w.state["fire_on"]
    if w.has("picnic.lid"):
        w.offset("picnic.lid", 0, 0.22 if w.state["picnic_open"] else 0, 0)
    for key, door, hinge, hz in (("cabin_door_phase", "cabin.door", 24.2, 9.55),
                                   ("cabin_room_door_phase", "cabin_room.door", 24.2, 20.2)):
        target = 1.0 if w.state[key.replace("_phase", "_open")] else 0.0
        phase = w.state[key] + (target - w.state[key]) * min(1.0, dt * 2.5)
        w.state[key] = phase
        if w.has(door):
            w.swing(door, hinge, hz, -90 * phase)
    w.hud = "Park stroll | Explore both cabin rooms; E/click to interact"
