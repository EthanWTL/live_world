HELP = "WASD to walk, Shift to hurry, mouse or arrows to look. Aim at bread and press E or click to take it."

def setup(w):
    w.cam.fov = 75
    s = w.state
    s.update(bread=[], count=0, taking=None)
    rng = random

    def box(id, x, y, z, a, b, c, color, yaw=0):
        w.add("box", id, x, y, z, (a, b, c), color, yaw)

    def loaf(x, y, z, r, angle):
        name = "bread" + str(len(s["bread"]))
        s["bread"].append(name)
        color = rng.choice(("#a76430", "#b87537", "#92562c", "#c48b4d"))
        w.add("sphere", name + ".crust", x, y, z, r, color)
        for j, part in ((-1, ".score_a"), (1, ".score_b")):
            box(name + part, x + j*r*.29, y + 1.87*r, z,
                r*.10, .010, r*.85, "#e9c694", angle + j*25)

    for i in range(13):
        for k, y in enumerate((.68, 1.09, 1.54)):
            if k == 0 and i % 3 == 2:
                continue
            r = (.112, .141, .145)[k] * rng.uniform(.90, 1.04)
            loaf(.47, y, 1.27 + i*.304, r, 20)

    for xs, y, r in (
        ((1.29, 2.14, 3.14, 4.02), .25, .180),
        ((1.13, 1.39, 1.65, 1.91, 2.17, 2.43, 2.96, 3.28, 3.76, 4.12), .72, .119),
        ((1.42, 1.92, 2.42, 2.90, 3.22, 3.54, 3.86), 1.18, .144),
    ):
        for x in xs:
            loaf(x, y, 5.39, r, 0)

    for i in range(6):
        box("tray" + str(i) + ".board", 4.19, .91 + i*.036, 2.31,
            .52, .036, .47, "#ba824d")
    for i in range(5):
        box("bag" + str(i) + ".paper", 4.64 + i*.065, 1.12, 1.65,
            .045, .33 + i*.025, .35, "#d0ab7e", 7)
    for i in range(4):
        box("window_post" + str(i) + ".bar", 5.15, 1.18, 2.94 + i*.92,
            .055, 1.77, .047, "#38312b")
    for i, y in enumerate((1.18, 2.04, 2.905)):
        box("window_rail" + str(i) + ".bar", 5.15, y, 4.32,
            .07, .045, 2.82, "#38312b")
    for i in range(12):
        box("grout_x" + str(i) + ".line", .18 + i*.44, .001, 2.9,
            .009, .002, 5.8, "#b79a85")
    for i in range(13):
        box("grout_z" + str(i) + ".line", 2.6, .001, .26 + i*.44,
            5.2, .002, .009, "#b79a85")
    w.hud = "Bread collected: 0"

def update(w, inp, dt):
    c = w.cam
    keys = inp.held
    c.yaw = (c.yaw + .15*inp.mouse_dx
             + 100*dt*(("right" in keys) - ("left" in keys))) % 360
    c.pitch = max(-80, min(80, c.pitch - .15*inp.mouse_dy
                           + 80*dt*(("up" in keys) - ("down" in keys))))
    f = ("w" in keys) - ("s" in keys)
    r = ("d" in keys) - ("a" in keys)
    if f or r:
        a = math.radians(c.yaw)
        v = dt*(2.8 if "shift" in keys else 1.4)/math.hypot(f, r)
        c.x, c.z = w.collide(c.x + v*(f*math.sin(a) + r*math.cos(a)),
                             c.z + v*(f*math.cos(a) - r*math.sin(a)))

    s = w.state
    if s["taking"] is not None:
        name, t, dx, dz = s["taking"]
        u = min(1, (w.t - t)/.5)
        e = u*u*(3 - 2*u)
        w.offset(name, dx*e, .13*math.sin(math.pi*u) - .36*e, dz*e)
        if u >= 1:
            w.remove(name)
            s["bread"].remove(name)
            s["taking"] = None
            s["count"] += 1
            w.hud = "Bread collected: " + str(s["count"])

    if ("e" in inp.pressed or inp.click) and s["taking"] is None:
        hits = [name for name in s["bread"] if w.looking_at(name, 1.55)]
        if hits:
            name = min(hits, key=w.dist)
            p = w.obj(name + ".crust")
            s["taking"] = (name, w.t, (c.x - p.x)*.72, (c.z - p.z)*.72)
            w.say("You take a loaf from the shelf.")
        elif s["bread"]:
            w.say("Move closer and aim at a loaf.")
        else:
            w.say("The bread shelves are empty.")
