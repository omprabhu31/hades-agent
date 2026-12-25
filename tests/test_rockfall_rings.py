"""Handoff 204: the Hydra's falling rocks are logged with their drawn ring, not yet shown to the policy."""
import pytest

from agent.env.lightning import visible_lightning
from test_bridge_mod import lua, messages  # noqa: F401  (lua is a fixture)

WEAPONS = ("HydraSlamRockFallScattered", "HydraSlamRockFallScattered2", "HydraSlamRockFallScatteredFrenzy")


@pytest.mark.parametrize("weapon", WEAPONS)
def test_each_rock_is_logged_where_its_ring_is_drawn(lua, weapon):  # noqa: F811
    lua.globals().rockWeapon = weapon
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      for i = 1, 3 do
        _worldTime = 12 + i * 0.1
        locs[50 + i] = { X = 100 * i, Y = 200 * i }
        FireWeaponFromUnit({ Weapon = rockWeapon, Id = 7, DestinationId = 50 + i, AutoEquip = true,
                             Projectile = "HydraSlamRockFall" })
        Destroy({ Id = 50 + i })
      end
      local o, i = AgentBridge.Snapshot()
      AgentBridge.Emit('obs', { obs = o, info = i })
    """)
    data = messages(lua)[-1].data
    rows = data["info"]["groundWarnings"]
    assert [(row["kind"], row["x"], row["y"]) for row in rows] == [
        ("HydraSlamRockFall", 100, 200), ("HydraSlamRockFall", 200, 400), ("HydraSlamRockFall", 300, 600)]
    assert "groundWarnings" not in data["obs"]
    lua.execute("_worldTime = 12.86")  # the first has landed
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 2


def test_the_policy_does_not_see_the_rocks():
    hero = {"x": 0, "y": 0}
    rows = [{"kind": kind, "x": 50, "y": 0, "age": 0.5} for kind in ("HydraSlamRockFall", "HarpyLightning")]
    assert [row["kind"] for row in visible_lightning(rows, hero)] == ["HarpyLightning"]
