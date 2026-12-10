HELP = "WASD walk, mouse or arrows look. E or click: car doors, roll-up garage door."

def setup(w):
    w.state.update(car=0.0, car_to=0.0, left=0.0, left_to=0.0, right=0.0, right_to=0.0, gate=0.0, gate_to=0.0)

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
        if w.looking_at("car.door_l") or w.looking_at("car.body") or w.near("car", 1.8):
            st["left_to"] = 1 - st["left_to"]
            st["right_to"] = 1 - st["right_to"]
            w.say("The car doors swing open." if st["left_to"] else "The car doors close.")
        elif w.looking_at("garage_door.panel") or w.looking_at("garage_door.motor") or w.near("garage_door", 2.0):
            st["gate_to"] = 1 - st["gate_to"]
            w.say("The roll-up garage door starts moving." if st["gate_to"] else "The garage door rolls down.")
    st["left"] += max(-2*dt, min(2*dt, st["left_to"] - st["left"]))
    st["right"] += max(-2*dt, min(2*dt, st["right_to"] - st["right"]))
    st["gate"] += max(-1.5*dt, min(1.5*dt, st["gate_to"] - st["gate"]))
    w.swing("car.door_l", 3.03, 6.55, -70 * st["left"])
    w.swing("car.door_r", 4.97, 6.55, 70 * st["right"])
    w.offset("garage_door.panel", 0, 2.35 * st["gate"], 0)
    w.offset("garage_door.slats", 0, 2.35 * st["gate"], 0)
    w.offset("garage_door.motor", 0, 2.35 * st["gate"], 0)
    w.offset("garage_door.lamp", 0, 2.35 * st["gate"], 0)
