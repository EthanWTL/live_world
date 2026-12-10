HELP = "WASD移动，Shift跑步，鼠标或方向键转头；E或点击开关灯、拉动窗帘。"

def setup(w):
    w.state.update(light=False, curtain=0.0, curtain_to=0.0)
    w.hud = "灯：关｜窗帘：合"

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
        if w.looking_at("switch") or w.looking_at("lamp") or w.looking_at("ceiling_light"):
            st["light"] = not st["light"]
            color = "#fff0a3" if st["light"] else "#77746a"
            w.obj("lamp.shade").color = color
            w.obj("ceiling_light.fixture").color = color
            w.obj("switch.button").color = "#f5e4a1" if st["light"] else "#aaa69e"
            w.say("灯亮了。" if st["light"] else "灯关了。")
        elif w.looking_at("curtain_left") or w.looking_at("curtain_right") or w.looking_at("window"):
            st["curtain_to"] = 1.0 - st["curtain_to"]
            w.say("你拉开窗帘，看见窗外的雨。" if st["curtain_to"] else "你合上了窗帘。")
        w.hud = "灯：%s｜窗帘：%s" % ("开" if st["light"] else "关", "开" if st["curtain_to"] else "合")
    st["curtain"] += max(-2 * dt, min(2 * dt, st["curtain_to"] - st["curtain"]))
    w.offset("curtain_left", -0.58 * st["curtain"], 0, 0)
    w.offset("curtain_right", 0.58 * st["curtain"], 0, 0)
    for name, phase, speed in (("rain.one", 0.0, 1.2), ("rain.two", 0.4, 1.5),
                               ("rain.three", 0.8, 1.3), ("rain.four", 0.2, 1.6),
                               ("rain.five", 0.6, 1.4)):
        p = w.obj(name)
        p.y = 1.25 + ((phase - w.t * speed) % 1.0) * 1.0
