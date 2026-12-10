HELP = "WASD walk, mouse or arrows look. E or click: enter the shop at the door, watch the traffic light, cars pass by."

def setup(w):
    w.state.update(shop_open=False, light=0.0, phase=0.0, cars=[-6.0, 7.0, 19.0], dir=[1, -1, 1], entered=False)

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
    st["phase"] += dt

    if "e" in inp.pressed or inp.click:
        if w.near("shop.door", 1.6) or w.looking_at("shop.door", 4):
            st["shop_open"] = not st["shop_open"]
            w.say("The shop door opens. You can go inside." if st["shop_open"] else "The shop door closes.")
        elif w.looking_at("traffic") or w.near("traffic.housing", 3.0):
            w.say("Red, yellow, green. The light is changing.")

    open_amt = 1.0 if st["shop_open"] else 0.0
    w.offset("shop.door", 0.65 * open_amt, 0, 0.2 * open_amt)
    w.swing("shop.door", 13.95, 30.7, -95 * open_amt)

    t = st["phase"] % 9.0
    light = 0
    if t < 3.0:
        light = 0
    elif t < 4.0:
        light = 1
    else:
        light = 2
    for nm in ("traffic.red", "traffic.yellow", "traffic.green"):
        w.obj(nm).color = "#222222"
    w.obj(["traffic.red", "traffic.yellow", "traffic.green"][light]).color = ["#ff4040", "#ffd84a", "#5bff79"][light]

    speed = 3.2 * dt
    for i, x in enumerate(st["cars"]):
        d = st["dir"][i]
        x += d * speed * (1.2 + 0.15 * i)
        if x > 22:
            x = -6
        if x < -6:
            x = 22
        st["cars"][i] = x
    w.place("car1", st["cars"][0], 6.0, 90)
    w.place("car2", st["cars"][1], 34.0, -90)
    w.place("car3", st["cars"][2], -2.0, 90)

    # make the shop interior feel entered when the player goes through the doorway
    if st["shop_open"] and w.near("shop.door", 2.0):
        if not st["entered"]:
            st["entered"] = True
            w.say("Warm light spills from the shop.")
    else:
        st["entered"] = False
