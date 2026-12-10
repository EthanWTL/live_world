# world harness bench 2026-12-09 20:22:50

1. a cozy bedroom at night with a sleeping cat, a record player and a ceiling fan
2. a small bakery where you can take bread from the shelves
3. a park with a pond, ducks swimming around and a bench
4. a garage with a car whose doors open and a roll-up garage door
5. a kitchen where you can open the fridge, turn on the stove and the kettle starts to steam
6. 一个有自动售货机和闸机的地铁站

- **gpt-5.4-mini**: 6/6 work, 6/6 on the first try; median total 12.3 s; mean $0.0111 per world
- **gpt-6-luna**: 6/6 work, 6/6 on the first try; median total 11.2 s; mean $0.0011 per world
- **gpt-6.1-terra**: 6/6 work, 6/6 on the first try; median total 22.0 s; mean $0.0100 per world

| # | model | ok | 1st try | fixes | 1st token s | scene s | total s | $ | scene/logic lines | moved m | probed | replies | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | gpt-5.4-mini | yes | yes | 0 | 1.8 | 9.4 | 14.0 | 0.0114 | 44/52 | 1.40 | 4 | 5 |  |
| 1 | gpt-6-luna | yes | yes | 0 | 1.0 | 7.2 | 11.2 | 0.0010 | 36/42 | 1.40 | 4 | 6 |  |
| 1 | gpt-6.1-terra | yes | yes | 0 | 1.2 | 14.0 | 22.7 | 0.0099 | 33/50 | 1.40 | 7 | 7 |  |
| 2 | gpt-5.4-mini | yes | yes | 0 | 1.1 | 13.5 | 16.2 | 0.0141 | 71/34 | 1.40 | 3 | 1 |  |
| 2 | gpt-6-luna | yes | yes | 0 | 0.9 | 8.0 | 10.9 | 0.0012 | 41/32 | 0.69 | 1 | 2 |  |
| 2 | gpt-6.1-terra | yes | yes | 0 | 1.2 | 14.4 | 19.8 | 0.0086 | 35/33 | 1.40 | 4 | 1 |  |
| 3 | gpt-5.4-mini | yes | yes | 0 | 1.2 | 8.2 | 12.2 | 0.0102 | 45/41 | 1.40 | 6 | 2 |  |
| 3 | gpt-6-luna | yes | yes | 0 | 0.7 | 7.6 | 11.1 | 0.0013 | 44/33 | 1.30 | 1 | 1 |  |
| 3 | gpt-6.1-terra | yes | yes | 0 | 1.2 | 11.8 | 19.0 | 0.0113 | 32/36 | 1.40 | 4 | 2 |  |
| 4 | gpt-5.4-mini | yes | yes | 0 | 0.6 | 8.5 | 12.0 | 0.0105 | 42/37 | 1.40 | 3 | 4 |  |
| 4 | gpt-6-luna | yes | yes | 0 | 0.5 | 7.0 | 10.4 | 0.0010 | 35/38 | 1.40 | 5 | 4 |  |
| 4 | gpt-6.1-terra | yes | yes | 0 | 0.6 | 14.0 | 23.8 | 0.0105 | 36/46 | 1.40 | 7 | 4 |  |
| 5 | gpt-5.4-mini | yes | yes | 0 | 0.5 | 7.8 | 12.4 | 0.0108 | 42/49 | 1.40 | 3 | 4 |  |
| 5 | gpt-6-luna | yes | yes | 0 | 0.9 | 7.4 | 12.0 | 0.0010 | 37/42 | 1.40 | 4 | 4 |  |
| 5 | gpt-6.1-terra | yes | yes | 0 | 0.8 | 12.9 | 21.3 | 0.0094 | 34/40 | 1.40 | 6 | 4 |  |
| 6 | gpt-5.4-mini | yes | yes | 0 | 0.4 | 7.8 | 11.4 | 0.0099 | 43/34 | 1.40 | 3 | 3 |  |
| 6 | gpt-6-luna | yes | yes | 0 | 1.0 | 8.8 | 13.6 | 0.0012 | 43/50 | 1.40 | 3 | 3 |  |
| 6 | gpt-6.1-terra | yes | yes | 0 | 0.9 | 13.3 | 23.4 | 0.0104 | 34/60 | 1.40 | 8 | 5 |  |
