HELP = "WASD ходить, Shift бежать, мышь/стрелки смотреть. E или клик по хлебу на полках — взять; нажмите E ещё раз у полки, чтобы взять следующий."

def setup(w):
    w.state.update(bread=0, taken=set())
    w.hud = "Хлеб: 0"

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
        for i in range(1, 10):
            name = "bread" + str(i)
            if name not in st["taken"] and (w.looking_at(name, 3.0) or w.near(name, 1.5)):
                st["taken"].add(name)
                w.obj(name).visible = False
                st["bread"] += 1
                w.hud = "Хлеб: " + str(st["bread"])
                w.say("Вы взяли хлеб.")
                break
        else:
            if w.near("shelf", 2.0):
                w.say("На полке есть свежий хлеб — посмотрите на буханку и нажмите E.")
            else:
                w.say("Подойдите к полке и выберите буханку взглядом.")
