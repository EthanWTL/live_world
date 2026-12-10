HELP = "WASD move, mouse look, E/click to interact. Explore the farmer's cabin room and open its door."
def setup(w):
    w.state["farmer_room_door_open"] = False
    w.state["farmer_room_door_phase"] = 0.0
    w.state["farmer_feed_taken"] = False
    w.hud = "Park stroll | Farmer's cabin room: open the door and explore"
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
        if w.looking_at("farmer_room.door", 3) or w.near("farmer_room.door", 1.8):
            w.state["farmer_room_door_open"] = not w.state["farmer_room_door_open"]
            w.say("The farmer's cabin room door opens." if w.state["farmer_room_door_open"] else "The farmer's cabin room door closes.")
        elif w.looking_at("farmer_room.feed_sack", 3) or w.near("farmer_room.feed_sack", 1.5):
            if not w.state["farmer_feed_taken"]:
                w.state["farmer_feed_taken"] = True
                w.obj("farmer_room.feed_sack").visible = False
                w.say("You pick up a sack of duck feed.")
            else:
                w.state["farmer_feed_taken"] = False
                w.obj("farmer_room.feed_sack").visible = True
                w.say("You put the feed sack back.")
    target = 1.0 if w.state["farmer_room_door_open"] else 0.0
    phase = w.state["farmer_room_door_phase"]
    phase += (target - phase) * min(1.0, dt * 2.5)
    w.state["farmer_room_door_phase"] = phase
    w.swing("farmer_room.door", 24.2, 26.4, -90 * phase)
