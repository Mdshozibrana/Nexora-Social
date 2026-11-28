"""Phase-47 tests, converted by Phase 212 (owner Nov 28: keep only
Archery, Forest Drive, Runner Rush, Island Plane Landing): the seven
classics this suite once registered (Pong, Space Invaders,
Minesweeper, Snake, Tetris, Breakout, Memory Match) are REMOVED.
Removal guards: none of their ids, names or board CSS may remain;
the 4 kept games stay registered. (The removed names appear once
in the games.js header comment, as the removal record — name
checks run against the body below that comment.)"""
JS = open("webapp/games.js").read()
CSS = open("webapp/style.css").read()
JS_BODY = JS.split("were removed in Phase 212.\n", 1)[1]

for gid in ('id: "pong"', 'id: "invaders"', 'id: "mines"',
            'id: "snake"', 'id: "tetris"', 'id: "breakout"',
            'id: "memory"'):
    assert gid not in JS, gid
for marker in ("Space Invaders", "Minesweeper", "first to 7"):
    assert marker not in JS_BODY, marker
assert "mine-grid" not in JS and "mine-grid" not in CSS
assert ".mine-cell" not in CSS and ".mine-open" not in CSS
assert JS.count("registerGame({") == 4, JS.count("registerGame({")
for gid in ('id: "archery"', 'id: "forest-drive"',
            'id: "runner-rush"', 'id: "plane-landing"'):
    assert gid in JS, gid
print("seven classics removed OK (Phase 212 guards)")

print("PHASE-47 TESTS PASSED")
