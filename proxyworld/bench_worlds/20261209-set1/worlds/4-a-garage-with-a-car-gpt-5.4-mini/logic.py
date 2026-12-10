HELP = "WASD walk, Shift run, mouse or arrows look. E or click: car doors, garage door, cabinet"

def setup(w):
    w.state.update(car_l=0.0, car_r=0.0, car_lt=0.0, car_rt=0.0, door=0.0, door_t=0.0, cab=0.0, cab_t=0.0)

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
        if w.looking_at("car.door_l", 3.5) or w.looking_at("car.body", 3.5):
            st["car_lt"] = 1 - st["car_lt"]
            w.say("The left car door clicks open." if st["car_lt"] else "The left car door closes.")
        elif w.looking_at("car.door_r", 3.5) or w.looking_at("car.body", 3.5):
            st["car_rt"] = 1 - st["car_rt"]
            w.say("The right car door clicks open." if st["car_rt"] else "The right car door closes.")
        elif w.looking_at("garage_door.panel", 5) or w.near("garage_door.panel", 2.2):
            st["door_t"] = 1 - st["door_t"]
            w.say("The garage door starts moving." if st["door_t"] else "The garage door stops.")
        elif w.looking_at("storage.door", 2.5) or w.near("storage.cabinet", 1.5):
            st["cab_t"] = 1 - st["cab_t"]
            w.say("You open the cabinet." if st["cab_t"] else "You close the cabinet.")
    st["car_l"] += max(-3*dt, min(3*dt, st["car_lt"] - st["car_l"]))
    st["car_r"] += max(-3*dt, min(3*dt, st["car_rt"] - st["car_r"]))
    st["door"] += max(-1.2*dt, min(1.2*dt, st["door_t"] - st["door"]))
    st["cab"] += max(-2*dt, min(2*dt, st["cab_t"] - st["cab"]))
    w.swing("car.door_l", 5.05, 4.4, -80 * st["car_l"])
    w.swing("car.door_r", 6.75, 4.4, 80 * st["car_r"])
    w.offset("garage_door.panel", 0, 2.9 * st["door"], 0)
    w.offset("garage_door.opener", 0, 0.0, 0)
    w.swing("storage.door", 8.22, 1.2, -95 * st["cab"])
