# hand-made test scene (the LLM will write this same format)
room 7 9 2.8 floor=#b8946a wall=#e8e4dc ceil=#f5f5f3
start 3.5 0.8 0
# entrance wall (z=0)
box door 3.5 0 0.03 0.95 2.1 0.06 #8b6b4a solid=0
sphere door.handle 3.85 0.95 0.08 0.03 #c0c0c0
# kitchen side (right)
box fridge 6.6 0 0.6 0.75 1.9 0.75 #cfd3d6
box counter 6.6 0 2.6 0.7 0.9 3.0 #ededed
box counter.top 6.6 0.9 2.6 0.75 0.04 3.0 #3b3b3b
box kettle 6.6 0.94 2.0 0.18 0.22 0.18 #b5302a
# dining (left)
box dining.top 2.0 0.72 2.8 1.6 0.05 0.9 #dcd7cf
cyl dining.base 2.0 0 2.8 0.08 0.72 #2e2e2e
box chair1.seat 1.5 0 2.1 0.45 0.47 0.45 #3a3a3a
box chair1.back 1.5 0.47 1.9 0.45 0.45 0.06 #3a3a3a
box chair2.seat 2.5 0 2.1 0.45 0.47 0.45 #3a3a3a
box chair2.back 2.5 0.47 1.9 0.45 0.45 0.06 #3a3a3a
box chair3.seat 1.5 0 3.5 0.45 0.47 0.45 #3a3a3a
box chair3.back 1.5 0.47 3.7 0.45 0.45 0.06 #3a3a3a
box chair4.seat 2.5 0 3.5 0.45 0.47 0.45 #3a3a3a
box chair4.back 2.5 0.47 3.7 0.45 0.45 0.06 #3a3a3a
box art 0.03 1.3 3.0 0.04 0.7 1.0 #3f6e8c
# ceiling fan over the table (spins)
cyl fan.rod 2.0 2.55 2.8 0.02 0.25 #555555
cyl fan.hub 2.0 2.45 2.8 0.1 0.12 #555555
box fan.blade1 2.0 2.5 2.8 1.2 0.02 0.14 #6b4f3a
box fan.blade2 2.0 2.5 2.8 0.14 0.02 1.2 #6b4f3a
spin fan 120
# living area (far end), sofa faces the TV on the far wall
box rug 3.5 0 6.9 3.0 0.02 2.2 #c9b79c
box sofa.seat 3.5 0 5.6 2.4 0.45 0.95 #5d6b78
box sofa.back 3.5 0.45 5.2 2.4 0.45 0.2 #56636f
box sofa.arm_l 2.2 0 5.6 0.2 0.65 0.95 #56636f
box sofa.arm_r 4.8 0 5.6 0.2 0.65 0.95 #56636f
box coffee.base 3.5 0 6.9 1.0 0.35 0.45 #5a3f29
box coffee.top 3.5 0.35 6.9 1.2 0.06 0.6 #7a5638
box armchair.seat 5.8 0 7.0 0.85 0.45 0.85 #a8643a
box armchair.back 6.2 0.45 7.0 0.2 0.45 0.85 #a8643a
box tv.stand 3.5 0 8.75 2.0 0.45 0.4 #2b2b2b
box tv.screen 3.5 0.75 8.93 1.6 0.92 0.06 #0d0d10
box shelf 0.2 0 6.5 0.4 2.0 1.6 #8a6a4a
box books.a 0.43 1.05 6.2 0.06 0.28 0.8 #b04a3a
box books.b 0.43 1.45 6.7 0.06 0.25 0.9 #3a6a9a
cyl lamp.base 1.6 0 5.0 0.18 0.03 #2a2a2a
cyl lamp.pole 1.6 0 5.0 0.03 1.55 #2a2a2a
cyl lamp.shade 1.6 1.4 5.0 0.22 0.3 #f1e6c8
cyl plant.pot 0.5 0 8.5 0.25 0.45 #c8c2b8
sphere plant.leaves 0.5 0.4 8.5 0.45 #3f7d3a
box window 6.97 0.9 6.5 0.06 1.4 2.0 #bcd9f0 solid=0
box window2 1.6 1.0 8.97 1.2 1.2 0.06 #bcd9f0 solid=0
cyl ceilinglamp 3.5 2.75 6.9 0.3 0.05 #fff5d6 solid=0
# things that keep moving ("world is alive")
cyl robovac.body 4.0 0 3.0 0.17 0.09 #222222
cyl robovac.top 4.0 0.09 3.0 0.1 0.015 #3a7bd5
move robovac 0.3 4.0 3.0 5.5 3.0 5.5 4.3 4.0 4.3
box cat.legs 1.5 0 7.9 0.12 0.12 0.32 #b06f2e
box cat.body 1.5 0.12 7.9 0.16 0.18 0.42 #d4883b
sphere cat.head 1.5 0.2 8.17 0.09 #d4883b
box cat.tail 1.5 0.24 7.6 0.04 0.04 0.25 #d4883b
move cat 0.5 1.5 7.9 5.2 7.9
