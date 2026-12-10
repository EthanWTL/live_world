HELP = "WASD walk, Shift run, mouse or arrows look. E or click: collect food at the kiosk, then feed animals at their fences."

def setup(w):
    w.state.update(food=0, fed_lion=False, fed_deer=False,
                   lion_x=3.5, lion_z=8.0, deer_x=12.5, deer_z=8.0)
    w.hud = "Food: 0 | Animals fed: 0/2"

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
        if w.looking_at("food") or w.near("kiosk", 1.5):
            st["food"] = 2
            w.obj("food.box").color = "#f3ca7b"
            w.say("You collect two portions of animal food.")
        elif w.near("lion_fence", 1.5) and 6.5 < c.z < 9.5:
            if st["fed_lion"]:
                w.say("The lion has already eaten.")
            elif st["food"] == 0:
                w.say("Collect food from the kiosk first.")
            else:
                st["food"] -= 1
                st["fed_lion"] = True
                w.add("cyl", "lion_food.meal", 5.25, 0.12, 8, (0.18, 0.08), "#a65338")
                w.say("You put food in the lion's bowl. The lion comes over!")
        elif w.near("deer_fence", 1.5) and 6.5 < c.z < 9.5:
            if st["fed_deer"]:
                w.say("The deer has already eaten.")
            elif st["food"] == 0:
                w.say("Collect food from the kiosk first.")
            else:
                st["food"] -= 1
                st["fed_deer"] = True
                w.add("cyl", "deer_food.meal", 10.75, 0.12, 8, (0.18, 0.08), "#6c9b43")
                w.say("You put greens in the deer's bowl. The deer comes over!")
        w.hud = "Food: %d | Animals fed: %d/2" % (
            st["food"], int(st["fed_lion"]) + int(st["fed_deer"]))

    for name, home_x, target_x, phase in (("lion", 3.5, 5.0, 0), ("deer", 12.5, 11.0, 2)):
        if st["fed_" + name]:
            tx, tz = target_x, 8.0
        else:
            tx = home_x + 0.65 * math.sin(w.t * 0.4 + phase)
            tz = 8.0 + 0.65 * math.cos(w.t * 0.4 + phase)
        xkey, zkey = name + "_x", name + "_z"
        dx, dz = tx - st[xkey], tz - st[zkey]
        distance = math.hypot(dx, dz)
        if distance > 0.01:
            step = min(distance, dt * 0.8)
            st[xkey] += dx / distance * step
            st[zkey] += dz / distance * step
            yaw = math.degrees(math.atan2(dx, dz))
        else:
            yaw = 90 if name == "lion" else -90
        w.place(name, st[xkey], st[zkey], yaw)
