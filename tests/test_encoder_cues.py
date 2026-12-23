"""No attack cue of an enemy out of view reaches the learned policy (handoff 170).

Every path that builds its input is driven end to end: the encoder itself, the
live env, a PPO rollout, the evaluation script and the cloning dataset."""
import json

import numpy as np
import pytest

from agent.env import CombatConfig, HadesCombatEnv
from agent.env.observations import (
    ATTACK_MEMORY_S, BASE_SIZE, CUE_START, ENEMY_CUE_FIELDS, HERO_CUE_FIELDS, OBSERVATION_SIZE, HistoryEncoder,
)
from agent.learn.dataset import build_dataset
from agent.learn.network import ActorCritic, save_checkpoint
from scripts import eval_policy, train_ppo
from test_env_combat import harness, scene  # noqa: F401 (harness is a fixture)

HERO_X = 100  # test_env_combat.scene
INSIDE, SIDE = HERO_X + 800, HERO_X + 1000  # the cue box reaches 910 to each side
LAUNCH = BASE_SIZE  # first enemy slot of the attack block
POSE, POSE_AGE, BEAM = (CUE_START + len(HERO_CUE_FIELDS) + ENEMY_CUE_FIELDS.index(name)
                        for name in ("windup", "windup_age", "beam_fire"))
IDLE = np.array([0, 0, 0])


def frames(places, *, cue=True, room="RoomA", start=0.05):
    """One decision per place, two bridge frames (0.1 s) apart. The pose and
    the launch both began `start` seconds before the first."""
    out = []
    for index, x in enumerate(places):
        age = round(start + 0.1 * index, 2)
        fields = {"windup": {"kind": "pose", "name": "Charge", "ago": age}, "firedAgo": age,
                  "beamFiredAgo": age, "leaping": True} if cue else {}
        out.append(scene(name=room, enemies=[
            {"id": 1, "name": "HeavyRanged", "x": x, "y": 200, "angle": 180, "hpFrac": 1, **fields}]))
    return out


def through_encoder(observations, _harness, _tmp_path, _monkeypatch):
    encoder, vectors = HistoryEncoder(), []
    for index, obs in enumerate(observations):
        vectors.append(encoder.encode(obs, 10 + 2 * index))
        encoder.record_action(IDLE)
    return vectors


def live_env(observations, rig):
    """The real env over a fake game that shows the next observation after each action."""
    bridge, controller, clock = rig
    coming = iter(enumerate(observations))

    def publish():
        index, obs = next(coming)
        bridge.publish(10 + 2 * index, obs)

    publish()
    controller.on_apply = lambda: clock.after(0.01, publish)
    return HadesCombatEnv(bridge, controller, config=CombatConfig(max_steps=len(observations) - 1))


def through_env(observations, rig, _tmp_path, _monkeypatch):
    env = live_env(observations, rig)
    return [env.reset()[0], *(env.step(IDLE)[0] for _ in observations[1:])]


def through_script(script, observations, rig, tmp_path, monkeypatch):
    """The script's own episode function, recording what the network is given."""
    checkpoint = tmp_path / "bc.pt"
    save_checkpoint(checkpoint, ActorCritic(), {"kind": "bc"})
    env, given, episodes = live_env(observations, rig), [], []
    decide = ActorCritic.decide

    def spy(self, observation, **options):
        given.append(np.array(observation))
        decide(self, observation, **options)
        return IDLE.copy(), 0.0, 0.0  # the same presses whatever the weights

    def run_live(_args, *, episode_fn, **_options):
        observation, info = env.reset()
        episodes.append(episode_fn(env, observation, info, lambda _info: None))
        return 0

    with monkeypatch.context() as patch:
        patch.setattr(ActorCritic, "decide", spy)
        patch.setattr(script, "run_live", run_live)
        assert script.main([str(checkpoint), "--device", "cpu"]) == 0
    assert len(episodes) == 1
    return given


def through_ppo(*args):
    return through_script(train_ppo, *args)


def through_evaluation(*args):
    return through_script(eval_policy, *args)


def write_log(path, observations):
    path.write_text("".join(json.dumps({"f": 10 + 2 * index, "k": "obs", "d": {"obs": obs}}) + "\n"
                            for index, obs in enumerate(observations)), encoding="utf-8")
    return path


def through_dataset(observations, _harness, tmp_path, _monkeypatch):
    return build_dataset([write_log(tmp_path / "bridge.jsonl", observations)]).observations


# PPO and evaluation decide on every observation but the last.
PATHS = [through_encoder, through_env, through_ppo, through_evaluation, through_dataset]


@pytest.fixture(params=PATHS, ids=lambda path: path.__name__.removeprefix("through_"))
def encoded(request, harness, tmp_path, monkeypatch):  # noqa: F811
    return lambda observations: np.array(request.param(observations, harness, tmp_path, monkeypatch))


def test_only_a_cue_in_view_changes_the_input(encoded):
    away, quiet = encoded(frames([SIDE] * 5)), encoded(frames([SIDE] * 5, cue=False))
    assert len(away) >= 4 and away.shape[1] == OBSERVATION_SIZE
    np.testing.assert_array_equal(away, quiet)
    shown, still = encoded(frames([INSIDE] * 5)), encoded(frames([INSIDE] * 5, cue=False))
    assert (shown != still).any(axis=1).all()
    assert shown[:, LAUNCH].all() and shown[:, POSE].all() and shown[0, BEAM]
    assert not still[:, [LAUNCH, POSE, POSE_AGE, BEAM]].any()


def test_an_attack_counts_from_when_it_was_first_seen(encoded):
    # Fired and wound up off screen, then in view from the third decision.
    seen = encoded(frames([SIDE, SIDE, INSIDE, INSIDE, INSIDE]))[:4]
    assert not seen[:, LAUNCH].any()
    np.testing.assert_array_equal(seen[:, POSE], [0, 0, 1, 1])
    np.testing.assert_allclose(seen[:, POSE_AGE] * ATTACK_MEMORY_S, [0, 0, 0, 0.1], atol=1e-6)


def pose_age(vector):
    assert vector[POSE] == 1
    return pytest.approx(vector[POSE_AGE] * ATTACK_MEMORY_S)


def test_reset_forgets_what_was_out_of_view():
    out, back = frames([SIDE, INSIDE], start=0.3)
    encoder = HistoryEncoder()
    encoder.encode(out, 10)
    assert pose_age(encoder.encode(back, 12)) == 0  # it walked into view
    encoder.reset()
    encoder.encode(out, 10)
    encoder.reset()
    assert pose_age(encoder.encode(back, 12)) == 0.4  # a first decision takes ages as exported


def test_reset_forgets_the_last_picture():
    view = {"x": HERO_X - 1000, "y": 200, "halfWidth": 1066, "halfHeight": 600}
    first, second = frames([INSIDE, INSIDE])
    encoder = HistoryEncoder()
    encoder.encode({**first, "view": view}, 10)
    assert encoder.encode(second, 12)[POSE] == 0  # still held to the last picture
    encoder.reset()
    assert encoder.encode(second, 12)[POSE] == 1


def test_a_new_episode_of_the_env_starts_the_filter_afresh(harness):  # noqa: F811
    out, back = frames([SIDE, INSIDE], start=0.3)
    env = live_env([out, back], harness)
    env.reset()
    assert pose_age(env.step(IDLE)[0]) == 0
    harness[0].publish(20, out)
    env.reset()
    harness[0].publish(22, back)
    assert pose_age(env.reset()[0]) == 0.4


def test_a_new_room_visit_starts_the_filter_afresh(harness):  # noqa: F811
    # The env encodes the first frame of the next room before any reset.
    def arrive(room, depth):
        out, back = frames([SIDE, INSIDE], start=0.3)
        back["room"].update(name=room, depth=depth)
        env = live_env([out, back, back], harness)  # a third, so the step limit does not end it
        env.reset()
        vector, _, _, _, info = env.step(IDLE)
        assert info["outcome"] == (None if (room, depth) == ("RoomA", 2) else "room_changed")
        return pose_age(vector)

    assert arrive("RoomA", 2) == 0
    assert arrive("RoomB", 2) == 0.4
    assert arrive("RoomA", 3) == 0.4


def test_the_dataset_starts_the_filter_afresh_per_episode_and_log(tmp_path):
    def last(*observations, more=()):
        logs = [write_log(tmp_path / f"{index}.jsonl", rows) for index, rows in enumerate((observations, more)) if rows]
        return pose_age(build_dataset(logs).observations[-1])

    out, back = frames([SIDE, INSIDE], start=0.3)
    assert last(out, back) == 0
    pause = {**out, "room": {**out["room"], "combat": False}}
    assert last(out, pause, back) == 0.4                      # the next wave in the same room
    assert last(out, {**back, "room": {**back["room"], "name": "RoomB"}}) == 0.4
    assert last(out, {**back, "room": {**back["room"], "depth": 3}}) == 0.4
    assert last(out, more=[back]) == 0.4


def test_encoding_one_frame_twice_does_not_age_or_renew_a_cue():
    # A step timeout re-reads the frame after the action was recorded.
    out, back = frames([SIDE, INSIDE], start=0.3)
    encoder = HistoryEncoder()
    encoder.encode(out, 10)
    first = encoder.encode(back, 12)
    encoder.record_action(IDLE)
    again = encoder.encode(back, 12)
    assert pose_age(first) == pose_age(again) == 0
    assert first[LAUNCH] == again[LAUNCH] == 0


def test_the_heuristic_still_gets_the_env_observation_as_sent(harness):  # noqa: F811
    # It applies its own CueView, with its own clock. Filtering twice would
    # hand it ages already rewritten.
    out, back = frames([SIDE, INSIDE], start=0.3)
    env = live_env([out, back], harness)
    vector, info = env.reset()
    assert vector[POSE] == 0 and info["raw_obs"] == out
    vector, _, _, _, info = env.step(IDLE)
    assert pose_age(vector) == 0 and info["raw_obs"] == {**back, "elapsed_frames": 2}


def test_a_launch_during_skipped_frames_out_of_view_stays_unknown():
    seen, back = frames([INSIDE, INSIDE])
    seen["enemies"][0].update(firedAgo=0.1)
    out = {**seen, "enemies": [{**seen["enemies"][0], "x": SIDE, "firedAgo": 0.2}]}
    back["enemies"][0].update(firedAgo=0.5)  # 40 frames later: a second launch, unseen
    encoder = HistoryEncoder()
    assert encoder.encode(seen, 10)[LAUNCH] > 0
    encoder.encode(out, 12)
    assert encoder.encode(back, 52)[LAUNCH] == 0


@pytest.mark.parametrize("numbers,passed", [((10, 12), 0.1), ((10, 50), 2.0), ((10, 10), 0), ((10, 4), 0)])
def test_the_filter_gets_the_game_time_since_the_last_frame(monkeypatch, numbers, passed):
    encoder, given = HistoryEncoder(), []
    apply = encoder._cue_view.apply
    monkeypatch.setattr(encoder._cue_view, "apply", lambda obs, elapsed: given.append(elapsed) or apply(obs, elapsed))
    for number, obs in zip(numbers, frames([INSIDE, INSIDE])):
        encoder.encode(obs, number)
        encoder.record_action(IDLE)
    assert given == pytest.approx([0, passed])


@pytest.mark.parametrize("group,row", [("traps", {"name": "GasTrapPassive", "firedAgo": 0.1}),
                                       ("breakables", {"name": "BlastCube", "fusing": True})])
def test_trap_launches_and_lit_fuses_need_to_be_in_view(encoded, group, row):
    def at(x, **fields):
        return [{**scene(), group: [{"id": 5, "x": x, "y": 200, **fields}]} for _ in range(5)]

    quiet = {"name": row["name"]}
    np.testing.assert_array_equal(encoded(at(SIDE, **row)), encoded(at(SIDE, **quiet)))
    assert (encoded(at(INSIDE, **row)) != encoded(at(INSIDE, **quiet))).any(axis=1)[0]
