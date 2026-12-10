HELP = "WASD ходьба, Shift бег, мышь/стрелки обзор. E или клик: открыть ворота, двери машины или шкаф."

def setup(w):
    w.state.update(gate=0.0, gate_to=0.0, doors=0.0, doors_to=0.0,
                   cabinet=0.0, cabinet_to=0.0)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 +
                           (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))

    if "e" in inp.pressed or inp.click:
        if w.looking_at("garage_door") or w.near("garage_door", 2.0):
            st["gate_to"] = 1 - st["gate_to"]
            w.say("Ворота поднимаются." if st["gate_to"] else "Ворота закрываются.")
        elif w.looking_at("car_door") or w.near("car", 2.0):
            st["doors_to"] = 1 - st["doors_to"]
            w.say("Двери машины открыты." if st["doors_to"] else "Двери машины закрыты.")
        elif w.looking_at("cabinet_door") or w.near("cabinet", 1.7):
            st["cabinet_to"] = 1 - st["cabinet_to"]
            w.say("Шкаф открыт." if st["cabinet_to"] else "Шкаф закрыт.")

    st["gate"] += max(-dt * 2.0, min(dt * 2.0, st["gate_to"] - st["gate"]))
    w.offset("garage_door", 0, 2.8 * st["gate"], 0)

    st["doors"] += max(-dt * 2.0, min(dt * 2.0, st["doors_to"] - st["doors"]))
    w.offset("car_door.left", -0.45 * st["doors"], 0, 0)
    w.offset("car_door.right", 0.45 * st["doors"], 0, 0)

    st["cabinet"] += max(-dt * 2.0, min(dt * 2.0, st["cabinet_to"] - st["cabinet"]))
    w.offset("cabinet_door", -0.55 * st["cabinet"], 0, 0)
