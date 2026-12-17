# 113: The Mirror buyer stopped at a short list
Status: DONE (reviewed by Codex and Grok; all findings taken, last round not re-reviewed; live purchases pending)
Owner: Claude (lead)
## Goal
Spend idle Darkness and keys on Mirror ranks that help, as a normal player would.
## Context
live079 (17 December 2026) opened the Mirror with 7,413 Darkness and bought nothing: `choose_mirror_upgrade` ended at Thick Skin 5, Infernal Soul 2, Boiling Blood 1 and the second Death Defiance, and `_choose_unlock_button` ignored the 20-key and 30-key panels although the 20-key button was drawn as affordable. Death Defiance rank 3 costs 1,000.
## Change
After the old targets: Death Defiance 3, Thick Skin 10, Boiling Blood 5, Deep Pockets 10, Olympian Favor 40, Gods' Pride 20. All four panel costs are accepted. A visit stops after 120 s, inside run_agent's 240 s room watchdog, and the next visit continues.
Results before and after this change are not comparable as policy results: the Mirror state differs.
