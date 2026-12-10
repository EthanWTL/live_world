HELP = "WASD walk, Shift run, mouse/arrows look. E or click near a duck to feed it; approach the bench."

def setup(w):
    w.state.update(feed=0.0, ducks=[(7.0,8.0),(10.2,9.0),(8.8,11.8),(11.5,11.1)], phase=[0.0,1.7,3.1,4.8])

def update(w, inp, dt):
    c, h, st = w.cam, inp.held, w.state
    c.yaw += inp.mouse_dx*0.15 + (("right" in h)-("left" in h))*90*dt
    c.pitch = max(-80,min(80,c.pitch-inp.mouse_dy*0.15+(("up" in h)-("down" in h))*60*dt))
    f, s = ("w" in h)-("s" in h), ("d" in h)-("a" in h)
    if f or s:
        step=(2.8 if "shift" in h else 1.4)*dt/math.hypot(f,s)
        a=math.radians(c.yaw)
        c.x,c.z=w.collide(c.x+step*(f*math.sin(a)+s*math.cos(a)),
                         c.z+step*(f*math.cos(a)-s*math.sin(a)))
    if ("e" in inp.pressed or inp.click):
        for i in range(4):
            name="duck"+str(i+1)
            if w.near(name,1.5) or w.looking_at(name,2.5):
                st["feed"]=3.0
                w.say("The duck quacks and paddles eagerly toward you.")
                break
        if w.near("bench",1.8) or w.looking_at("bench",2.5):
            w.say("A peaceful place to rest beside the pond.")
    st["feed"]=max(0,st["feed"]-dt)
    for i in range(4):
        phase=st["phase"][i]+w.t*(0.34 if st["feed"]<=0 else 0.18)
        x=9+2.35*math.cos(phase+i*1.7)
        z=10+2.35*math.sin(phase+i*1.7)
        st["ducks"][i]=(x,z)
        name="duck"+str(i+1)
        # All three primitive parts glide together, with a gentle bob.
        w.place(name,x,z,phase*57,dy=0.025*math.sin(w.t*3+i))
