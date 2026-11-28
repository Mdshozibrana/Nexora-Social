"""Phase-52 tests, converted by Phase 212 (owner Nov 28: keep only
Archery, Forest Drive, Runner Rush, Island Plane Landing): Flappy
Bird, 2048 and Pac-Man — and the other seven classics — are REMOVED.
Removal guards: none of their ids, names, board CSS or slide/merge
logic may remain; the 4 kept games stay registered. (The removed
names appear once in the games.js header comment, as the removal
record — name checks run against the body below that comment.)"""
JS = open("webapp/games.js").read()
CSS = open("webapp/style.css").read()
JS_BODY = JS.split("were removed in Phase 212.\n", 1)[1]

for gid in ('id: "flappy"', 'id: "g2048"', 'id: "pacman"',
            'id: "snake"', 'id: "tetris"', 'id: "breakout"',
            'id: "memory"', 'id: "pong"', 'id: "invaders"',
            'id: "mines"'):
    assert gid not in JS, gid
assert JS.count("registerGame({") == 4, JS.count("registerGame({")
for marker in ("Flappy Bird", "Pac-Man", "chase the 2048 tile"):
    assert marker not in JS_BODY, marker
assert "g2048-grid" not in JS and "g2048-grid" not in CSS
assert ".g2048-cell" not in CSS
for gid in ('id: "archery"', 'id: "forest-drive"',
            'id: "runner-rush"', 'id: "plane-landing"'):
    assert gid in JS, gid
print("ten classics removed OK (Phase 212 guards)")

print("PHASE-52 TESTS PASSED")
