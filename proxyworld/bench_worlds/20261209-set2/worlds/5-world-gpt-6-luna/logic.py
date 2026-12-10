HELP = "WASD移动，Shift奔跑，鼠标或方向键转向；E或点击开关床头灯、拉开或合上窗帘。"

def setup(w):
    w.state.update(lamp=False, curtains=0.0, curtains_to=0.0, rain_phase=0.0)
    w.hud = "卧室：灯光与窗帘"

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
        if w.looking_at("lamp", 3) or w.near("lamp", 1.5):
            st["lamp"] = not st["lamp"]
            w.obj("lamp.shade").color = "#fff0b3" if st["lamp"] else "#d5c49b"
            w.say("床头灯打开了。" if st["lamp"] else "床头灯关掉了。")
        elif w.looking_at("curtain_left", 4) or w.looking_at("curtain_right", 4):
            st["curtains_to"] = 1.0 - st["curtains_to"]
            w.say("窗帘正在拉开。" if st["curtains_to"] else "窗帘正在合上。")
        else:
            w.say("试试床头灯或窗帘。")

    st["curtains"] += max(-2.0 * dt, min(2.0 * dt, st["curtains_to"] - st["curtains"]))
    # Draw the two curtains sliding outward from the center.
    w.offset("curtain_left", -0.82 * st["curtains"], 0, 0)
    w.offset("curtain_right", 0.82 * st["curtains"], 0, 0)

    # Rain streaks continuously descend outside the window, then restart above it.
    st["rain_phase"] += dt
    for i in range(1, 6):
        name = "rain.drop" + str(i)
        obj = w.obj(name)
        y = obj.base[1] + obj.h * 0.5 - (st["rain_phase"] * (1.7 + i * 0.11) % 2.5)
        if y < 0.05:
            y += 2.5
        w.offset(name, 0, y - obj.base[1], 0)
