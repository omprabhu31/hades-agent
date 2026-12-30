"""Sightings of characters in Tartarus, Asphodel and Elysium."""


def tracked_room(obs):
    room = obs.get("room") or {}
    return (room.get("biome") in ("Tartarus", "Asphodel", "Elysium")
            or (room.get("name") or "").startswith(("A_", "B_", "C_")))


def wide_room(obs):
    room = obs.get("room") or {}
    return not (obs.get("house") or room.get("house")
                or (room.get("name") or "").startswith(("D_", "E_", "Return")))


def picture_box(obs):
    from agent.env.lightning import cue_box  # agent.env imports agent.macro

    return cue_box(None, obs.get("view"))


def visible(obs):
    rows = obs.get("npcs") or ()
    if not rows:
        return []
    from agent.env.lightning import in_box

    box = picture_box(obs)
    return [row for row in rows
            if row.get("id") is not None and None not in (row.get("x"), row.get("y"))
            and (row.get("usePrompt") or in_box(box, (row["x"], row["y"])))]


def policy_rows(obs):
    if wide_room(obs):
        return visible(obs)
    room = obs.get("room") or {}
    if obs.get("house") or room.get("house"):
        return obs.get("npcs") or ()
    from .styx import visible_characters

    return visible_characters(obs)


def clear_view(obs):
    return (obs.get("screen") in (None, "InGameUI") and not obs.get("screens")
            and not obs.get("boonMenu") and not obs.get("loading")
            and not any(error.startswith("runCharacters:") for error in obs.get("errors") or ()))


class Sightings:
    """Remember places, never old prompts or an unseen update of a place."""

    def __init__(self):
        self.visit = None
        self.places = {}
        self.seen = False

    def observe(self, obs):
        room = obs.get("room") or {}
        visit = room.get("name"), room.get("depth")
        if visit[0] is None:
            return []
        if visit != self.visit:
            self.places.clear()
            self.seen = False
            self.visit = visit
        if not tracked_room(obs) or not clear_view(obs):
            return []
        if not self.places and not obs.get("npcs"):
            return []
        from agent.env.lightning import in_box

        drawn = visible(obs)
        self.seen |= bool(drawn)
        present = {row["id"]: row for row in drawn}
        box = picture_box(obs)
        for npc_id, place in list(self.places.items()):
            if npc_id not in present and in_box(box, place):
                del self.places[npc_id]
        self.places.update((row["id"], (row["x"], row["y"])) for row in drawn)
        return drawn + [{"id": npc_id, "x": x, "y": y, "usePrompt": False}
                        for npc_id, (x, y) in self.places.items() if npc_id not in present]
