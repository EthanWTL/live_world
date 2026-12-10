HELP = "WASD移动，Shift奔跑，鼠标或方向键视角。按E或点击电视开关；猫会在客厅走动。"

def setup(w):
    w.state.update(tv=False, cat_t=0.0)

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
        if w.looking_at("tv") or w.near("tv", 2.2):
            st["tv"] = not st["tv"]
            w.obj("tv.screen").color = "#397fc2" if st["tv"] else "#20252b"
            w.obj("tv.led").color = "#62e4ff" if st["tv"] else "#777777"
            w.say("电视打开了。" if st["tv"] else "电视关掉了。")
        elif w.looking_at("cat") or w.near("cat", 1.2):
            w.say("你轻轻摸了摸猫。")

    st["cat_t"] += dt * 0.48
    a = st["cat_t"]
    x, z = 3.4 + 1.15 * math.cos(a), 3.65 + 1.0 * math.sin(a)
    yaw = math.degrees(math.atan2(-1.0 * math.sin(a), 1.0 * math.cos(a)))
    w.place("cat", x, z, yaw, dy=abs(math.sin(a * 5)) * 0.025)

    # 鱼在鱼缸里轻轻游动
    q = w.t * 2.0
    w.offset("fish_tank", 0.09 * math.sin(q), 0, 0.06 * math.cos(q))
