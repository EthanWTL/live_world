HELP = "WASD移动，鼠标看向；E或点击：开关灯、拉开/合上窗帘。去窗边看雨。"

def setup(w):
    w.state.update(light=False, curtain=0.0, curtain_to=0.0, rain=0.0)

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
        if w.looking_at("ceiling_lamp.shade", 3.5) or w.looking_at("lamp.shade", 2.0):
            st["light"] = not st["light"]
            col = "#fff2b3" if st["light"] else "#e5d9a8"
            w.obj("ceiling_lamp.shade").color = col
            w.obj("ceiling_lamp.glow").visible = st["light"]
            w.say("灯亮了。" if st["light"] else "灯关了。")
        elif w.looking_at("curtain_l", 2.5) or w.looking_at("curtain_r", 2.5) or w.near("window.frame", 2.0):
            st["curtain_to"] = 1.0 - st["curtain_to"]
            w.say("你拉开了窗帘。" if st["curtain_to"] > 0.5 else "你把窗帘拉回来了。")
    st["curtain"] += max(-2*dt, min(2*dt, st["curtain_to"] - st["curtain"]))
    left_x = 6.82 - 0.35 * st["curtain"]
    right_x = 6.82 + 0.35 * st["curtain"]
    w.obj("curtain_l").x = left_x
    w.obj("curtain_r").x = right_x
    w.obj("curtain_l").w = 0.14
    w.obj("curtain_r").w = 0.14
    rain_phase = w.t * 4.0
    for i, name in enumerate(["rain.drop1", "rain.drop2", "rain.drop3", "rain.drop4"]):
        o = w.obj(name)
        o.y = 1.9 - ((rain_phase + i * 0.7) % 1.2) * 0.9
        o.z = 1.45 + i * 0.35
        o.visible = True
    if st["light"]:
        w.hud = "灯已开启 | 窗帘: 拉开" if st["curtain"] > 0.5 else "灯已开启 | 窗帘: 关闭"
    else:
        w.hud = "灯已关闭 | 窗帘: 拉开" if st["curtain"] > 0.5 else "灯已关闭 | 窗帘: 关闭"
