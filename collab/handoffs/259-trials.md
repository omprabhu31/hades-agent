# 259: Trials of the Gods in Asphodel and Elysium
Status: IN REVIEW
Owner: Claude (lead)
## Finding
A Trial of the Gods gives one boon more than an ordinary boon room, and the god who was not chosen attacks him until its foes are dead. The door choice had it at 64, just below a boon (68), whatever it cost.

- HP lost to the spurned god alone (`info.heroDamage`, live110 to live116, five Trials, all in Asphodel or Elysium): 16, 163, 110, 127, 130.
- The rooms behind doors in Elysium since live090 (`runtime/analysis/258/doors.py`): Trials 174 HP in the mean (4 visits, 1 death); Hearts 86 (25), Hammers 85 (20), Hermes 69 (9), Poms 56 (12). In Asphodel 124 (2), in Tartarus 78 (1). Few Trials, so the means are rough; the spurned god's share is measured directly.
- In 20 rooms with a Trial door (live110 to live116) there was always another one, mostly a shop, gold or a Pom (`trialdoors.py`).
## The change (`agent/macro/rules.py`)
In Asphodel and Elysium a Trial counts 30 instead of 64: below a shop (38), gold (42) and a Pom (49), above gems, keys and Darkness, which do nothing for the attempt. Tartarus stays as it was: one visit is no evidence.
## Not done
The choice of the god whose anger is easier to dodge. Ares and Dionysus did the damage; Artemis 16.
## Live check
No Trial entered in Asphodel or Elysium with a shop, gold, Pom, Hermes, Hammer, Heart or boon door lit beside it (`trialdoors.py`). Revert if he reaches Elysium with clearly fewer boons than before over three sessions.
