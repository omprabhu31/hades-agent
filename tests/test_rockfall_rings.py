"""Handoff 204: the Hydra's falling rocks are logged with their drawn ring."""
import pytest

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
