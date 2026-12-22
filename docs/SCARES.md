# Scare events (Phase 5, task 2): NEW content

**Everything on this page is new content made for the port, not in any 1997 release.** The brief
asks for more staged scare moments "in the style of the wolf and gargoyle moments": the
designer said the game had too few. Each event is off unless `[game] scares=1` is set (patch
`scares`, `port/src/winmm/patches.c`). **In the game** it is the row "Scares (New) : Off / On" on
Port Options page 4, "New & More": the "(New)" marks it as the port's own content, as the brief
asks (run "pages 4", CONFIRMED).

Labels as everywhere in `docs/`: **CONFIRMED** = seen in the code, the data or a game run;
**HYPOTHESIS** = still a reading.

## How they are built

No new code runs during play. Each event is made from the engine's own object triggers
(`docs/formats/level-data.md`, "Behaviour record S"), the same parts the game's own scares use
(MAP0's door: a blow on object 68 wakes character 17, cuts to camera shot 2 and opens the
door). At every level start the port edits one object of the loaded level in memory:

* OBJ +0x30 bit 0x2000 and S+0x48 = a sector: the hero stepping into that sector sets the
  object off (`set_obj_disp`, 0x43B1A0, checks every object's step sector each frame);
* S+0x3D = character + 1: entering state 1 wakes that sleeping character (`add_break_obj`);
* the object's camera shot (OBJ +0x30 bit 0x1000, S+0x36), when it has one.

A second kind wakes a sleeping character directly, the way most of the game's sleepers wake:
the port gives it a wake-sector list (Perso +0x2D0 bit 0x100; +0x2B8 points at lists of
[count, sectors ...], list 0 first; `GT_GestionStBySect`, 0x4413B0, compares the hero's sector
with list 0 every frame; the list lives in the port's own memory).

Before editing, the port checks the object's model name, flags and shot and the character's
type. If anything differs (another version's data, a different level set), the level is left as
it is and `ncport.log` says so. The level files on disk are never changed.

## The events

| # | Level | What happens | Parts | Seen in play |
|---|---|---|---|---|
| 1 | MAP0 Chelsea | walking up the road to the first door, level with a bush by the railings (sector 691), the camera cuts to a side view of the street and the werewolf that sleeps behind the bush leaps out | object 87 (`BOSQ2_01`, a bush) with its own camera shot 3; werewolf 2 | CONFIRMED, run "scare 2" (`reference/captures/win_iso/scare_2_werewolf.png`) |
| 2 | MAP0 Chelsea | coming up the steps onto the terrace near the level's end, the gargoyle statue on its pedestal leaps down and attacks | gargoyle 8 (a statue: a prop that never wakes in the release), a wake list of 7 terrace sectors | CONFIRMED, run "garg 3" (`garg_3_leap.png`) |
| 3 | MAP0 Chelsea | in the walled garden at the level's end, the fourth winged demon statue now comes alive with its partner on the same side, instead of staying stone | demon 13 (a prop), demon 10's wake list | CONFIRMED, run "demon 4" (`demon_4_fire.png`) |

### 1. Chelsea: the werewolf behind the bush

* **What was there** (CONFIRMED on the data, all versions alike): object 87 is a bush with a
  camera shot (3) and nothing that sets it off ([UNUSED_CONTENT.md](UNUSED_CONTENT.md) L11).
  Shot 3 stands at (19489, 14175), 1,100 up, and looks 290° (the units: 4,096 a turn), past the
  bush (272° from the camera, 865 units away) straight at sleeping werewolf 2 (299°, 1,506
  away). Werewolf 2 otherwise wakes only when the hero leaves the road for sectors 733 or 853,
  so most players meet it late or not at all. HYPOTHESIS: the developers meant this shot for
  this werewolf and never wired the trigger.
* **What the port adds**: the bush is set off in sector 691, the road sector level with it, and
  wakes werewolf 2. No sound is added (the level has no rustling sound; the werewolf's own cry
  plays).
* **Run "scare 2"** (2026-12-13, `tools/port/scare_watch.py` moved the hero to (19000, 13650)
  facing north, then Up held): the hero entered sector 691; in the same frame the bush went to
  state 1 and the werewolf woke (flags 0x10005370 → 0x10004210); the camera cut to the side view
  (lamp, bin, the bush), the werewolf came out on the left and leapt at the hero within about
  two seconds, then the normal camera returned.

### 2. Chelsea: the gargoyle statue comes alive

The designer named "the gargoyle statue coming alive" as the kind of moment he wanted more of.
* **What was there** (CONFIRMED on the data and in the code): gargoyle 8 of MAP0, at (18496,
  21184), stands on a pedestal at the top of a terrace's steps. Its flags are 0x12030: asleep
  (0x20) and **0x2000, an inert prop**: `GT_AllPersoAct` never runs a character with that bit,
  and collisions, combat (`GT_CombatPeople`), the camera's list of people to frame and
  `GT_GetNearestPeople` all leave it out. It has no wake list, and no object or other
  character wakes it. Of the 40 gargoyles of the PC levels' set 1 it is the only one like this;
  the only other sleeper with bit 0x2000 is demon 13 at MAP0's end (flags 0x01012030).
  HYPOTHESIS: a statue made from the real creature on purpose, as scenery.
* **What the port adds**: at level start, bit 0x2000 is cleared and bit 0x100 set, with a wake
  list of the terrace sectors in front of the pedestal (1001, 1002, 997, 998, 689, 116 and its
  own 106). It stays asleep, as the game's other pedestal gargoyles do, until the hero steps
  onto the terrace.
* **Runs "garg 1"–"garg 3"** (2026-12-13; hero moved to (18500, 20300) facing north, Up held):
  garg 1, as released: the hero reaches sector 1001, the statue stays. garg 2, only the wake
  list: its sleep bit clears but it stays on the pedestal (the prop bit); the brown attacker in
  that run is werewolf 18, who roams the terrace anyway. **garg 3: entering sector 1001 wakes
  it (flags 0x10130 → 0x10010), it leaps off the pedestal onto the hero within half a second and
  fights; the pedestal stands empty.**

### 3. Chelsea: the fourth demon comes alive too

* **What was there** (CONFIRMED on the data): four winged demons (type 22, characters 10-13)
  sit on the corner pillars of a walled garden near MAP0's end, at (17314 / 19426, 23522 /
  24034). Demons 10, 11 and 12 sleep with wake lists and come alive when the hero walks in;
  **demon 13 (17314, 24034) is a prop (flags 0x01012030, bit 0x2000) with no wake list**, so in
  the release it stays stone while the other three fly. A scan of every PC level's set 1 found
  only two prop characters in the game: this demon and the gargoyle of event 2.
* **What the port adds**: the prop bit cleared and demon 10's list (sectors 190, 9, 312, 315,
  313, 335, 1003, 180), so the two west-side demons wake together.
* **Runs "demon 1"–"demon 4"** (2026-12-13): 1, as released, the hero moved to (18370, 22900)
  and walked north along the garden; 2, the angle poke did not turn the hero (the facing is not
  Perso +0x2D8 alone: a test-aid limit, the moves still work); 3, the hero placed in sector 9:
  demon 13 woke at once (flags 0x01010130 → 0x01010010) and left its corner; 4, the same, the
  hero turned left: **two winged demons fly from their pillars and throw fireballs at him**
  while the east pair still sit on theirs.

## The game's own leftovers are used up (2026-12-13)

Searched on the PC levels' set 1 (CONFIRMED on the data):
* **Staged objects without a trigger**: only MAP0's bush (event 1) and MAP7's eight tour
  objects, whose shot records are empty (UNUSED_CONTENT L11).
* **Camera shots with data that no object uses**: none besides MAP0's shot 3. In every level
  slots 1 to at most 8 are the used ones and slots 9 and up hold other data (HYPOTHESIS: the
  table has 8 records, game data +0x1750 to +0x17F0).
* **Sleepers nothing wakes**: MAP0's gargoyle 8 and demon 13 (events 2 and 3), the only prop
  characters of the game, and MAP4's werewolf 1 and zombies 23, 24, which are not leftovers:
  each stands in the sector of an object that breaks open in a chain set off by a blow on
  object 69, and `GT_BrkEnmyByObj` wakes sleepers in a breaking object's sector.

So events 1-3 are everything the 1997 data left half-made. More events would be authored from
scratch with the same parts: a free shot slot (4-8 in most levels) filled with a new camera
position and angles, a step sector, and a sleeping creature to wake.

## Still to do

* More events: candidates are the other untriggered objects with something to do (L11: MAP14's
  model-changing objects, MAP12's) and sleeping creatures that a player can pass without waking.
