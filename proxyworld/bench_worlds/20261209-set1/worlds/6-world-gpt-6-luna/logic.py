HELP = "WASD移动，Shift奔跑，鼠标或方向键观察。按E或点击自动售货机购买饮料，靠近闸机刷票通行。"

def setup(w):
    w.state.update(machine=0, gate=0.0, gate_to=0.0, ticket=False, drink=False)
    w.hud = "车票：无 | 饮料：无"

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
        if w.looking_at("vending") or w.near("vending", 1.8):
            if not st["drink"]:
                st["drink"] = True
                w.obj("vending.flap").color = "#55c979"
                w.obj("vending.screen").color = "#fff18a"
                st["machine"] = 1
                w.hud = "车票：有 | 饮料：已购买"
                w.say("饮料已售出，取货口亮了起来。")
            else:
                w.say("售货机显示：欢迎再次光临。")
        elif w.looking_at("ticket.machine") or w.near("ticket.machine", 1.5):
            st["ticket"] = True
            w.obj("ticket.screen").color = "#fff18a"
            w.hud = "车票：有 | 饮料：" + ("已购买" if st["drink"] else "无")
            w.say("车票已出票，拿好后前往闸机。")
        elif w.looking_at("gate.left") or w.looking_at("gate.right") or w.near("gate.left", 1.4) or w.near("gate.right", 1.4):
            if st["ticket"]:
                st["gate_to"] = 1.0 - st["gate_to"]
                w.say("车票验证通过，闸机正在开启。" if st["gate_to"] else "闸机关闭。")
            else:
                w.say("请先在售票机购买车票。")

    st["gate"] += max(-dt * 2.5, min(dt * 2.5, st["gate_to"] - st["gate"]))
    for name, sign in (("gate.left.arm", 1), ("gate.right.arm", -1)):
        # Swinging arms visibly rotate out of the passage; return to barrier when closed.
        if st["gate"] > 0.02:
            w.obj(name).visible = False
        else:
            w.obj(name).visible = True
    if st["gate"] >= 0.98:
        w.hud = "闸机已开启 | 车票：" + ("有" if st["ticket"] else "无") + " | 饮料：" + ("已购买" if st["drink"] else "无")
