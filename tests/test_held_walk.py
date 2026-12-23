"""The held walk of a timed island step (handoff 194)."""
import numpy as np
import pytest

from agent.env import CombatConfig, HadesCombatEnv, combat
from agent.env.actions import DASH, IDLE
from agent.env.navigation import LavaView, Navigator
from agent.input.watchdog import CombatInputWatchdog
from agent.macro import planner
from test_asphodel_crossings import island_grid
from test_env_combat import FakeBridge, FakeClock, FakeController, scene

EAST, WEST = 1, 5
CIRCLE = "B_MiniBoss02"


class Game:
    """A walk of the env against a clock. `frames`: when each next frame comes after a press."""

    def __init__(self, monkeypatch, *, x=-600.0, room=CIRCLE, watchdog=False, **config):
        self.clock, self.bridge, self.controller = FakeClock(), FakeBridge(), FakeController()
        monkeypatch.setattr(combat, "time", self.clock)
        grid = island_grid()
        monkeypatch.setattr(planner, "load", lambda name: grid)
        self.x, self.room, self.frame = x, room, 0
        self.frames, self.down, self.up, self.extra, self.events = (0.05, 0.1), [], [], {}, []
        self.publish()
        dog = (CombatInputWatchdog(self.controller, lambda: None, lambda event, **f: self.events.append((event, f)))
               if watchdog else None)
        self.env = HadesCombatEnv(self.bridge, self.controller, config=CombatConfig(**config), input_watchdog=dog)
        self.env.reset()
        self.controller.on_apply = self.press
        self.controller.release_all = lambda: self.up.append(self.clock.now)
        self.env.approach_pulse = self.env.navigation_paused = True

    def publish(self, *, age=0.0):
        obs = scene(name=self.room, enemies=[{"id": 1, "x": 425, "y": 12.5}])
        obs["hero"].update(x=self.x, y=12.5)
        obs["doors"] = [{"id": 10, "x": 425, "y": 12.5}]
        obs.update(self.extra)
        self.bridge.publish(self.frame, obs)
        self.bridge.latest_obs.t = self.clock.time() - age
        self.frame += 1

    def press(self):
        self.down.append(self.clock.now)
        for delay in self.frames:
            self.clock.after(delay, self.publish)

    def step(self, move=EAST, button=IDLE):
        """Seconds the key was down, or None if the step left it down."""
        self.down.clear(), self.up.clear()
        self.env.step(np.array([move, button, 0]))
        return self.up[0] - self.down[0] if self.up else None


@pytest.fixture
def game(monkeypatch):
    return Game(monkeypatch)


def test_the_key_stays_down_until_the_frames_of_the_step(game):
    assert game.step() == pytest.approx(0.1, abs=0.006)
    game.frames = (0.08, 0.17)
    assert game.step() == pytest.approx(0.17, abs=0.006)


def test_the_step_does_not_wait_again_after_the_walk(game):
    began = game.clock.now
    game.step()
    assert game.clock.now - began < 0.12


def test_late_frames_do_not_hold_the_key_longer_than_allowed(game):
    game.frames = (0.5, 0.9)
    assert game.step() == pytest.approx(combat.HELD_WALK_LONGEST, abs=0.03)
    assert game.clock.now >= 0.9


@pytest.mark.parametrize("room", ["B_Combat02", "B_Boss01"])
def test_other_rooms_keep_the_timed_press(monkeypatch, room):
    game = Game(monkeypatch, room=room)
    game.frames = (0.2, 0.3)
    assert game.step() == pytest.approx(combat.island_walk_seconds(1.0))


def test_the_hold_shrinks_towards_the_lava(monkeypatch):
    """The lava starts at x = 55."""
    holds = []
    for x in range(-420, -80, 10):
        game = Game(monkeypatch, x=float(x))
        game.frames = (0.5, 0.9)
        holds.append(game.step())
        if holds[-1] > 0.101:
            assert x + combat.held_walk_reach(holds[-1] - 0.006) < 55
    assert holds[0] > 0.25 and holds[-1] == pytest.approx(0.1)


def test_not_after_a_dash(game):
    game.frames = (0.2, 0.3)
    game.step(button=DASH)
    assert game.step() == pytest.approx(0.1)
    game.clock.now += combat.HELD_WALK_AFTER_DASH
    game.publish()
    assert game.step() > 0.2


def test_not_while_another_heading_is_still_held(game):
    game.frames = (0.2, 0.25)
    game.env.approach_pulse = False
    assert game.step(WEST) is None  # an ordinary walk keeps its key
    game.env.approach_pulse = True
    assert game.step(EAST) == pytest.approx(0.1)
    assert game.step(EAST) > 0.2  # every key is up again


def test_a_held_walk_leaves_no_heading_behind(game):
    game.frames = (0.2, 0.25)
    assert game.step(EAST) > 0.2
    assert game.step(WEST) > 0.2


def test_not_on_an_old_observation(game):
    game.frames = (0.2, 0.25)
    game.publish(age=0.15)
    assert game.step() == pytest.approx(0.1)


def test_not_while_magma_falls_or_across_a_drawn_trap(monkeypatch):
    for extra in ({"magmaLandings": [{"x": 0, "y": 0}]},
                  {"traps": [{"id": 5, "name": "SpikeTrap", "x": -400, "y": 12.5, "active": True}]}):
        game = Game(monkeypatch)
        game.frames = (0.2, 0.25)
        game.extra = extra
        game.publish()
        assert game.step() in (None, pytest.approx(0.1))


@pytest.mark.parametrize("speed, held", [(1.0, True), (2.0, False)])
def test_only_at_normal_speed(monkeypatch, speed, held):
    game = Game(monkeypatch, game_speed=speed)
    game.frames = (0.2, 0.25)
    assert (game.step() > 0.2) == held


def test_the_key_is_released_when_the_walk_is_interrupted(game):
    def stop(message):
        if game.down:
            raise RuntimeError("stop")
    game.env._check_observations = stop
    with pytest.raises(RuntimeError):
        game.step()
    assert game.up and game.up[0] - game.down[0] < 0.01


def test_the_walk_is_logged_for_the_live_check(monkeypatch):
    game = Game(monkeypatch, watchdog=True)
    game.step()
    (_, row), = [event for event in game.events if event[0] == "held_walk"]
    assert row["movement"] == "right" and row["held"] == pytest.approx(0.1, abs=0.006)
    assert row["allowed"] == pytest.approx(0.3, abs=0.03)
    action, = [fields for event, fields in game.events if event == "action"]
    assert action["movement"] == "right"


def test_the_margin_covers_the_furthest_recorded_walk():
    assert combat.HELD_WALK_MARGIN > 88
    assert combat.held_walk_reach(0.3) == pytest.approx(328)


def test_clear_ahead_ends_before_a_zone():
    view = LavaView({}, island_grid(), None)
    look = dict(least=100.0, most=300.0)
    assert 100 <= view.clear_ahead((-600.0, 12.5), EAST, [(-350.0, 12.5, 60.0)], **look) < 190


def test_clear_ahead_needs_a_mapped_dry_floor(monkeypatch):
    grid = island_grid()
    view = LavaView({}, grid, None)
    look = dict(least=100.0, most=300.0)
    assert view.clear_ahead((-600.0, 12.5), EAST, **look) == 300
    assert 100 <= view.clear_ahead((-150.0, 12.5), EAST, **look) < 205
    assert view.clear_ahead((0.0, 12.5), EAST, **look) == 0
    assert view.clear_ahead((100.0, 12.5), WEST, **look) == 0  # in the lava
    assert view.clear_ahead((-600.0, 12.5), 3, **look) == 0    # a wall
    assert LavaView({}).clear_ahead((-600.0, 12.5), EAST, **look) == 0
    monkeypatch.setattr(planner, "load", lambda name: None)
    obs = scene(name=CIRCLE)
    assert Navigator().clear_ahead(obs, EAST, **look) == 0
