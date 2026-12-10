# world harness bench 2026-12-09 20:26:08

1. a living room where you can turn on the TV and fish swim in an aquarium
2. a library with a secret bookshelf door
3. a street at night with cars driving by, a traffic light and a shop you can enter
4. a beach with waves, a beach ball you can kick and seagulls flying
5. 一个可以开关灯、拉开窗帘的卧室，窗外下着雨
6. a small zoo where you can feed the animals

- **gpt-5.4-mini**: 6/6 work, 6/6 on the first try; median total 13.2 s; mean $0.0119 per world
- **gpt-6-luna**: 5/6 work, 4/6 on the first try; median total 9.8 s; mean $0.0012 per world
- **gpt-6.1-terra**: 6/6 work, 6/6 on the first try; median total 21.8 s; mean $0.0105 per world

| # | model | ok | 1st try | fixes | 1st token s | scene s | total s | $ | scene/logic lines | moved m | probed | replies | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | gpt-5.4-mini | yes | yes | 0 | 1.2 | 8.7 | 13.1 | 0.0108 | 41/49 | 1.27 | 4 | 2 |  |
| 1 | gpt-6-luna | yes | yes | 0 | 0.6 | 6.3 | 9.6 | 0.0012 | 33/32 | 0.45 | 4 | 3 |  |
| 1 | gpt-6.1-terra | yes | yes | 0 | 0.7 | 11.8 | 19.4 | 0.0117 | 32/36 | 0.71 | 4 | 2 |  |
| 2 | gpt-5.4-mini | yes | yes | 0 | 0.7 | 12.8 | 15.9 | 0.0137 | 68/31 | 0.73 | 4 | 4 |  |
| 2 | gpt-6-luna | yes | yes | 0 | 0.5 | 8.9 | 12.6 | 0.0014 | 47/36 | 1.40 | 6 | 5 |  |
| 2 | gpt-6.1-terra | yes | yes | 0 | 1.0 | 12.9 | 19.9 | 0.0087 | 34/39 | 1.40 | 5 | 6 |  |
| 3 | gpt-5.4-mini | yes | yes | 0 | 0.5 | 8.5 | 13.4 | 0.0125 | 46/60 | 1.40 | 5 | 1 |  |
| 3 | gpt-6-luna | NO | no | - | - | - | 1.9 | - | -/- | - | - | - | APIError: Invalid prompt: your prompt was flagged as potentially violating our u |
| 3 | gpt-6.1-terra | yes | yes | 0 | 0.7 | 13.9 | 22.3 | 0.0131 | 38/38 | 1.40 | 4 | 3 |  |
| 4 | gpt-5.4-mini | yes | yes | 0 | 0.3 | 5.4 | 11.7 | 0.0098 | 29/59 | 1.40 | 7 | 1 |  |
| 4 | gpt-6-luna | yes | no | 1 | 0.3 | 4.1 | 14.9 | 0.0017 | 24/59 | 1.40 | 5 | 2 | TypeError: argument of type 'Obj' is not iterable |
| 4 | gpt-6.1-terra | yes | yes | 0 | 0.6 | 11.6 | 21.9 | 0.0098 | 33/49 | 1.40 | 8 | 1 |  |
| 5 | gpt-5.4-mini | yes | yes | 0 | 0.4 | 7.4 | 11.6 | 0.0097 | 37/42 | 1.40 | 6 | 4 |  |
| 5 | gpt-6-luna | yes | yes | 0 | 0.5 | 5.0 | 8.7 | 0.0008 | 27/43 | 1.40 | 4 | 5 |  |
| 5 | gpt-6.1-terra | yes | yes | 0 | 0.6 | 13.1 | 21.7 | 0.0097 | 34/36 | 1.40 | 7 | 4 |  |
| 6 | gpt-5.4-mini | yes | yes | 0 | 0.3 | 10.3 | 17.1 | 0.0148 | 61/60 | 1.40 | 7 | 3 |  |
| 6 | gpt-6-luna | yes | yes | 0 | 0.3 | 5.8 | 9.8 | 0.0009 | 32/47 | 1.40 | 3 | 3 |  |
| 6 | gpt-6.1-terra | yes | yes | 0 | 0.6 | 10.8 | 22.0 | 0.0099 | 32/64 | 1.40 | 6 | 2 |  |
