HELP = "WASD行走，Shift跑步，鼠标或方向键观察；E或点击购票、买饮料和刷闸机。"

def setup(w):
    w.state.update(ticket=False, drink=False, left=0.0, right=0.0,
                   left_until=0.0, right_until=0.0)
    w.obj("drink.can").visible = False
    w.hud = "车票：无"

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx * 0.15 + (("right" in h) - ("left" in h)) * 90 * dt
    c.pitch = max(-80, min(80, c.pitch - inp.mouse_dy * 0.15 +
                           (("up" in h) - ("down" in h)) * 60 * dt))
    f = ("w" in h) - ("s" in h)
    s = ("d" in h) - ("a" in h)
    if f or s:
        step = (2.8 if "shift" in h else 1.4) * dt / math.hypot(f, s)
        a = math.radians(c.yaw)
        c.x, c.z = w.collide(c.x + step * (f * math.sin(a) + s * math.cos(a)),
                             c.z + step * (f * math.cos(a) - s * math.sin(a)))

    if "e" in inp.pressed or inp.click:
        if w.looking_at("ticket_machine"):
            st["ticket"] = not st["ticket"]
            w.obj("ticket_machine.screen").color = "#72efac" if st["ticket"] else "#a6dce7"
            w.hud = "车票：有" if st["ticket"] else "车票：无"
            w.say("取出一张车票。" if st["ticket"] else "车票已退回。")
        elif w.looking_at("machine"):
            st["drink"] = not st["drink"]
            w.obj("drink.can").visible = st["drink"]
            w.obj("machine.button").color = "#75e9a6" if st["drink"] else "#e8c34a"
            w.say("饮料落入取货口。" if st["drink"] else "饮料已取走。")
        elif (w.looking_at("gate_left") or w.looking_at("flap_left") or
              w.looking_at("gate_center") or w.looking_at("gate_right") or
              w.looking_at("flap_right")):
            if st["ticket"]:
                if w.looking_at("gate_right") or w.looking_at("flap_right"):
                    side = "right"
                elif w.looking_at("gate_left") or w.looking_at("flap_left"):
                    side = "left"
                else:
                    side = "left" if c.x < 6 else "right"
                st[side + "_until"] = w.t + 5.0
                w.obj("gate_" + side + ".reader").color = "#69e59d"
                w.say("验票成功，闸门打开五秒。")
            else:
                w.obj("gate_center.reader").color = "#ed6a60"
                w.say("请先在售票机购买车票。")

    for side, hinge in (("left", 4.725), ("right", 7.275)):
        active = w.t < st[side + "_until"]
        panel = w.obj("flap_" + side + ".panel")
        if not active and abs(c.x - hinge) < 1.1 and abs(c.z - 9) < 0.6:
            active = True
        target = 1.0 if active else 0.0
        st[side] += max(-2 * dt, min(2 * dt, target - st[side]))
        w.offset("flap_" + side, 0, -0.67 * st[side], 0)
        panel.solid = st[side] < 0.9
        if not active:
            w.obj("gate_" + side + ".reader").color = "#285b6b"
