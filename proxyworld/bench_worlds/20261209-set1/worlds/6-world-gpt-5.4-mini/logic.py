HELP = "WASD移动，鼠标或方向键看向四周。E或点击：买饮料、通过闸机。"

def setup(w):
    w.state.update(gate=0.0, gate_to=0.0, vend=False, arm=0.0, arm_to=0.0, pulse=0.0)

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 + (("up" in h) - ("down" in h)) * 60 * dt))
    f, s = ("w" in h) - ("s" in h), ("d" in h) - ("a" in h)
    if f or s:
        sp = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + sp * (f * math.sin(a) + s * math.cos(a)),
                             c.z + sp * (f * math.cos(a) - s * math.sin(a)))
    if "e" in inp.pressed or inp.click:
        if w.near("vending.body", 1.8) or w.looking_at("vending.body", 3):
            st["vend"] = True
            w.obj("vending.slot").color = "#ffd76a"
            w.say("你在自动售货机上买了一瓶饮料。")
        elif w.near("gate.post_l", 1.6) or w.looking_at("gate.reader", 3):
            st["gate_to"] = 1 - st["gate_to"]
            st["arm_to"] = 1 - st["arm_to"]
            w.say("闸机已打开。" if st["gate_to"] else "闸机已关闭。")
    st["gate"] += max(-2 * dt, min(2 * dt, st["gate_to"] - st["gate"]))
    st["arm"] += max(-3 * dt, min(3 * dt, st["arm_to"] - st["arm"]))
    w.offset("gate.arm_l", -0.45 * st["gate"] * st["arm"], 0, 0)
    w.offset("gate.arm_r", 0.45 * st["gate"] * st["arm"], 0, 0)
    w.obj("gate.reader").color = "#57f0a8" if st["gate"] > 0.5 else "#3ddc97"
    if st["vend"]:
        t = 0.5 + 0.5 * math.sin(w.t * 7)
        w.obj("vending.slot").color = "#ffd76a" if t > 0.5 else "#d9dde3"
        w.obj("vending_tray.drawer").x = 10.7
        w.obj("vending_tray.drawer").z = 13.98 + 0.12 * math.sin(w.t * 6) * 0.5
