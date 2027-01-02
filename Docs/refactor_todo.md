# maze-control refactor to-do

The working list for [refactor_plan.md](refactor_plan.md). The plan is the map (phases, ground
rules, what depends on what); this file is the queue of concrete work. Both change as we go.

How to use it

- Work one item at a time, following **Order of work**. When it's done, move it to
  **Done** with its commit.
- Anything new we run into goes into **Pool** first, with a line on what and where.
- Reprioritise by changing the **Order of work** table. IDs stay fixed, so they can be referred
  to after a reorder; new items take the next free number.
- Every item has one row in the **Status** table. Add the row with the item, and change its
  status and the counts above the table when the item changes.
- Tags: `[P0]`…`[P7]` the plan phase it belongs to; **(goldens)** don't do before P2b, because it
  changes session flow and needs the golden tests to show nothing else changed; **(rig)** needs
  checking on the real maze; **(protocol)** changes what the rat experiences, so it is a
  decision for future cohorts, not a fix.

## Status

66 items: 21 done, 12 partly done, 33 not started (2026-12-20). The details of each item are
in the sections below.

| Item | What | Status | Left to do, or note |
|---|---|---|---|
| T1 | Remove dead cue-light code and the LGTOM session type | **Done** |  |
| T2 | One Modbus bus object per serial port, with a lock and reads that return values | Built: structure, 10 ms silence, 2.5 s quiet after a failure (2026-12-29) | The quiet has not run on the real maze |
| T3 | Merge the rig's newer `main_ryan` code | **Done** | On-Off Imaging is in the new program; the data drive is T4 |
| T4 | Session data folder in the local config | **Done** | In `main_2s2c_v2.py`; the internal drive is too small for a fifth of recording days, see T4 |
| T5 | Runtime files out of git | **Done** |  |
| T6 | Tag the as-run program version | **Done** | Tags `as-run-2026-11-03` and `pre-refactor-2026-12-20` |
| T7 | Lint and compile checks | Partly | Arduino compile check (Python checks run locally; no hosted CI) |
| T8 | Check the database schema at start-up | Not started |  |
| T9 | Drop unused action-vector columns 27–30 | Not started |  |
| T10 | Block a session when the noise DAC is missing | Not started |  |
| T11 | Non-blocking actuator firmware | Not started | Covered by T60 |
| T12 | Light firmware: limit PWM to 0–255 | Not started |  |
| T13 | Confirm the light board type | **Done** |  |
| T14 | Name the pump time registers and their decoding | **Done** | With T2 (2026-12-25) |
| T15 | Tidy up the rig at cutover | Not started |  |
| T16 | Retune or drop the 250 ms barrier stagger | Decided: 10 ms of rest (2026-12-25) | Built with T42 |
| T17 | White noise level and band | Not started |  |
| T18 | Fix or delete `update_actuator_parameters` | **Done** | Deleted from `main_2s2c_v2.py` |
| T19 | Pi addresses in an ignored local config | **Done** |  |
| T20 | Pi connections without a passphrase | **Done** |  |
| T21 | Move the cue-display buttons | Not started |  |
| T22 | Terminal output panel in the GUI | Not started |  |
| T23 | Show the video area when there is no feed | Not started |  |
| T24 | Delete the unused `mutex` | **Done** | Deleted from `main_2s2c_v2.py` |
| T25 | Reset the tracked zone at session start | Done in v2 (2026-12-29) | With T27 |
| T26 | Fix the fragile `zone.copy()` in Exposure | Done in v2 (2026-12-29) | With T27 |
| T27 | Zone entry as an event instead of polling | Built in v2 (2026-12-29) | The zone loops look once for each frame. Reference set remade. Maze test 2026-12-30 (two trials of Fixed Cue 1): 5047 frames with none missing or late, every bus command answered on the first attempt, cue commands answered in 10 to 30 ms, the camera up 5.1 s after Start, the zone loops stopped 0.9 s after End Session |
| T28 | Pi tracker: safe frame handoff | Installed 2026-12-28 | `Raspberry-Pi/motion_tracker.py`, on the Pi under the old name; first real session still to come |
| T29 | Simulation: start the program with no hardware | **Done** |  |
| T30 | Simulation: session video worker and hand-driven subject | **Done** |  |
| T31 | Simulation: walking rat that runs whole sessions | Partly | Rotated-maze comparison (the switch and criterion checks are done) |
| T32 | Simulation on the Mac | Not started |  |
| T33 | Simulation: headless run under pytest | Not started |  |
| T34 | Simulation: frame-locked clock | **Done** |  |
| T35 | Reference captures per session type | Partly | The simulated set is stored and checked by `rig_check.sh --reference`; captures for the replay cases are left |
| T36 | Replay sessions through the recorded video | Partly | Test-file builder and the stand-in that sends recorded pictures |
| T37 | Fast check over the recorded sessions, one per condition | Partly | The rest of the chosen conditions (19 sessions replayed so far) |
| T38 | Simulation: mock Pi stream and repeatable seed | **Done** |  |
| T39 | Fill unrecorded conditions by rotating sessions | Not started |  |
| T40 | Simulation: replay one recorded session | **Done** |  |
| T41 | Make the replay cheaper per frame | Partly | Trace the remaining 1.6 ms per frame |
| T42 | Device commands off the GUI thread | Modbus and cue display commands moved (2026-12-29) | Run on the real maze; compared with the reference and the reference set remade (2026-12-29) |
| T43 | Compare everything a replay writes | Partly | Trial rows and files against the recorded ones |
| T44 | Scripted tests of buttons and selections | Partly done | `sim/button_check.py` works every control of the window: 46 buttons, 9 text fields, the volume box, 5 tables, the tabs (2026-12-23); the coverage run is open |
| T45 | Simulated bus that answers like the hardware | Partly | Display and tracker Pi faults; timings measured on the rig |
| T46 | Remove the subject's behavior and the Path Integration types. Every Landmark session type stays | Steps 1 and 3 done 2027-01-01 (`c921a4f`). Final checks passed 2027-01-01 (16 simulation checks, 64 sessions). The Add Subject dialog asks for no session type and a new subject starts at Exposure (Ryan, 2027-01-02), which also ends T70 in the new program | After T6 |
| T47 | Replay 19 sessions against their recordings | Partly | Explain the time differences in five sessions |
| T48 | Trial file repeats the last trial's wells | Not started |  |
| T49 | Saved session and uptime logs | **Done** |  |
| T50 | Coding standard | Partly | Rules confirmed; `main_2s2c_v2.py` and `devices.py` come up to it as the refactor reaches them |
| T51 | Exposure seed reproduces the session | **Done** |  |
| T52 | Simulated runs differ under load | **Done** | Rare, not impossible: rerun a differing run alone |
| T53 | Log the device and tracker traffic | **Done** |  |
| T54 | Logging on the Pis | Not started |  |
| T55 | Status registers in the Arduino firmware | Not started |  |
| T56 | Nightly upload to Box | Partly | Written and tested against a local stand-in; Ryan to name the Box folders, then install and try on the rig |
| T57 | Security findings in the inherited code | Not started |  |
| T58 | Register reads return their value | **Done** | Writes also return whether the device answered |
| T59 | Review the unnamed pauses and numbers in the device module | Not started |  |
| T60 | Firmware that answers while it moves | Partly | Lights bench-tested. Pump written 2026-12-31 (`Arduino/src/pump`) and its first build bench-tested on one pump (`rig_facts.md`, section 3.2). Added the same day and not yet on a board: deliveries from the motor-side sensor, register 12 (longest time), the move back (register 13), the position count (14, 15), the retreat settings (17, 18), the inputs (19) and the saved board ID in `MazeBus.h`. The program's button for a pump made ready for a syringe is to write. Barrier written and bench-tested 2027-01-01 (`Arduino/src/barrier`, version 4 on the bench board: current sensing, the ramp as a time, the place in register 17; `rig_facts.md`, section 3.3). Not on a maze board: T85 comes first |
| T61 | Pump ignores an acceleration of 0 | Partly | The new pump sketch refuses it with error 3. The program's side is open: the example file's first row has 0 |
| T62 | One action at a time per device, confirmed by its state | Not started | After T58, T42 and T2. For the barriers, what to read is in T85 |
| T63 | Designer warning for barriers that are still moving | Not started |  |
| T64 | Track the reward left in each syringe pump | Not started | Later |
| T65 | Save when the cue is turned off in an On-Off session | Not started |  |
| T67 | A subject added through the dialog has no start delay | Done 2026-12-23 | `main_2s2c_v2` no longer reads the subject's delay (see T73); the frozen programs keep the fault |
| T68 | At start-up the reward box says 100 ul and the 150 ul row is in use | Done 2026-12-23 | Fixed in `main_2s2c_v2`: a 100 ul session now gets 544 steps, not 640; the frozen programs keep the fault; a weighed delivery of both rows is still to do |
| T72 | Play Sound takes a time in seconds and does not hold the window | Done 2026-12-23 | `main_2s2c_v2` only; white noise only, 1 to 3600 s, ended by a timer |
| T69 | The E and W cue buttons read 'S CUE OFF' after being switched off | Done 2026-12-23 | Fixed in `main_2s2c_v2`; the frozen programs keep it |
| T73 | The start delay moves from the subject to the session type | First part done 2026-12-23 | The subject's delay is hidden and not read, every session runs with a delay of 0; taking a delay from the session type is for later |
| T74 | Decide what the database keeps: the unused subject delay, and a split into an archive and a current database | Cut decided, not built | Ryan 2026-12-23: by subject at the earliest CM entry, all later subjects stay in the current database; goes with T8 |
| T70 | The Add dialog lists the session type 'None' and refuses it | Ended in `main_2s2c_v2` 2027-01-02: its dialog has no session type list (T46). `main_ryan` keeps the fault | The dialog's check covers five of the list's six items; found by T44 |
| T71 | Typed values are checked and flagged | Done 2026-12-23 | `mazecontrol/values.py`; fields and parameter tables of `main_2s2c_v2`; Ryan confirmed the limits 2026-12-23 |
| T66 | Check the free space before a session starts | **Done** | Limit 50 GB by default (`min_free_gb`); a backup drive takes the session after a warning (2026-12-22) |
| T75 | Heartbeat from the host to the three Pis | Not started | When the host goes silent, the tracker stops its stream and the displays keep the cue |
| T76 | The video worker acts on the newest frame, records all | Not started; the two workers made one (2026-12-29) | Goes with T28's queue; `main_2s2c_v2.py` only |
| T77 | Save the tracker's and the cue displays' logs with each session | Not started | The tracker's log says how many frames it dropped and how far it fell behind; the displays' log (asked 2026-12-29) has each command and its drawing time |
| T78 | The 0.25 s wait before a cue display command | Wait set to 0 and display script replaced on both Pis (2026-12-29, Ryan's decision); a session on the maze is left | The reference set predates the change and needs remaking |
| T79 | Run Virtual: a session on the simulated maze from the program's own window | Set aside (Ryan, 2026-12-29) | A first build that restarted the program was taken out again; wanted inside the running program |
| T80 | Save the session's data during the session | Not started | Today the event and trial rows are written only when the session ends, so a crash loses them |
| T81 | The session-type checks of the main loop as named functions | Done in v2 2026-12-30 | `session_type_rules` and one function for each rule; 64 of 64 reference sessions equal before and after. The detour check after a step is left |
| T82 | Backups of the Pis' SD cards, and a window that writes one onto a card | On the rig, first backups made (2026-12-30) | A second copy, and one spare card for each Pi started in its own Pi |
| T83 | The start-and-goal pair builders in their own module, with the repeated parts shared | Done 2027-01-01 (`0ab70e1`). The 16 simulation checks passed and the 64 sessions equal the reference. The findings in the entry below stay open | Every session type must get the same pairs for the same seed as before |
| T84 | A session data file in the session's folder: settings, seed, pairs and the table as planned | Done 2027-01-01 (`6f7d928`). The reference set was remade with the file in each of its 64 sessions, the only difference from the set before | Asked by Ryan, so a session can be rebuilt without the database |
| T85 | The control program sends a barrier's ramp as a time and reads the barrier's state and place | Open. Needed before any maze board gets barrier firmware version 3 or later | Asked by Ryan 2027-01-01. Until then such a board refuses every stroke from the program |

## Order of work

Recommended order for the open items (2026-12-16). It replaces the numbering in **Now** and
**Next**, which keep the items' details.

| Step | Goal | Items, in order | Why at this point |
|---|---|---|---|
| 1 | Fix the baseline | (done) | T3 and T6 are done. The tags keep the old code before T46 removes any of it. |
| 2 | Quick fixes | (done) | Small, and T58 is needed before device states can be read. |
| 3 | Finish the main tests | T35, T43, T37, T31, T44, T45 | The next steps change the session and device code, so the tests should catch mistakes first. |
| 4 | Remove the legacy session code | T46 | There is less code to move in step 5. |
| 5 | One worker for all devices | T2, T42, T14 | Device commands leave the GUI thread, and each serial port gets one owner. |
| 6 | Confirm each action | T62 | Needs T58, T2 and T42. Works with the current firmware. |
| 7 | Clean up the session thread | T48, T65, T25, T26, T27, T9 | These all change the same part of the program. |
| 8 | New firmware | T7 (Arduino compile check), T60 with T11, T55, T61, T12 | Needs bench and rig time. |
| 9 | Review the old pauses | T59, T16 | The pauses cannot go until the new firmware is on the boards. |
| 10 | GUI and start-up checks | T8, T10, T21, T22, T23 | Mostly independent, so any can move earlier. |
| 11 | Raspberry Pis | T54, T28, T75, T76, T77 | T28 changes the tracking data stream, so it needs its own rig test. |
| 12 | Switch the rig to the new program | T15 | After real sessions have run on it. |
| 13 | Later features | T63, T64, T17 | T63 needs the session designer, T64 needs the new pump firmware, and T17 changes what the rat hears. |

**Device bundle (Ryan, 2026-12-22).** Steps 3 (T44 only), 4, 5 and 6 are done as one piece
of work, so the new device code is not written against session code that is about to be
deleted. The rest of step 3 (T43, T37, T45, the rotated maze of T31) keeps its place. Stages:

1. Measure the real bus, with `mazecontrol/bus_timing.py` run on the rig while the control
   program is closed. Part A sends reads only: the answer time of every device, the
   requests that get no answer, and the silence a device needs before its next request.
   Part B moves devices: the time of a write, the window in which a moving barrier or a
   running pump does not answer, and the spacing between the writes of one barrier change.
   Ryan is not at the rig for part B, so it runs with the room lights on and the tracker's
   video recorded, and the recording is checked before and after every move. Barriers and
   lights need Ryan's go-ahead, and pumps a separate one, because a pump test delivers fluid.
   Part B tool, built 2026-12-24 and not yet run on the maze: the rig checker
   (`python -m mazecontrol.rig_checker`, tests in `mazecontrol/rig_tests.py`). It shows the
   tracker's video and a list of 30 tests. Ryan selects a row, presses Run, watches the maze
   and ticks "Looked right". The bus's own result fills the row, and the verdict of whoever
   checks the measurements afterwards is stored with `python -m mazecontrol.rig_progress`.
   Progress is kept in a folder, so the window can be closed and reopened. The tests keep the
   bus rules below. Barrier tests need "The maze is empty" ticked, and the pump tests need
   their own box. The actuator sketch throws away what arrives during a stroke
   (`clearBuffer`), so the silent time is found with one read per stroke at a planned moment,
   not with a read that waits for a late answer. Checked in simulation by
   `sim/rig_tests_check.py` and `sim/rig_checker_check.py`. On the rig it runs from a scratch
   copy with a desktop launcher, and reads the parameter files of the rig's clone.
2. Tests before the code moves: the button tests (T44), and the simulated bus given the
   measured write time and no-answer window.
3. Remove the legacy session code (T46): out of the menus, then deleted. `Fixed Cue On-Off
   Imaging` stays. Check: the 64 reference sessions are unchanged.
4. The new device layer (T2, T14, T42): one bus object per port (one exchange at a time,
   the measured minimum gap, retries that report a final failure), named registers and
   command codes, device IDs in one place, and one device worker with a command queue that
   the session and the manual buttons both use. The old device functions are deleted, not
   kept alongside. Structure first with identical commands on the wire, then the behaviour
   changes in their own commits.
5. Confirm each action (T62) with the current firmware. Timing changes on purpose, so trial
   outcomes are compared with the reference, not device logs.
6. A run on the maze by Ryan in person, with the RC car in place of a rat: the manual
   buttons, the action-vector test and one short session.

Stage 1, part A, results (2026-12-22, reads only, raw files in `~/maze-control-timing` on
the rig):
- All 21 devices answer (16 actuators, 4 pumps, the lights).
- **Continuous reads silenced the whole bus.** The first version of the script read without
  a rest, a request every 20 to 40 ms. A short trial (about 650 requests in under a
  minute) was answered in full. In the full run that followed, device 1 answered 200 of
  200, device 2 gave two damaged answers and one cut short, and from then on no device
  answered, for at least 19 minutes while the script kept sending a request every 0.4 s.
  Ryan could not power-cycle the maze. The devices worked from the GUI some minutes after
  the script was stopped, so they recover without a reset once the bus is left alone. The
  cause is not known. Every device hears every request, so a fault in how the firmware
  handles frames for other devices would stop all of them together.
- **Bursts with rests are answered in full.** Bursts of 16 reads with 1.5 s of rest, the
  silence inside a burst shortened from 250 ms to 5 ms in ten steps, a slow read of every
  device before each step: 690 of 690 requests answered, twice (adapter timer at 16 ms and
  at 1 ms). Not tested below 5 ms, and not tested: how long traffic may continue without
  a rest.
- **The serial adapter's latency timer (16 ms, the factory default) is the slow part.**
  With it, a read through minimalmodbus takes 27 to 32 ms. With the timer at 1 ms
  (pyserial's `set_low_latency_mode`, no root rights needed) the answer is complete at
  most 11.4 ms after the request, median about 9 ms. The timer was set back to 16 ms.
- **Traffic without a rest is not the cause by itself.** Reads every 20 ms after the
  previous answer, for 2, 4, 8, 16 and 32 s with 5 s rests: 1,300 of 1,300 answered. In
  the 64 s step one answer arrived damaged (wrong checksum) after 16 s; the script stopped
  and the devices answered again at the first check, 10 s later. One damaged answer in
  about 1,700 continuous requests.
- **A damaged frame makes every device deaf for a time, and traffic during that time keeps
  them deaf.** Measured by sending a frame no device can act on, then a normal read to
  another device after a chosen wait:
  - after a complete request with a wrong checksum: 0 of 3 answered after 0.05 and 0.2 s,
    2 of 3 after 0.5 s, 3 of 3 after 1 and 2 s;
  - after a request cut short (4 of 8 bytes): 0 of 5 answered at every wait from 20 ms to
    1.5 s, 3 of 3 at every wait from 2 to 8 s.
  This explains the first run: after the first damaged answers it kept sending a request
  every 0.4 s, inside the deaf time, for 19 minutes. It also places the control program's
  0.5 s pause after a failed write at the edge of the first case and inside the second:
  three tries 0.5 s apart all fall within 2 s of a cut frame, which is one way to reach
  "gave up after 3 attempts". Source checked 2026-12-22 (ArduinoModbus 1.0.1 in the lab's
  Arduino folder, same values in 1.0.9): the library waits for a fixed number of bytes, not
  for the silence after a frame, with a 500 ms byte time-out and a 1000 ms `Stream` read
  time-out. For a frame cut to 4 bytes the waits add up to 2.0 s, as measured. The 0.5 s
  after a wrong checksum is not explained by the source. No setting on the computer
  shortens the deaf time. In the firmware, `RS485.setTimeout()` and libmodbus's
  `modbus_set_byte_timeout()` would (about 30 ms in place of 2 s, untested); both need
  every board flashed, so they belong to T60.
- **Corrected 2026-12-23, after Ryan asked whether the library had been read completely
  (it had not).** `_modbus_rtu_receive` makes a board expect another board's answer after
  each request for that board, for up to 500 ms (`_RESPONSE_TIMEOUT`). So any request
  that gets no answer makes every other board ignore the next frame for 500 ms. Measured:
  a read sent to an ID that no board has, then a read of a real device: 0 of 5 answered
  up to 0.4 s later, 4 of 5 at 0.5 s, 5 of 5 from 0.6 s. This explains the wrong-checksum
  case, and why real answers do not disturb the other boards on the two-wire bus. It also
  means a command to a moving barrier or a running pump, which does not answer, costs the
  next command to any other board within 500 ms. That is the lost-command fault the 0.5 s
  pause works around, seen from the library's side. For stage 4: never send to a device
  that is known to be busy (T62 already requires it), and after an unanswered request
  keep the bus quiet. For T60: also shorten the response time-out.
- The measured facts are kept in `Docs/rig_facts.md` (new, 2026-12-22, asked for by Ryan):
  what is known about the rig's hardware, how and when, with open questions marked.
- For the new bus (stage 4): 10 ms of silence between exchanges (5 ms tested); the 50 ms
  time-out has room at either timer setting; after any exchange that fails (no answer,
  short answer, wrong checksum) from a device that is not known to be moving, nothing is
  sent to any device for 2.5 s, then the command is retried. State reads (T62) are single
  reads at the expected end of an action, not polling. Open: the same measurements while
  a barrier moves (part B), and whether the 2.5 s quiet is acceptable inside a trial.

Not in the bundle: the new firmware (T60), the removal of the old pauses (T59) and the
250 ms stagger (T16). The 0.5 s pause after a failed write stays until the firmware is fixed.

Items without a fixed place:

| When | Items |
|---|---|
| Next lab day | T56, and the timing measurements for T45 and T42 |
| As each part is reworked | T57 |
| Optional, only if useful | T32, T33, T36, T39, T41, T47 |

## Now

The software-in-the-loop (SIL) harness comes first: it is the safe base for changing the control
side. It is built on the rig first (its Python environment already has every dependency), then
on the Mac.

**Test scope (Ryan, 2026-12-09).** "Works the same after a refactor" is checked for the
manuscript session types only. The Imaging and "Diff LGT" types, delays, conditional cue
on/off, the time-limit handling and dynamic probe triggers are not given legacy tests: they will
be rebuilt on the cleaned-up program with their timing and conditions in the action vector
table, not in special cases inside the session control thread, and get tests when rebuilt.
The test layers are: replay with stored references (T40, T35, T43), scripted operator tests
with the virtual rat (T31, T44), and a simulated bus that answers like the hardware (T45). A
rig checklist remains only for what no simulation can show (firmware, wiring, sound, real
serial timing).

1. **T31 [P2a] SIL: scripted subject.** A subject that walks real paths and runs one session
   type start to finish unattended (a Fixed Cue type; Exposure as the fallback). Going to the
   pending trigger zone is not enough (found in T30): a trial start (type 3) waits for the arm's
   end zone and then for the arm zone next to it (9→10, 3→7, 13→12, 19→15), and from the third
   action vector on the ITI (type 1, trigger zone 0) waits on zones near the reward and the next
   start arm (`run_action_vector`, "Condition 1"). `sim/session_check.py` has the two-trial
   version of this subject.
   *Stage 1 built 2026-12-09: the simulated maze and its two views.*
   `sim/maze.py` holds the track, doors and wells in metres (from the MuJoCo twin; assets and
   their hashes in `sim/assets/`), the virtual tracker camera (the pose project's lens model,
   234 px per metre, chosen by Ryan over a weaker bend) and the Pi's zone rule. The stand-in
   devices keep `maze.rig` (doors, cue display, rewards) in step with what the program commands.
   `sim/draw.py` draws the flat plan and the bent camera picture; the mock Pi now sends that
   picture (blank when headless), in a replay with a rat where the recording puts it.
   `sim/room.py` is the "Simulated room" window (flat, north up, monitors, session text); the
   control GUI shows the camera picture with the program's own zone box and dot. The subject is
   now placed in metres and its x, y and zone come from the camera and the zone rule;
   `sim/panel.py` is laid out north-up. `python -m sim.maze_check` checks the assets, the zone
   rule against the registry, every region centre's zone and the door reachability.
   *Stage 2 built 2026-12-09: the walking rat.* `sim/rat.py` is an oracle that reads the
   session's current action vector and walks the track at 0.6 m/s by the shortest way the doors
   allow (pretrial: the start arm; trial start: the junction for 0.4 s, then back into the arm;
   trial: the goal well, after one or two wrong wells on trials chosen for mistakes; Exposure:
   the nearest well not just rewarded; ITI: toward the next start arm, waiting at the nearest
   reachable stretch when doors shut the way). It steps once per tracker frame and keeps a
   ledger of each trial. `python -m sim.rat_session "<session type>" <cue> --seed n --errors p`
   runs a whole session and checks the `trial` table's errors, both turns and wells visited
   against the ledger (turns worked out from the path's geometry, not from zones), one reward
   per trial at the goal pump, and that no raised door was walked through. Watched runs:
   `MAZE_CONTROL_SIM_RAT=<error share>` lets the rat run sessions started by hand, and
   `MAZE_CONTROL_SIM_CLOCK=frame MAZE_CONTROL_SIM_PACE=<n>` holds a run to n times real time.
   *Stage 3 started 2026-12-10.* `MAZE_CONTROL_SIM_INSTANCE=<n>` gives each simulated program
   its own loopback address, so runs go side by side (Linux). `python -m sim.rat_batch <folder>`
   runs the walking rat over 19 session types x 4 cue and goal pairings x 5 rats (perfect, two
   that err on a quarter of trials, one that errs on most, one slow enough to meet the time
   limit): 368 sessions, five at a time, each with its scratch folder, summary and log kept.
   A session that the program ends at its time limit is reported as such, not as a fault. The
   first full run is on the rig copy in `~/maze-control-sil/rat_runs/stage3`. Still to add:
   rotation equivalence across pairings, and checks on when a switch or criterion fires.
   *Capture of current output, first part done 2026-12-10 (T35, T43).* `sim/printed.py` records
   every printed line whole, per thread, with its session time (`printed_log.jsonl`).
   `python -m sim.capture make <scratch folder> <capture folder>` turns a finished run into
   plain text (device log, printed lines, every database row, every saved file, a manifest of
   hashes) and `python -m sim.capture compare <reference> <new>` reports each differing file
   with its first differing lines, for one capture or a folder of them. `sim.rat_batch` now
   writes a capture per run. Three sources of run-to-run difference were removed from the
   harness, none in the program: the close button and the program's exit are now done at fixed
   session times (`SessionEnder` in `sim/replay.py`, used by the replay and the rat runner);
   the mock Pi holds session time from the video worker being told to stop until its Stop
   request arrives; and it waits until the worker has finished with a frame (written it to
   the video file), not only taken it. Checked: one rat condition run three times, two replay
   cases twice each and a 20-session batch twice all give equal captures; a seed change and a
   1 ms change to the program's 250 ms waits are both reported in every file. The stage 3
   batch was restarted on this harness so its 368 sessions are the first reference set.
   Not done: reference captures for the replay cases, a stored copy of the reference
   manifests, and comparing on the Mac (captures so far are made and compared on the rig).
   Replay case 1325 reports one event more than its recording (85 against 84); that predates
   these changes and is not looked into yet.
   *Refactor in a copy, agreed with Ryan 2026-12-10.* `Ubuntu/main_2s2c_v2.py` starts as an
   exact copy of `main_ryan.py` and is the file that gets refactored. `main_ryan.py` is frozen
   from now on, like `main_2c2s.py` (the rig runs it and the context package re-reads it); a
   fix the rig needs is made there and ported to v2 the same day. No other `_v2` files:
   supporting files are shared until one has to change, and code taken out of v2 goes into a
   new package `Ubuntu/mazecontrol/` (first `log.py`, the logging singleton; later, one
   extraction at a time, sound, widgets, video, devices, database, session control, session
   plan). Structure changes and behaviour changes never share a commit. The harness loads the
   program through `sim.load_program()`; `MAZE_CONTROL_SIM_PROGRAM=main_2s2c_v2` selects the
   copy, so the same condition is run through both programs and the captures compared. When
   v2 passes the full reference set and has run real sessions on the rig, it becomes the
   program. `sim.rat_batch --first-instance` keeps batches that run at the same time on
   separate loopback addresses.
   *Order agreed with Ryan 2026-12-10 for the reference runs (T35, T43):* first capture all
   current output as it is (printed lines, device log, every saved file and database row) and
   compare runs on that; then add proper logging through the code, with one logging singleton
   class, checked against the captured output. T48 waits until the validation checks are up.
   Ryan will realign the camera and take measurements on a later lab visit.
   *Left for the next stages:* (3) the headless set over session types, cue and goal pairings and the four virtual north
   positions; (4) experimenter actions and button tests (T44); a watched mode at a paced speed.
   The rig's camera now sits lower in the frame than in any recorded position (seen 2026-12-09
   with `Ubuntu/zone_overlay_viewer.py`, a live view of all zones); Ryan will realign it.
   **T37 [P2b] Fast check over every recorded session, without the video** (direction set
   2026-12-09; this is the CI check, and it comes before T36). For each session of the manuscript
   rats (`paper_cohort.yaml`: 47 rats, 556 sessions, 464 of them non-Exposure, 38 million frames,
   362 recorded hours) the harness sets the session up from its recorded settings and seed, then
   runs the real session control worker as fast as it will go against the recorded positions. No
   recorded video: the mock Pi stream (T38) sends blank frames carrying each recorded row (step,
   timestamp, x, y, zone) from the session's coordinate CSV or
   `corner-maze-analysis/data/processed/coordinates.parquet`, and the real video worker decodes
   them. The stream already plays faster than real time (`RecordedSource(speed=…)`), but the
   control worker's dwell checks and sleeps run on wall time, so running fast needs the virtual
   clock (T34), with the stream as its time source. Pass means the run's `session_event` rows (action vector, zone, timestamp within
   a frame or two) and trial results equal the recorded ones; the device command log of a
   passing run is that session's golden. Uses the seed stand-in and the recovered session-start
   time described under T36. Open points: the barrier stagger and the dialogs run on other
   threads, so the virtual clock has to keep command order stable across threads; sessions with
   unlogged pauses or interruptions will not line up and are listed with the reason, not
   dropped silently; where the per-session data lives for CI (this repository is public).
   *Which sessions (agreed 2026-12-09).* Not all 556: one recorded session per condition, where
   a condition is session type × cue/goal pairing, × virtual north only for types whose cue
   stays in one position for the whole session. Classified from the trials: the cue moves per
   trial in `Rotate Train`, `Rotate Reverse`, `Rotate Detour Moving`, `Fixed Cue Rotate` and
   `Fixed Cue Rotate Twist` (the 16-trial rotation probes), so those need only the 4 pairings;
   the other 13 non-Exposure types, including `Fixed Cue Switch` and `Rotate Detour`, need
   pairing × north (16 each). Exposure has no virtual north. The manuscript rats cover 137 of
   these 228 conditions (all 16 for `Fixed Cue 1`, `Fixed Cue 1 Twist` and `Dark Train`; 4 to 12
   for the probe types). Two more come from CM rats outside the manuscript, allowed for these
   two only: `Dark Detour` N/NW (CM030, session 1755) and `Rotate Detour Moving` N/NE (CM042,
   session 1897). `Rotate Detour Moving` N/SW has no CM recording. For the types whose flow
   depends on the outcome (switch, reverse, detour) pick sessions so both outcomes are present.
   Leave out session 1520 (a `Fixed Cue 1` session with two cue positions, probably merged or
   restarted). Conditions with no recording are tested with the virtual maze and rat (T31). The
   seed check of the trial generator (no replay needed) still runs on every session.
   **T39 [P2b] Fill unrecorded conditions by rotating recorded sessions** (proposed by the user
   2026-12-09; after real replays pass). The maze has four-fold symmetry, so a recorded session
   turned by 90°, 180° or 270° (zone numbers remapped, x and y turned about the centre, start
   arms, goals and cue position turned with them) is a valid session for the same type and
   cue/goal pairing at another virtual north. That fills the virtual-north gaps of the 13
   fixed-cue types, since each has all four pairings recorded (`Dark Detour` N/NW with CM030). A
   mirror image swaps the pairings (N/NE with N/NW, N/SE with N/SW) and would fill
   `Rotate Detour Moving` N/SW. Needs the stand-in that overwrites the generated start-goal
   pairs with given ones (the seed cannot produce the turned sequence). There is no recording
   to compare with, so the check is symmetry: the turned run's events and device commands must
   equal the original's with barriers, cues, pumps and zones permuted the same way. A failure
   means the code treats one orientation differently, which is either a bug or a deliberate
   asymmetry to write down. Label these sessions as synthetic.
   **T36 [P2a/P2b] SIL: replay recorded sessions through the real video pipeline** (agreed
   direction 2026-12-09; after T37, for the viewer and for testing the video worker on a few
   sessions). Here the recorded frames drive the session, not the coordinate CSV, so the video
   pipeline stays as it is until we choose to change it. Each frame the Pi sends carries step, timestamp, x, y and zone in pixels
   `[0..10, 0, 0]`; the worker saves the frame rotated 90° counter-clockwise, so in the saved
   video they are the bottom row, columns 0–10 (checked on one lossless 480 × 480 `ffv1` session
   from 2023: all 187 frames equal the CSV rows). Parts:
   - *Test-file builder* (runs where the raw videos are): shrinks the picture (smaller, lossy,
     maybe grey) and keeps the eleven data pixels of every frame exactly, since resizing or lossy
     coding would destroy them. Lossless video is about 190 kB per frame (36 MB for 187 frames;
     whole sessions are 10–80 GB), so the picture has to shrink a lot.
   - *Stand-in tracker Pi*: a local process that answers `Start`/`Stop` on the request port and
     publishes each frame on the subscribe port at its recorded timestamp, rebuilt as the Pi sent
     it (480 × 480 × 3, original orientation, data pixels restored, msgpack). The real
     `WorkerSessionVideoThread` then decodes it unchanged; in SIL mode only its `ssh` launch and
     `scp` calls are skipped. It replaces T30's stand-in worker for replays.
   - *Session rebuild from the stored seed*: `init_session_data` builds the seed from the session
     number and the clock (`add_seed`), so a replay needs a stand-in that, after the normal
     checks run, supplies the recorded seed instead (one seam at `add_seed`), plus the recorded
     subject settings, session type and cue configuration. Checked 2026-12-09 with the repo's
     `generate_start_goal_pairs` against `corner-maze-analysis/data/processed`: the stored seed
     reproduces the recorded start-arm order in 734 of 738 non-Exposure sessions (the four
     exceptions: sessions 1342 and 1667 and two `Fixed No Cue`, one of them 1362; goals and cue
     orientations not compared yet). Exposure has no start-goal pairs. Session types that draw
     random numbers during the run (`Fixed Switch 1`, `Fixed Switch N`) are not in the cohort.
   - *Session start in step with the video*: the "Place rat in starting arm" Ok was pressed at
     an unlogged moment, and the control worker starts from it. It can be recovered on the
     video's own clock as the first `session_event` row's `time_stamp` minus its `time_dur`
     (one CM session checked: about 119 s into the video, rat already in the start arm). In a
     replay the dialog is confirmed when the frame stream reaches that timestamp, not by wall
     time. Each replay is then compared with the recording row by row (`session_event`
     `time_stamp` and `frame` come from the frames, so they are directly comparable; allow a
     frame or two). Known ways a replay can drift: pauses and experimenter interruptions were
     never logged (choose sessions the interruption scans show as clean), and the control
     worker's dwell times and sleeps run on wall time, so the stand-in Pi must publish at the
     recorded frame intervals (and become the clock source once T34 adds a virtual clock).
   - *Which sessions*: only CM rats approved for the manuscript
     (`corner-maze-analysis/config/paper_cohort.yaml`); their videos are lossless 480 × 480
     `ffv1`. Older recordings (2021, 240 × 240 `MJPG`, lossy data pixels) are not used.
   - The test set stays out of this public repository's history unless it is small and cleared
     for release.
   **T47 [P2b] Replay against recordings: 19 sessions, one per session type (2026-12-09).**
   Headless, frame-locked, on the rig copy; 23 to 190 s each. In 17 of 19 every row agrees with
   the recording in action index, action type, start arm, goal and cue orientation for the
   whole session; in the 14 sessions from 2023 nearly every row is within 3 frames. What still
   differs, and why:
   - *Event row one frame behind* (1 or 2 rows in about half the sessions). The control worker
     reads the zone from the video worker, but fills the event row from the GUI thread's copy
     (`session_event_stream_LGT`), which on the rig can still hold the previous frame. A row can
     therefore carry a zone other than the one that triggered it. A quirk to keep or fix on
     purpose in T27.
   - *Dwell-time thresholds.* A wait needs the rat in the trigger zone for a set time, measured
     on the computer's clock in 25 ms polls. A rat that stays almost exactly that long passes on
     the rig and fails in the replay, or the reverse (1742 row 38, recovered; 2018 row 22, after
     which the replay waits for a rat that has already run on, and logs 45 rows against 127).
   - *Older program rules.* 1325 (Fixed Cue 1, 2023-05-31) ended by a time limit near 32 min;
     today's code gives that type 48 min, so the replay runs one more action.
   - *Not yet explained.* 2488 (Exposure): all 32 rows agree in the fields but the times differ
     by up to a minute. The 2025 Twist sessions (2475, 2502, 2510, 2532) agree in the fields but
     have 6 to 26 rows off by 3 to 30 frames, two by about 4 s.
   Fixed in the tool on the way: a first coordinate row with unset data pixels (time stamp in
   the tens of millions) is no longer taken as the stream's start; Exposure session numbers
   (`1e`, `2e`); the close button is clicked one second before the recording's last frame,
   because `thread_close_session` waits a second before stopping the workers.
   Consequence: a recording cannot be a pass/fail reference, since the rig's timing is not in
   it. Recordings validate the harness and supply realistic cases; the pass/fail check for a
   refactor is replay against stored replay output (T35), which is deterministic. Choose for
   each condition a session whose replay follows the recording to the end.
   **T48 Trial file: the wells-visited column repeats the last trial (found 2026-12-09 with the
   walking rat).** `run` appends `self.goal_zones_visited`, one list object, to every row of
   `trial_list` and `run_action_vector` clears it at each vector, so in `*_trial_data_*.csv`
   every row shows the last trial's wells. The `trial` table gets the right value, because each
   row is written when its trial ends. On the rig the same list crosses to the GUI thread by
   signal, so a row could in principle be written after the next vector cleared it; not seen in
   simulation. The file's header also names 8 of its 12 columns. Fix by appending a copy
   (`list(...)`); leave until the refactor reaches the session thread, since it changes a file.
   **T43 [P2b] Compare everything a replay writes.** Today only `session_event` is compared.
   Add the trial rows (errors, turns, latency, cue-on), the session summary, the subject
   update and the trial CSV against the recorded ones, and the device log against a stored
   reference from the pre-refactor code (T35).
   **T44 [P2b] Scripted operator tests (buttons and selections).** Drive the real window with
   Qt's test functions in offscreen mode: add a subject through the dialog, choose behaviour,
   session type and cue configuration from the real combo boxes, start, pause and resume,
   stop early, the manual barrier, pump, light and cue buttons, calibration, the standalone
   video stream. Each test asserts on the device log, the scratch database and widget states.
   Modal dialogs are answered by a timer. Needs the virtual rat (T31) for anything inside a
   session. First step: a line-coverage run over the replays, to list what they never execute.
   *First part built 2026-12-23:* `sim/button_check.py`, in `checks/rig_check.sh` for both
   programs (about 50 s each). It shows the window offscreen and clicks with Qt's test
   functions. A timer answers the dialogs, also with clicks. Parts: a subject added through
   the Add dialog (an empty name is refused, Cancel adds nothing, the values of the dialog's
   boxes reach the database), the session type and delay set in the subjects table, Add To
   Session; every barrier button up and down, All Barriers UP and DOWN; the four pump
   buttons at 100 and 250 ul; room, dim and infrared lights; the four cue buttons, display
   power, disconnect and connect; Play Sound (silence only, because noise holds the GUI
   thread for 10 s); the video stream opened and closed; a row of the action vector table
   with Test Action Vector; and a session started, paused for 3 s with the subject in the
   waited-for zone (nothing advances), resumed and ended early. It asserts on the device
   record, the scratch database, the session files and the widgets' texts and enabled
   states, and it fails if any push button of the window was never clicked (46 of 46).
   Found: T67 (no delay from the dialog). Also seen: the pause dialog is shown before it is
   run, so Qt does not list it as modal, and the test finds it among the top-level windows.
   *Extended 2026-12-23 (Ryan: checks for the calibration and parameter values, and a
   complete sweep of the controls).* The check now also covers: the two parameter tables
   against the parameter files at start; each of the six reward volumes, typed or reached
   with the arrow keys, with all four pump buttons (the table shows the file's row and
   each pump is sent that row's forward steps, backward steps, speed and acceleration);
   every barrier button with the up and down time of its row; a cell of each table
   changed with a double-click and the keyboard, and the next command carrying the new
   value (a pump's change reaches only that pump and survives a change of volume); the
   session type and the delay typed into the subjects table; room and infrared brightness
   typed into their fields, and an empty brightness field (a ValueError, nothing sent,
   the button unchanged); the exact text of the cue buttons; Play Sound for noise (the
   click holds the window for 10.0 s, measured); the video stream opened with typed fps,
   shutter speed, ISO and threshold; both tabs by a click on the tab bar; the first
   reward of the session with the steps of the subject's volume; the subject's session
   list after the session; and the window closed with one changed cell in each table,
   after which the two parameter files hold exactly those changes (the check then puts
   the files back). It fails if any of the window's 46 push buttons, 9 text fields,
   1 box, 5 tables or 1 tab bar was never worked. About 65 s per program. Found: T68 and
   T69. Also seen, not faults by themselves: the parameter tables accept any integer,
   0 included, and send it as it is; a reward volume typed into the box that is not in
   its list changes the box and the session's recorded volume and leaves the last row in
   use; the HOST field is read by no code; Add To Session sets the threshold field to
   200 and the infrared field for the behaviour. The check asserts T67, T68 and T69 as
   they are today, so it must change with each fix.
   *Extended again 2026-12-23 (Ryan: a full check, and invalid values flagged, T71).* One
   subject is added for each item of the Add dialog's boxes, so every item of every box
   is chosen once and compared with the database (found: T70). For `main_2s2c_v2` the
   check types values that are not valid into every text field and both parameter tables
   and expects the 'Invalid value' message with nothing sent: 10 brightness values, 3
   sound types, 12 video settings, 7 table cells, a reward volume with no row, and a
   session start with an empty fps or infrared field. For the frozen `main_ryan` it keeps
   to what that program does. The check's dialog answerer names a dialog by the address
   of its Qt object, because Qt hands out a new Python object for a message box on each
   look. About 130 s for `main_2s2c_v2`, 65 s for `main_ryan`.
   *Changed 2026-12-23 with T68 and T72.* For `main_2s2c_v2` the check expects the 100 ul
   row at start-up, puts the program on another row before Add To Session and expects
   the row of the subject's volume afterwards, and expects white noise for the 2 s typed
   with the window free, 600 s of noise stopped by a second click, and 4 times that are
   not valid refused. For `main_ryan` it
   still asserts the faults.
   *Coverage 2026-12-23.* Lines recorded with `sim/lines.py` over smoke, session check,
   button check and all 388 walking-rat sessions (20 session types, 4 pairings, 5 rats,
   all ended without a problem): 3234 of the 6685 code lines inside functions of
   `main_2s2c_v2.py` ran (48 %), and 48 of its 154 functions never ran. Of those 48, 30
   are generators of start and goal pairs for session types outside the batch, 8 are the
   real `SoundControl` (replaced in simulation), and the rest are `TrialModel`,
   `SessionModel`, `SubjectsModel.num_rows`, `set_session_data`, `warning_dialog`,
   `insert_predetour_session_data`, `test_action_vector` and `connect_run_cue`. The
   upload modules and the two bus tools are not run by these checks.
   The coverage run has its tool: `sim/lines.py` records the lines of the program and of
   `mazecontrol/` that run in any simulated program started with
   `MAZE_CONTROL_SIM_LINES=<folder>`, and `python -m sim.lines <folder>` reports, for each
   function, the lines that never ran.
   **T45 [P2b] Simulated bus that answers like the hardware.** Extend `FakeInstrument`
   (`sim/devices.py`): state per device (barrier position, busy while moving, pump running),
   read-backs that reflect it, a write time per transaction, and switchable faults (no reply,
   bad CRC, wrong value, device missing). Same idea for the display Pis and the tracker Pi
   (late, lost or repeated frames; no answer to `Start`). This is what T2 and T42 are tested
   against. Timings come from measurements on the rig, not guesses.
   Stage one done 2026-12-15 (`sim/bus.py`, on with `MAZE_CONTROL_SIM_BUS=firmware`; off by
   default, so every earlier capture still compares equal). Modelled from the sketches in
   `Arduino/legacy/`: actuator registers and stroke time, the actuator not answering while it
   moves and dropping what arrived, the cycle count, the lights' two registers, a wire time
   per transaction at 9600 baud, a time-out for an unanswered command, and four switchable
   faults (`MAZE_CONTROL_SIM_BUS_FAULTS`: no reply, bad CRC, wrong value, device missing).
   `sim/bus_check.py` is the permanent test (in `checks/rig_check.sh`); it also drives the
   program's own `Actuator` class through one, two and three failed attempts and a give-up.
   The 62 sessions: default mode equals the T53 captures (one run slipped under load and was
   equal when rerun alone, T52); firmware mode passes all 62 own checks with the same trial
   rows, and writes 297 WARNING lines (first attempt unanswered, `NoResponseError`), none
   given up. Those 297 of 32,726 actuator commands, in 43 of 62 sessions, reach a barrier
   that is still moving, and the retry after the 0.5 s pause rescues every one (see T59, T60).
   Pump added the same day: the sketch that matches the program (8 registers, 5 written,
   delivery time in 5 to 7) was in Ryan's Arduino folder and is now
   `Arduino/legacy/SyringePumpControl_Toshiba_AccelStepper.ino`; the older
   `SyringePumpControl_stepback_Toshiba_Modbus_Maze.ino` (3 registers, does not compile)
   stays beside it. The model: the pump does not answer while it delivers, clears registers
   0 to 4 afterwards and reports the time; move times follow the stepper library's speed
   and acceleration, including its handling of acceleration 0 (T61). The 62
   sessions in firmware mode with the pump model equal the run without it: 2,112 reward
   commands (the default row, 3.05 s each), none sent to a pump that was still delivering.
   Not modelled or not verified: the pump's end sensors and buttons; which sketches the
   boards really run; stroke
   and answer times, which are computed from the sketch and not measured on the rig; a
   barrier's state still changes when the command is accepted, not when the stroke ends;
   replays of recorded sessions in firmware mode.
   Still to do: the display Pis and the tracker Pi (late, lost or repeated frames; no answer
   to `Start`); measured timings.
2. **T32 [P2a] SIL on the Mac.** Dedicated `~/venvs/maze-control` on Python 3.11 (the rig's
   version) from a tracked requirements file exported from `mazeControlpy11`; PyAudio needs
   PortAudio (`brew install portaudio`). The shared `ai-venv` lacks PyQt5, minimalmodbus,
   pyserial, PyAudio, msgpack and msgpack_numpy and stays as it is.
3. **T33 [P2a] SIL: headless run under pytest** (`QT_QPA_PLATFORM=offscreen`; `sim/smoke.py`
   becomes the first test; pytest is not in the rig's environment).
4. **T41 [P2b] Make the frame-locked replay cheaper per frame.** After the first round
   (2026-12-09) session 1598 replays in 56 s, about 12 times real time, on roughly two cores:
   the replay runner now waits in a real Qt event loop (its 2 ms polling had cost up to 2 ms at
   every clock step). About 2.8 ms of real time per frame remain, not yet traced: candidates are
   lossless video writing, display drawing, packing and unpacking the 691 kB frame, and the
   scheduler steps for the control worker's 10 ms polls.
   Headless option added the same day: `MAZE_CONTROL_SIM_HEADLESS=1` (`sim/__init__.py`) leaves
   the video worker receiving and decoding every frame and writing the coordinate CSV, but
   draws no frame and writes no video file (no edit to `main_ryan.py`: the harness replaces the
   window's `display_video` slot and the program's `cv2.VideoWriter`). Session 1598 then replays
   in 32 s, about 21 times real time, on about 1.1 cores, with a device log byte-identical to
   the run with video. Still open: trace the remaining 1.6 ms per frame, then run the chosen
   test set (T37) in parallel with `OMP_NUM_THREADS=1`.
5. **T35 [P2b] Golden recordings** of `device_log.jsonl` per session type, then CI (T7).
   **Reference set stored 2026-12-20.** `checks/reference_runs.txt` names 64 walking-rat
   sessions: two of each session type, all 20 of `Fixed Cue Rotate`, the eight Exposure
   runs and two On-Off. `checks/rig_check.sh --make-reference` runs them through
   `main_2s2c_v2.py` and keeps their captures on the Linux machine in
   `~/maze-control-reference/captures` (no longer in `/tmp`). `checks/reference_digest.json`
   holds one hash per run, so the stored set can be recognised and is tied to a commit.
   `checks/rig_check.sh --reference` (about 40 minutes) runs the 64 again, checks that the
   stored set is the one the digest names, and compares every file. First run: 64 of 64
   equal. The set equals the earlier captures of the same sessions (`/tmp/t3reg`) except
   for the start-up log line added with T66. A change that is meant to alter what a session
   writes remakes the set and commits the new digest with it. Left: reference captures for
   the replay cases (they hold real session data, so they stay on the Linux machine).
   **Goal check added the same day (T31).** `sim.rat_session` now compares every reward with
   the session's plan as made before the run, not only with the goal the rat was shown. In
   `Fixed Cue Switch`, `Fixed Cue Switch Twist`, `Dark Reverse` and `Rotate Reverse` the goal
   must move to the opposite corner after trial 16 and at no other trial; in every other
   type it must never move. All 64 sessions pass.
6. **T2 Modbus bus and timing.** One bus object per serial port: lock (one transaction at a
   time), minimum gap between transactions, retry policy that reports a final failure (today
   `attempt <= self.tries` is always true) and reads that return their value. Named constants
   for registers and command codes; device classes take a bus and an ID; node IDs in one place.
   The 250 ms barrier stagger stays in `main_ryan.py` for now (T16). The SIL recorder replaces
   `minimalmodbus.Instrument`, below the classes T2 rewrites, so its register-level log should
   be unchanged by T2 apart from timing.
   **Structure built 2026-12-25** in `Ubuntu/mazecontrol/modbus.py`, with the same commands,
   tries and pauses as before: `Bus` (one per port, one command at a time under a lock,
   reads return their value, a final failure returns None and logs an error), the device
   classes `Actuator`, `SyringePump` and `RoomLights` on a bus and an ID, the device IDs,
   registers and command codes as named constants. The Modbus classes are gone from
   `mazecontrol/devices.py`, with the methods nothing called (`update_parameters`, which
   would have overwritten the cycle count, the single-register moves, the brightness
   setters). `main_2s2c_v2.py` builds one bus and its devices from the module's ID lists.
   **10 ms of silence after every exchange built 2026-12-26** (`SILENCE` in the bus). Against
   the 64 reference sessions: the program's commands to barriers, pumps, lights, displays
   and sound are the same and in the same order, each at most 0.155 s later (16 barrier
   commands of one change, 10 ms each). The simulated rat's events are identical, every
   file has the same number of rows, and in the trial tables only the time column differs.
   The reference set was remade for this change on 2026-12-26, and a second run of the
   same code is equal to it.
   **First run on the real maze, 2026-12-29** (Ryan at the rig, RC car, `main_2s2c_v2.py`
   at `f901505`, one short Fixed Cue 1 session): 58 exchanges (48 to barriers, 8 to the
   lights, 2 to a pump), every one answered on the first attempt, in 21 to 45 ms (median
   37). No warning or error in the log, and the crash log is empty. A second start the same
   day covered All UP, All DOWN (16 commands each, sent in 0.72 s) and the action-vector
   test button (5 barriers up, then 5 down): 45 more exchanges, all answered on the first
   attempt, the commands 48 ms apart. Ryan saw the barriers move as expected.
   **2.5 s of quiet after a failed exchange built 2026-12-29** (`QUIET` in the bus), in
   place of the 0.5 s pause after a failed write, and for reads too. The bus's own thread
   keeps it (T42), so the window is not held. In simulation a command sent to a moving
   barrier is now answered on the second attempt for a usual stroke, on the third for one
   of 3.5 s, and lost when the stroke outlasts all three. A device that never answers
   costs about 7.5 s on the bus (it was 1.6 s), and the commands queued behind it wait.

## Next

3. **T4 [P0] Session data folder into the local config.** Corrected 2026-12-16: the rig's older
   folder writes Landmark Guided Task sessions to the `WD_BLACK` drive, and this repo's
   programs write them to the `Seagate Backup Plus Drive` (the other way round from what this
   item said before). Both are external drives, named in the code. From the rig's system log,
   which starts in 2025-02: the Seagate was last mounted on 2025-11-27, and `WD_BLACK` was in
   use until 2026-05-28. On 2026-12-16 and 2026-12-18 neither was connected.
   **Decided 2026-12-18 (Ryan): save to the rig's internal drive, with no external drive, and
   upload to Box each night (T56).** One data folder on the internal drive, set in the local
   config, holds every session type (Landmark Guided Task, PGT, the test folder) and the
   uptime logs (`UPTIME_ARCHIVE_DIR`), all of which name an external drive in the code today.
   The internal drive is 228 GB with 105 GB free on 2026-12-18. To settle: the folder's
   path, whether the sessions still on the two external drives are copied over, and when a
   session's local copy is removed (T56). The free-space check is T66.
   **Done 2026-12-18 in `main_2s2c_v2.py`** (`mazecontrol/storage.py`): `data_dir` in the
   local config, `~/Maze Control Data` when the key is absent, with `Session Data/LGT Data`,
   `PGT Data`, `TestFolder` and `Uptime Logs` inside it. No external drive is named any
   more. `main_ryan.py` is frozen and still names the external drives. Not done: the data
   still on the two external drives is not copied anywhere.
   **Capacity, measured 2026-12-18 from the file sizes on Box:** a session's video is 30 GB
   at the median in 2026 (26 GB in 2025), 44 to 47 GB at the 95th percentile, and 113 GB at
   the largest. Of the 221 days with sessions in 2025 and 2026, 44 recorded more than 100 GB
   (median day 64 GB, largest 201 GB). The internal drive has 105 GB free, so on about one
   day in five it cannot hold the day's sessions, even when every night's upload works.
   Ryan to choose: a larger internal drive, a smaller video (the files are `.avi`), or an
   upload between sessions on heavy days.
4. **T6 [P0] Tag the as-run state**, e.g. `as-run-2026-11-03`. **Done 2026-12-20**, two
   annotated tags, pushed. `as-run-2026-11-03` is on `414c780`: the two control programs as
   committed on 2026-02-18 and unchanged until the first cleanup edit on 2026-11-04. The
   name matches the snapshot of the rig's own folder taken that day; that folder was never
   under git and differs in a few places (T3). `pre-refactor-2026-12-20` is on `0e440f3`:
   `main_ryan.py` with its small later edits, the version the simulated reference sessions
   were recorded from, and the last commit before T46 removes legacy code.
5. **T7 [P1] Lint and compile CI**: `py_compile` and pyflakes on the Python (`Ubuntu/` and `Raspberry-Pi/`); `arduino-cli compile`
   with warnings for `arduino:avr:nano`; GitHub Actions on every push.

## Pool

- **T50 [P1] Coding standard, enforced by local checks (added 2026-12-10; rules confirmed by Ryan 2026-12-20).**
  Left: `main_2s2c_v2.py` and `mazecontrol/devices.py` are still excluded from lint and types.
  Each part comes under the standard when the refactor reworks it.
  *Started 2026-12-10.* Decided with Ryan: lines of 100 characters; all checks run locally,
  no hosted CI. Written: `Docs/coding_standard.md` (draft for Ryan to confirm), `pyproject.toml`
  (ruff and mypy settings, the exclusion list), `checks/check.sh` (format, lint, types, compile,
  the scan for addresses, emails, passwords and runtime files), `checks/rig_check.sh` (the
  simulation checks on the Linux machine, with `--set` for an old-against-new capture
  comparison) and `.githooks/pre-commit`. The hook is not turned on yet: `Ubuntu/sim/` does
  not pass (20 files to reformat, 718 lint findings of which 349 are missing type hints, 117
  bare numbers and 114 long lines; 167 from mypy). Next: bring `Ubuntu/sim/` up to the
  standard, reformatting in a commit of its own, then turn the hook on, then T49 (logging).
  *`Ubuntu/sim/` brought up to the standard 2026-12-11 and the commit hook turned on*
  (`git config core.hooksPath .githooks`, once per clone). The reformat is its own commit.
  Behaviour was checked on the rig against the stage 3 reference captures, the picture
  hashes and the replays. `checks/check.sh` passes on every covered file.
  Still open in the rules: mypy strictness and the docstring style (drafted as normal mode
  and Google style), and whether to move to PyQt6 (not planned; its own item if wanted).
  Write the standard as `Docs/coding_standard.md` and hold its settings in one `pyproject.toml`,
  so the editor, a pre-commit hook and CI (T7) all run the same checks. Draft rules:
  formatting by `ruff format` (no hand formatting, one line length); lint by `ruff check`
  (unused imports and names, shadowed builtins, bare `except`, mutable default arguments,
  import order, PEP 8 names); type hints on every function's parameters and return value,
  checked by mypy or pyright; a docstring on every module, class and public function that
  says what it does and its units and coordinate frame where they apply, with comments for the
  reason behind code and none that restate it; no `print` in program code once the logging
  class exists (T49); no bare numbers for times, addresses, zones or door indices (named
  constants or the config); no commented-out code; a limit on function length or complexity;
  tests for new code, all run in CI with the SIL checks and the reference comparison; a
  secrets and address scan (the repository is public); commit message format.
  Apply it strictly to new and refactored code (`Ubuntu/sim/` first). `main_ryan.py` cannot
  pass yet and `main_2c2s.py` must not be edited, so both start on an exclusion list, and each
  part of `main_ryan.py` comes off that list as the refactor reaches it. Reformatting
  `main_ryan.py` goes in a commit of its own with no other change, checked by the reference
  comparison. Arduino firmware: compile with warnings as errors (T7) and a `clang-format` file.

- ~~**T51 [P2] An Exposure session's seed does not reproduce it (found 2026-12-11).**~~
  **Fixed in v2 2026-12-11.** `main_ryan.py` calls `random.seed` only in
  `generate_start_goal_pairs`. Exposure does not go through it and draws its time-outs with
  `random.gauss(45, 10)` unseeded, so the stored seed could not recreate the session.
  `main_2s2c_v2.py` now seeds the generator from the session's seed at the top of its Exposure
  branch. This is the copy's first and so far only difference from `main_ryan.py`, which is
  unchanged (the harness seeds for it in `sim/rat_session.py`). Checked with the harness's
  own seeding removed: the eight Exposure conditions repeat, and equal the reference captures.

- ~~**T52 [P2] A simulated run can differ once in a while under load (found 2026-12-11).**~~
  **Fixed 2026-12-11.** The frame-locked clock gave up on a woken thread after 50 ms of real
  time without clock activity, which a busy machine could run out while the thread was still
  working (caught once with the rat's thread in the middle of planning a path). The scheduler
  now asks Linux (`/proc/self/task`) whether any thread of the process is running, waiting
  for a processor or waiting for the disk, and gives a thread up only when none is. Measured
  with sixteen sessions at a time on twelve cores, 40 sessions: 6 differed from the reference
  before, 0 after, in the same total time. The allowance runs out about four times per
  session, so the extra look costs nothing. Outside Linux the 50 ms alone still decides.

  *Seen again 2026-12-14:* 1 run of 124 (two batches of 62, ten sessions at a time on the
  rig) slipped by two frames from about 35 s on; the same condition run alone was equal.
  So the fix made the flake rare, not impossible. When a batch shows one differing run
  whose device times are shifted, rerun that condition alone before reading it as a change
  in behaviour.
- **T8 [P1] Schema startup check**: refuse to start if the database's `user_version` or columns
  don't match `schema.sql`; stamp the rig's copy (version 0, same layout) as version 1.
- **T9 [P3] Drop action-vector columns 27–30** (the retired cue lights). Nothing sets or acts on
  them since T1, but the readable action vector still shows them as its "UV Light" column (index 8),
  and removing the columns would shift every later index. Goes away with the action vectors in P3.
- **T10 Block a session when the noise DAC is missing** (today it only prints); fix the device
  search, which only checks devices numbered below the default output.
- **T11 [P5] Actuator firmware: non-blocking state machine** with a busy/status register;
  removes `clearBuffer`; also fixes `doNothing;` (no call) and the flush reading one byte too
  many. (rig)
- **T12 [P5] Light firmware: clamp PWM to 0–255** (values above 255 wrap on the 8-bit timer). (rig)
- **T14 Pump `get_time`**: name the registers 5–7 and the `tc1*10000 + tc2*100 + tc3` decoding.
  **Done 2026-12-25** with T2: `SyringePump.delivery_time` and the `PUMP_TIME_*` registers in
  `mazecontrol/modbus.py`.
- **T15 Rig tidy-up at cutover**: PyCharm run config on `~/maze-control`; the live file is
  `main_ryan .py` (space in the name); archive the dated copies of `main_ryan` (leave other
  people's files alone); the rig's `~/.ssh/config` sets `User root` for every host.
- **T16 [P6] Retune or drop the 250 ms barrier stagger** after the firmware fix; keep it if the
  12 V rail needs it. (rig) (protocol)
  **Decided 2026-12-25: 10 ms of rest**, without waiting for the firmware. See T42.
- **T17 White noise level and band**: N(0,1) into float32 clips about 32% of samples, and the
  noise runs to 96 kHz while the Methods state 50 Hz–20 kHz at about 60 dB. (protocol)
- **T21 Move the cue-display buttons to where the UV buttons were.** In the control-panel grid
  (`main_ryan.py`, `button_grid`), N cue (2, 4) → (0, 4), E (4, 6) → (4, 8), S (6, 4) → (8, 4),
  W (4, 2) → (4, 0), so each cue sits at the outer end of its arm. Check the grid still lines up
  with the barriers. (rig)
- **T22 Terminal output panel under the video feed.** A read-only text box in the video column
  showing what the program prints (the same lines as the launcher's terminal and log). Prints
  come from several threads, so route them to the box through a Qt signal rather than writing to
  the widget directly; keep them going to the terminal and the log as well. Cap the number of
  lines kept. (rig)
- **T49 Saved logs.** Today what the program prints survives only in the terminal and in the
  launcher's `~/maze-control-launch.log`, which each launch overwrites, so there is no record
  of what happened in a past session. Design settled 2026-12-11:
  - `Ubuntu/mazecontrol/log.py`: a module of functions (`get`, `start_session_file`,
    `end_session_file`) on the standard `logging` module. No Logger subclass, no singleton
    class, no shared LOGGER object. Each part asks for its own named logger (`maze.session`,
    `maze.video`, `maze.devices`, `maze.gui`, `maze.sound`, ...).
  - **Session log:** one file per session in that session's data folder, named like the files
    already there. Every line from every thread, DEBUG included, with time, level, thread and
    logger name.
  - **Uptime log:** the whole time the control GUI is open, including everything outside a
    session (start-up, subject selection, device connection, manual door and cue tests). One
    file per day, appended, in a folder kept out of git (`Ubuntu/logs/`). Changed 2026-12-11:
    old files are no longer removed. At start-up and at each change of day the files of
    earlier days are gzip-compressed and moved to `Maze Control Data/Uptime Logs` on the
    data drive, beside `Session Data` (`UPTIME_ARCHIVE_DIR` in `main_2s2c_v2.py`). The
    program uploads nothing: the copy to Box is T56. While the data drive is not mounted they wait in `Ubuntu/logs/`,
    compressed. An empty crash file is deleted. Tested by the `stored` case of `log_check`.
    During a session, lines go to both files.
  - The terminal keeps showing INFO and above.
  - **Coverage:** `sys.excepthook` and `threading.excepthook` (uncaught errors with their
    traceback), `qInstallMessageHandler` (Qt's warnings, `maze.qt`), `faulthandler` (every
    thread's stack to a crash file on a hard crash), and a copy of the terminal's output and
    error streams at the operating-system level into the uptime log, so text written by C
    libraries is kept too. Each line reaches the disk as it is written.
  - Time stamps come from the program's own `time` object, so simulated runs repeat.
  - **Stages, each checked against the reference captures:** (1) prints become log calls
    with identical printed output; (2) add the files and the coverage; (3) sort the lines by
    level.
  - **Permanent harness tests (stage 2):** an error raised on purpose in the main thread, in
    the session worker and in a Qt slot must end the session log with a CRITICAL line and the
    traceback (confirm that the Qt slot's error reaches the hook before PyQt5 aborts); raw
    output written to the terminal's file descriptor must appear in the uptime log.
  - *Stage 1 done 2026-12-11*: the 102 `print` calls of `main_2s2c_v2.py` are log calls at
    INFO through `log.printed()`, which keeps print's text.
  - *Device module copied 2026-12-11* (decided in a side chat, before stage 2):
    `Ubuntu/mazecontrol/devices.py` is `MazeControl_ZMQ.py` unchanged except that its 31
    prints are INFO lines on `maze.devices`, and `main_2s2c_v2.py` imports it. Otherwise the
    device layer's lines (connections, Modbus errors) would reach the terminal and the uptime
    log only. `MazeControl_ZMQ.py` stays as it is for `main_ryan.py`. The copy is exempt from
    the coding standard until it is reworked. Note: the simulated devices never reach those
    31 lines (no Modbus error, the cue display is a stand-in), so the captures prove the
    import change, not the lines' text. That needs T45.
  - *Stage 2 done 2026-12-11*: `log.py` has the session log (`<subject>_log_<session
    number>_<date>_<time>.log` in the session's folder, open from the folder's creation until
    the session video thread stops), the daily uptime log (`Ubuntu/logs/` on the rig, the
    scratch folder's `logs/` in a simulated run; `*.log` is already ignored by git), time
    from the program's clock rounded to the millisecond, thread names, the uncaught-error
    hooks, Qt's messages, the crash file and `copy_terminal()` (rig only: in a simulated run
    the harness's own recorder sits on the output stream). Permanent test `sim/log_check.py`,
    part of `checks/rig_check.sh`: errors in the main thread, in the real session worker's
    `run` and in a Qt slot, and raw output to both terminal descriptors. Captures show a log
    file's times as seconds since its first line. The simulated clock now starts on a whole
    second, without which those times differed by 1 ms between runs. Checked: 62 sessions
    twice through v2 are equal, session logs included, and differ from the reference only by
    the new log file.
    Not yet in the logs: the git commit the program ran from, dialog answers and zone entries
    (stage 3 or T53). `copy_terminal()` has been tested by `log_check` only, not with the
    real GUI on the rig's terminal.
    The archive folder has not been tried with the real data drive (not mounted on
    2026-12-11) or with a real copy to Box (T56).
  - *Stage 3, done 2026-12-11.* Each of the 133 lines has its level and a plain message
    (`log.printed()` is gone), and the 32 commented-out prints are deleted. DEBUG, so off
    the terminal and in the files only: the barrier lists, the bare action vectors and
    scores, the zone check loop lines ("Trial: Goal Zone Check Loop", "Waiting to enter
    zone"), the trial order generator's lines ("looping", "fails:"), the orientation
    lines, the switch and detour checks, and the cue displays' message echoes. INFO:
    rewards, time-outs, goal switches, "Rotate Reverse", detour start, session finished,
    video start and stop, sound, display connection. WARNING: "A Subject has not been
    selected". ERROR: device read and write failures, a failed video frame, a missing sound
    device, an action vector list that was not made. Checked on the 62 sessions against
    stage 2's captures: device log, database and data files equal, the session logs equal
    apart from the level, and the printed output a strict subset (about 31,000 lines down
    to about 800). The device module's 31 lines are still not reached by the simulated
    devices (T45). Still not in the logs: the git commit the program ran from, dialog
    answers and zone entries (T53, T44).
- ~~**T53 Log the device and tracker traffic (after T49).**~~ **Done 2026-12-14.**
  - *Devices* (`mazecontrol/devices.py`): the three Modbus send methods go through one
    `_send`, which logs every attempt: DEBUG when answered (device, command, register,
    values, answer, attempt, milliseconds), WARNING when an attempt fails (with the error's
    class: `NoResponseError` is a time-out), ERROR when the last attempt fails. The old
    lines for a failed command were garbled and the "failed N times" one could never run.
    The waits and the number of sends are unchanged. A cue display command is logged
    before the wait for the answers, so a display that never answers leaves a last line.
  - *Tracker* (`mazecontrol/frames.py`, used by both video loops): a WARNING for each gap
    in the frame counter (with the number of frames missing), each late frame (captured
    more than 1.5 frame periods after the one before) and each frame whose counter did not
    advance, and a totals line when the stream ends.
  - A capture now puts log lines of the same simulated instant in the order of their
    thread's name, because two threads writing at one instant do so in either order (the
    main thread's device lines against the session thread's lines).
  - Checked by the new `sim/traffic_check.py` (a stand-in device that fails a set number of
    times; a stream with a gap, a late frame and a repeated frame), now part of
    `checks/rig_check.sh`, and on the 62 sessions: against stage 3 the logs and the printed
    output only gain lines (about 560 device lines per session log and one frame totals
    line) and every other file is equal; two runs through v2 are equal in 61 of 62, the
    odd one being the T52 flake.
  - Not covered: lateness is judged by the Pi's own time stamps, not by when a frame
    reaches the control computer. Experimenter actions are T44.
- **T58 `mc_read_register` sends three times and returns nothing.** Found while doing T53.
  The read loop has no `break` and no `return`, so `get_cycle_count`, `get_brightness` and
  the pump's `get_time` would each read three times and get `None` (`get_time` would then
  fail on arithmetic). Nothing in `main_2s2c_v2.py` calls them today. Fix when the device
  module is reworked (with T45), and T55's status registers need it.
  **Done 2026-12-20** in `mazecontrol/devices.py`. A read ends at its first answer and
  returns the register's value, or None when no attempt was answered. `mc_write_register`
  and `mc_write_registers` return True when the device answered and None when it did not
  (they returned nothing before, and nothing uses the value yet; T62 will). The pump's
  `get_time` returns None when any of its three reads failed. `sim.traffic_check` covers a
  read answered at once, after one failure and never, and what each command returns. No
  session sends a read, so the device commands of a session are unchanged.
- **T59 Bare numbers in the device module, case by case.** `mazecontrol/devices.py` passes
  timing and protocol values as unnamed numbers. Ryan, 2026-12-15: the pauses are remnants
  of the register overflow bug, so each one needs a review of whether it is still needed
  before it gets a name; do not just name them all. To review:
  - the 0.5 s wait after a failed write (`mc_write_register`, `mc_write_registers`; carried
    into `_send` as `pause=0.50` by T53), and why the read has none;
  - `tries = 3`, and the 0.01 s waits between the pump's two reads in `get_time`;
  - the 250 ms `intermodbus_sleep_time` in `main_2s2c_v2.py` (see T42);
  - the 9600 baud rate and the serial time-out each device is created with;
  - default arguments (brightness 250, pump pulse width 25);
  - the register addresses and command codes in every device method, which must match the
    Arduino firmware and are tied to it by nothing today (with T55 and T45).
  The overflow bug (Ryan, 2026-12-15): the actuator sketch moves a barrier inside `delay()`
  and does not poll the bus until the stroke ends, so a command sent meanwhile is lost; the
  pump has the same fault. The pauses and retries are what get a command through today
  (T45 counts 297 of 32,726 actuator commands rescued this way in the simulated sessions),
  so none of them can go before the firmware is fixed (T60).
  For each: whether the firmware still has the fault, whether the
  value is still needed, then keep it with a name, a unit and the reason, or remove it on
  purpose with a rig test. Lint does not catch these: the file is exempt, and `PLR2004`
  only covers comparisons. (rig for any value that changes)
- **T60, added 2026-12-22: shorten the library's time-outs in the same rewrite.** A frame
  that arrives damaged makes every board deaf for up to 2 s (`Docs/rig_facts.md`, 1.4 to
  1.6). Set `RS485.setTimeout()` and the libmodbus byte time-out to about 10 ms in each
  sketch, then repeat the cut-frame measurement of `mazecontrol/bus_timing.py --resync` on
  the bench and on the rig. Find out first whether the boards hear each other's answers.
- **T60 Firmware: actuators and pumps answer while they move.** Decision (Ryan,
  2026-12-15): fix the blocking design with an interrupt. Today the actuator sketch runs a
  stroke inside `delay()`, polls the bus only afterwards and then clears the receive
  buffer, so a command sent during a stroke gets no answer; the pump does the same while it
  steps. Design: a timer interrupt times the motion, and `loop()` keeps calling
  `ModbusRTUServer.poll()`, so every command is answered at once. To settle: what a command
  to a moving device does (queue it, refuse it with a Modbus "busy" exception, or replace
  the move), a state register the program can read (with T55), and a stop command. A
  draft, `Arduino/legacy/ActuatorControl_Modbus_Maze_NonBlocking/`, already does this for the
  actuator with a 1 kHz Timer2 interrupt, command 3 (stop) and state register 7; it is
  reviewed below, not flashed or bench-tested. The pump's sketch is
  `Arduino/legacy/SyringePumpControl_Toshiba_AccelStepper.ino` (T45); its `moveMotor` loop is the
  part to replace, and T61 belongs in the same rewrite. Steps: add both behaviours to `sim/bus.py` (old and new firmware) and run the 62 sessions
  against each; bench-test one actuator and one pump off the maze; flash the rig; then
  review the pauses and retries (T59) and the stagger (T42). Record which sessions ran
  which firmware. (rig, bench)
  Review of the draft, 2026-12-15 (read against the blocking sketch and the ArduinoModbus
  library; not flashed). It compiles for `arduino:avr:nano` with the libraries in Ryan's
  Arduino folder (15,040 bytes, 786 bytes of RAM free). What holds:
  - the motion profile is the blocking sketch's, step for step (full PWM for the middle
    time plus one deceleration step, one PWM step per `decelStep` down to floor + 1, then
    the end time), and the no-ramp case is kept;
  - Timer2 does not touch the motor pins (9 and 10 are on Timer1);
  - `poll()` returns at once when no byte is waiting, so the loop is free between frames,
    and the interrupt stops the motor even while `poll()` is held by a broken frame;
  - the EEPROM write is in the loop, not in the interrupt.
  To fix or decide before flashing (2 and 3 are settled by T62: no waiting command):
  1. The variables the loop hands to the interrupt (`ticks`, `currentPWM`, `pwmPin`,
     `floorPWM`, the three times, `activeCmd`) are not `volatile` and are set with
     interrupts on, just before `phase` changes. It works only as long as the compiler
     keeps that order. Set them and `phase` inside one `noInterrupts()` block.
  2. A waiting command starts in the same loop pass in which the stroke ends, so an
     opposite command reverses the motor with no pause. With the blocking sketch the retry
     gave at least half a second. Decide a pause, or confirm on the bench that the driver
     and the actuator take the reversal.
  3. Only one command waits, a later one replaces it, and the program is told nothing.
     Decide whether that is wanted or whether a second command should be refused with
     Modbus's "device busy" answer. In the 62 simulated sessions no waiting command
     was ever replaced.
  4. After a lowering the loop spends about 13 ms in the EEPROM write. A command arriving
     then is answered that much later, against the program's 50 ms time-out, which also
     has to cover a 20 ms request and an 8 ms answer. Measure on the bench; if it is
     tight, write the count less often or raise the time-out.
  5. Command 3 (stop) leaves the barrier part-way with state 0, and nothing in the
     program sends it or reads register 7 yet. Decide what uses them (with T55).
  6. `decelStep` 0 runs the whole ramp inside one interrupt (up to 185 PWM writes). The
     program always sends 1; refuse 0 or leave a note.
  Unchanged from the blocking sketch and still open: the cycle count is a long shown in a
  16-bit register, the node ID is a constant edited per board, and `update_parameters`
  in the program would overwrite register 5 (T18).
  The draft's behaviour is in the simulated bus as `MAZE_CONTROL_SIM_BUS=nonblocking`
  (`NonBlockingActuator`, tested in `sim/bus_check.py`). The 62
  sessions against it: all pass their own checks with the same trial outcomes as the
  blocking run, no command fails and no retry happens; the 19 sessions in which no command
  met a moving barrier are equal to the blocking run, and the other 43 differ only in
  timing. 297 of 32,726 actuator commands waited (at most 0.46 s), and every one of them
  was the opposite direction of the running stroke, so point 2 happens 297 times: with
  this sketch each is an instant reversal, where the blocking sketch and the retry left a
  pause.
  **Firmware v2 written, 2026-12-23** (Ryan: build the interrupt design for the pumps and
  the barriers, then flash). `Arduino/legacy/v2` holds three sketches and a shared header:
  `ActuatorControl_v2` (the draft with its review points 1 to 6 settled: shared variables
  set with interrupts off, no waiting command, PWM above 255 and a ramp step of 0 refused),
  `SyringePumpControl_v2` (the delivery stepped by AccelStepper from a 20 kHz Timer2
  interrupt; speed or acceleration 0 refused, T61), `LightControl_v2` (brightness held at
  255, T12) and `MazeBus.h` (response time-out 50 ms, byte and stream time-outs 10 ms; the
  status registers of T55 on every board). A busy board refuses a command and counts it, as
  T62 decided. `checks/firmware_check.sh` compiles all 21 builds for `arduino:avr:nano`
  (actuator 15,748 bytes with 742 bytes of RAM free, pump 19,756 with 778, lights 13,848
  with 911; the old actuator sketch leaves 820). `Arduino/legacy/v2/firmware_bench.py` is the
  bench test. Not done: nothing has run on a board, the simulated bus still has the draft's
  waiting command, and the control program does not read the new registers.
  **Order that matters:** the maze must not be flashed before the program confirms each
  action (T62). The old program relies on the retry after an unanswered command. With v2
  that command is acknowledged and refused, so the 297 A4 commands above would be lost.
  To check on the bench: the pump's delivery time and weight against the old sketch (each
  step can be up to 50 us late, about 4 % at 1600 steps/s), the stroke times, the deaf
  times, and the answer time during an EEPROM write. `Arduino/legacy/v2/README.md` lists them.
  **Parked (Ryan, 2026-12-23).** The firmware change comes later in the refactor. Ryan is
  writing firmware that measures the actuator's motor current to tell whether a barrier is
  fully up or down, and the two will be combined then. Until then the maze keeps the
  blocking sketches, and the program work goes on against them. `Arduino/legacy/v2`, the build
  script and the bench test stay as a starting point: compiled, never run on a board.
  Ideas noted for that later version, none built: the bus speed held in a register and the
  EEPROM (answered at the old speed, applied at power-up, any invalid value falls back to
  9600; a board at the wrong speed is found by trying the four speeds), or as a build
  setting, which compiled at 57600; and writing the cycle count less often or over rotating
  addresses, since the EEPROM is rated for 100,000 writes a cell and the count is written at
  every lowering (an estimated 15 to 20 a session for each barrier).
- **T61 Pump: an acceleration of 0 is ignored by the stepper library.** Found while
  modelling the pump (T45). Every reward command sends its own acceleration with the steps
  and the speed, so the fault exists only when the value sent is 0:
  `AccelStepper::setAcceleration(0)` returns without doing anything, and the pump then moves
  with the acceleration the library last held (1 step/s2 after power-up, otherwise the last
  value above 0 it was sent). Only row 0 of the pump parameters (reward volume 50; same
  values in the rig's file and in the example) sends 0: 416 steps, 320 back, speed 1250.
  With it a delivery takes about 77 s after power-up and about 2.7 s after a delivery with
  acceleration 800, and the pump does not answer for that long (T60). The step count, and
  so the volume, is unaffected. Ryan, 2026-12-15: sessions give the 100 ul reward only (row 1: 544 steps, 320 back, speed
  1600, acceleration 800), which is known to work, and the volumes were calibrated with
  this sketch; deal with the rest later. Also for later: the loaded file's rows 0, 3, 4 and
  5 have other step counts than `syringe_pump_parameters_water_30ml.json` in the rig's old
  folder (saved 2023-03-31, a week after the sketch; rows 1 and 2 agree at 544 and 640), so
  decide which file is the calibration of record before any other volume is used. To do, with the firmware rewrite (T60): give row 0
  a real acceleration or remove the row; have the sketch or the program refuse an
  acceleration of 0 (and a speed of 0, at which the library never steps and the pump
  hangs). The rewrite must keep the step counts and the motion profile, or the volumes
  need calibrating again. (rig)
- **T62 One action at a time per device, confirmed by reading its state.** Decision (Ryan,
  2026-12-16): after a command the control program checks the device's state, and no other
  action command is sent to that device, or stored on it, until the action is complete. For
  one device: write, wait the expected completion time, read the state, then free the device.
  For an action on several devices (a barrier change): send all the writes one after the
  other with no reads in between, then check the states. It applies to the actuators, the
  pumps, the lights and the cue displays. This settles two open points of T60: a moving
  actuator does not keep a waiting command (the draft does today), and the reversal at the
  end of a stroke no longer happens inside the firmware.
  What each device offers today:
  - Actuator: the blocking sketch sets register 0 back to 0 when the stroke ends, so a read
    after the expected time already confirms it; a read during the stroke gets no answer.
    The draft answers at any time, with the state in register 7. The barrier sketch on
    `MazeBus.h` (2027-01-01) answers at any time, with the state in register 20 and the
    barrier's place in register 17 (T85).
  - Pump: registers 0 to 4 are cleared and 5 to 7 hold the delivery time once it is done.
  - Lights: no motion, so reading the register back is the whole check.
  - Cue displays: the program already waits for each reply (REQ/REP), but the display script
    replies before it draws, so the reply means "received". Move the reply after the
    `flip`/`update`. The wait has no time limit, so a dead display freezes the program.
  - Tracker video: covered by the frame counter (T53); only `Start`/`Stop` are commands.
  Design notes:
  - "Complete" means that the timed stroke or the steps ended. No actuator has a position
    sensor, so a jammed barrier still reports complete.
  - State 0 alone cannot tell "finished" from "never started" or "restarted". Add a register
    with the number of completed actions (with T55's restart count) and compare it.
  - The library's `poll()` carries out every write and answers it, so the sketch cannot
    send Modbus's "busy" answer without replacing `poll()`. Instead: ignore a command that
    arrives during an action, clear register 0 and count it as rejected (T55). Stop and
    reads are always accepted. The control program's own lock is the main protection.
  - The control program must remember which position each barrier should have, and send the
    command when the barrier is free; otherwise a change that comes too early is lost.
  - `state_barrier_list` is set when the command is sent. Keep two values per device:
    commanded and confirmed.
  - The waits must not be on the GUI thread, which sends the session's commands today (T42).
  - A state read takes the bus for about 16 ms at 9600 baud, so writes go before reads.
  - A device that is not complete after its expected time plus a margin: log an ERROR and
    show it in the GUI. Decide whether the session pauses.
  Numbers from the 62 simulated sessions (6,529 barrier actions, 1 to 10 barriers each):
  stroke 1.5 to 3.0 s; the writes of one action take at most 0.25 s; 297 actions need a
  barrier that is still moving (271 down then up, 26 up then down; wait at most 0.46 s),
  and 805 start while any barrier is moving (wait at most 0.51 s).
  All 297 are the same barrier, A4 (index 3), which has the longest stroke in
  `actuator_parameters.json` (2500 ms up, 2450 ms down; the others are 1050 to 2000 ms).
  Ryan, 2026-12-16: the brushes of A4's DC motor are probably wearing out. Check or replace
  the motor and time its stroke again; with A2's times (2000 up, 1950 down) none of the 297
  would occur. (rig)
  Decision (Ryan, 2026-12-16): the whole next barrier action waits until every barrier of
  the previous action is confirmed, so two maze states never overlap (805 cases, at most
  0.51 s plus the state reads). A design in which the rat needs the barriers to react very
  quickly could suffer from the wait; the current designs do not. See T63 for the warning.
  Decision (Ryan, 2026-12-16): barriers do not wait for a pump. A running delivery blocks
  only the next delivery by that pump. (The program sends the next barrier action 1.02 s
  after most rewards and a 100 ul delivery takes 2.91 s, so waiting would have delayed 1,802
  of 2,112 deliveries in the simulated sessions by about 1.9 s.) Barriers also do not wait
  for each other within one action: its writes go out one after the other, and the states
  are checked after the last write.
  Order: T58 (reads return their value), T42 and T2 (one device worker that owns the bus),
  the check itself with the blocking sketches, then T60's firmware. This changes timing on
  purpose, so compare trial outcomes, not device logs, with the reference captures.
- **T63 Warn when a session design asks for barriers that are still moving.** Decision (Ryan,
  2026-12-16): the future session designer raises a warning when two barrier actions can
  follow each other faster than the maze can complete the first one (T62). The time one
  action needs is its longest stroke, from `actuator_parameters.json`, plus the writes and
  the state reads. Two checks: (1) in the designer, compare that time with the shortest
  possible time between two actions (fixed waits, and the rat's fastest run between the two
  trigger zones); (2) in simulated sessions, report each action that had to wait, for how
  long and for which barrier. The control program logs a WARNING for each such wait in a real
  session. Do it with the protocol preview and the session engine (P2c and P3a in the plan).
- **T64 Track how much reward is left in each syringe pump (later).** Idea (Ryan,
  2026-12-16): home the saddle that pushes the syringe at start-up, count its travel from
  there, and tell the control program roughly how much reward is left. The GUI warns when a
  session is started and a pump does not hold enough.
  Read in `Arduino/legacy/SyringePumpControl_Toshiba_AccelStepper.ino` (not tried on a pump):
  - There is no homing at start-up yet. The parts for it exist: an end sensor on the motor
    side (pin 16) and one on the syringe side (pin 17).
  - No delivery runs while either sensor is active, so homing must finish with the saddle
    moved off the motor-side sensor.
  - Count every step: deliveries, step-backs and the moves made with the two buttons, which
    do not go through the stepper library. A 100 ul delivery is 544 steps forward and 320
    back, so the saddle advances 224 steps. A power loss loses the count: home again.
  - Volume (Ryan, 2026-12-16): track the full stroke and estimate the volume from the
    syringe type and the saddle's position. The distance left to the syringe end is the
    volume left, so no fill level has to be entered. It holds once the saddle touches the
    plunger; before that, right after a refill, the estimate is too high.
  - Needed once: the steps of the full stroke between the two sensors, and the steps per
    microliter for each syringe type. For the 30 ml syringe the calibrated rows give about
    2.1 net steps per microliter (224 for 100, 416 for 200, 640 for 300), so a full one is
    about 64,000 steps, close to the limit of one 16-bit register. Use two registers.
  - Report the position in a new register (with T55 and the rewrite in T60). Steps left
    divided by the steps per delivery gives the deliveries left; compare that with the most
    rewards the session can ask of that pump.
  Possible before any of this: the sketch already sets coil 0 to 1 when the saddle reaches
  the syringe-side sensor, and the program never reads it (`fluid_empty` in
  `mazecontrol/devices.py` is set once and not used). Today a reward command to an empty
  pump is answered, so it looks delivered, but the motor does not run and the rat gets
  nothing. The command also stays in the registers and, as the code reads, runs later when
  the saddle is moved off the sensor. Read coil 0 at session start and in the check after
  each delivery (T62), and have the sketch clear a command it cannot carry out (T60).
- **T65 Save when the cue is turned off in an On-Off session.** Found in T3 (2026-12-16), and the
  same in the rig's version. After the cue goes off, the `trial` table still says `cue_on` = 1
  and `session_event` still names the cue's direction, so only the session log ("Cue turned
  off, trial n") tells which trials ran without a cue. Save `cue_on` = 0 for those trials.
  This changes what a session saves, so it is a commit of its own.
- **T72 Play Sound takes a time in seconds. Done 2026-12-23** (Ryan: "we just want the
  white noise, and the ability to just put the time"). In `main_2s2c_v2` the field next to
  Play Sound was a sound type (0 silence, 1 white noise), and the click slept 10 s on the
  GUI thread for noise. The field is now a time in seconds (1 to 3600,
  `values.SOUND_SECONDS`, 10 at start-up). The click starts the white noise and a
  single-shot timer ends it, so the window stays free. The player already ran in its own
  process, so no thread was added. While its noise plays the button reads 'Stop Sound',
  and a click ends the noise at once (Ryan, the same day). The button does nothing during
  a session. A session that starts while the button's noise plays takes
  the noise over and ends it as usual (this case is not tested). `main_ryan` keeps the
  sound type and the 10 s.
- **T71 Typed values are checked and flagged. Done 2026-12-23** (Ryan: "fix all this so
  values are checked and flagged if they aren't valid"), in `main_2s2c_v2.py` only.
  `mazecontrol/values.py` holds one limit for each typed value. A value that is not a
  whole number inside its limit gets an 'Invalid value' message that names the value,
  what was typed and what is allowed. The line also goes to the log, and nothing is sent.
  - Room and infrared brightness: 0 to 255.
  - Sound type: 0 or 1 (replaced the same day by a time in seconds, T72).
  - Video fps, shutter speed, ISO and motion threshold: a whole number of 1 or more. No
    upper limits are set, because none are known for the camera.
  - Barrier up and down time: 1 to 5000 ms. The upper limit is a choice, twice the
    longest stroke in use (2500 ms). Ryan confirmed the limits 2026-12-23.
  - Pump forward steps and speed: 1 to 65535. Backward steps and acceleration: 0 to 65535
    (one register each; the 50 ul row has an acceleration of 0).
  - Reward volume box: when the box is left with a volume that has no row, the message is
    shown and the box goes back to the volume of the row in use.
  - Start Session checks the four video settings and the infrared brightness before
    anything else, because the session reads them after it has started.
  - The HOST field is removed. No code read it.
  Not done: the values in the two parameter files are not checked when they are loaded,
  the subjects table takes any text (session type, delay), and T67 and T68 are as they
  were. Test: `sim.button_check`.
- **T70 The Add dialog lists the session type 'None' and refuses it.** Found 2026-12-23
  by the button test (T44), in both programs. The dialog's session type list has six
  items and `accept` compares the choice with the first five, so 'None' gets the error
  'Subject's cue retained empty or improperly entered'. To decide: accept 'None', or take
  it out of the list. The button test asserts the refusal as it is today.
- **T69 The E and W cue buttons read 'S CUE OFF' after being switched off.** Found
  2026-12-23 by the button test (T44), in `main_ryan` and `main_2s2c_v2` alike. In
  `control_cue` the branches that switch the east and the west cue off set the button's
  text to `'S CUE\nOFF'`. The display command and the state are right, and the text is
  corrected the next time another cue is switched on. **Fixed 2026-12-23** in
  `main_2s2c_v2.py` (the right letter in both branches). The frozen programs keep the
  wrong text, and the button test expects each program's own.
- **T68 At start-up the reward volume box says 100 ul and the 150 ul row is in use.**
  Found 2026-12-23 by the button test (T44), in `main_ryan` and `main_2s2c_v2` alike. The
  window starts with `syringe_pump_parameters = syringe_pump_parameters_list[2]`, the
  150 ul row, and then writes '100' into the box before the box is connected to
  `update_syringe_pump_table`. The table and the pumps therefore use the 150 ul row (640
  forward steps in the example file, against 544 for 100 ul) until the text of the box
  changes. Add To Session writes the subject's volume into the box, and Qt reports no
  change when the text is the same, so for a subject whose volume is 100 ul the row stays
  at 150 ul: on a freshly started program its manual rewards and its session's rewards
  get the 150 ul row, while the session records a volume of 100. **Fixed in
  `main_2s2c_v2` 2026-12-23** (Ryan: "fix this now so that session sets the correct
  volume"): the program starts on the row of the box, and Add To Session sets the row
  from the box even when its text does not change. This is a behaviour change: a 100 ul
  session of the new program sends 544 forward steps where the old programs sent 640.
  `main_ryan` and `main_2c2s` are frozen and keep the fault. What follows is the record
  of the fault. Any other volume, or
  any change of the box before the session, selects the right row. Read on the rig
  2026-12-23 (read only, with Ryan's go-ahead): the rig's parameter file has the same two
  rows as the example (544 forward steps for 100 ul, 640 for 150 ul), and the rig's
  program has the same start-up lines. Ryan confirmed it in the rig's window the same day:
  at start-up the box reads 100 and the Fwd column reads 640. Of the 59 CM subjects in the rig's database, 39
  have 100 ul and 20 have 150 ul (the 20 are all among the earliest, CM000 to CM027).
  The session table cannot say which row a session used: 2 of 2847 sessions record a
  volume. So a 100 ul subject got the 640-step row whenever the box had not changed since
  the program started, which holds for a whole day when every rat that day had 100 ul and
  nobody touched the box. Not known: how often that was the case, and what volume 640
  steps delivers (a weighed delivery would say). To do: start with the row the box
  shows, and pick the row from the box whenever a session is set up. This changes what a
  100 ul session delivers, so it is a behaviour change to decide, not a tidy-up. The
  button test asserts the mismatch as it is today.
- **T74 Decide what the database keeps.** Raised by Ryan 2026-12-23, after the subject's
  start delay was taken out of the window (T73): the `delay` column of `subjects` is now
  unused by `main_2s2c_v2` but still in the database, and that is the one thing left to
  deal with. Ryan's idea: version the database, with one database for the data from
  before the CM rats and one for the data after. Nothing is decided or built. To settle:
  - where the cut is: by subject (CM rats and later against everything earlier) or by
    date, and what happens to the subjects of other lab members in the same file;
  - whether the older database is a frozen archive that only `main_ryan` and the analysis
    read, and the newer one the only database the new program writes;
  - what the newer schema drops or changes (the subject's `delay`. Other candidates are
    the session's `reward_volume`, which 2 of 2847 sessions fill, and the session type
    'None' of T70), and how the schema carries a version number that the start-up check
    of T8 reads;
  - whether session and subject ids carry on across the cut or start again, because
    `corner-maze-analysis` and the file names on Box refer to them;
  - that the frozen `main_ryan` keeps working on whatever it is pointed at, because it
    opens `MazeControl.db` by name in its own folder.
  The repository holds only `schema.sql`. A real database is never committed.
  *Decided 2026-12-23 (Ryan): the cut is at the first CM rat.* The subjects before the
  first CM rat and their sessions go to the archive database. The CM rats, everything
  after them and all new sessions are the current database, the one the new program
  writes. Still to settle: the other points above, and first of all the ids. Proposed:
  the rows keep the ids they have in both databases, so that `corner-maze-analysis` and
  the file names on Box still match. Also to settle: on which side the subjects of other
  lab members and the test subjects fall when their dates lie after the first CM rat.
  The split is made on a copy and compared row by row with the original before anything
  on the rig changes.
  *Counted on the rig 2026-12-23 (read only, with Ryan's go-ahead).* The database has no
  schema version (`user_version` 0) and four tables: `subjects`, `session`, `trial` and
  `session_event`. Of 141 subjects, 42 were created before the first CM rat and 99 from
  it on: the 59 CM rats and 40 others (imaging subjects and other lab members'). Of 2847
  sessions, the 1202 before the first CM session all belong to the 42 earlier subjects.
  The 1645 from the first CM session on are 774 of CM rats (2023-05-27 to 2025-04-06),
  724 of the 40 other later subjects, and 147 of earlier subjects that were still running.
  So the cut is clean by subject and not by session id or date. By subject, the archive
  gets 42 subjects and 1349 sessions, the current database 99 subjects and 1498 sessions.
  Every session has a subject that exists.
  *Decided 2026-12-23 (Ryan): the cut goes by subject, at the earliest CM entry, and every
  subject added after it stays.* The archive holds the 42 earlier subjects with all their
  sessions, trials and session events, also those recorded after the first CM session.
  The current database holds the 99 subjects from the first CM rat on with theirs. Not
  yet confirmed by Ryan: that the ids stay as they are, and what the new schema drops.
- **T73 The start delay moves from the subject to the session type.** Asked by Ryan
  2026-12-23 (spoken, so the wording here is a summary). The delay belongs to the cue
  delay task: the cue is shown and then switched off, and the rat has to remember where
  it was before the trial starts. Ryan almost never uses it, and having to enter it for
  every subject is a nuisance. It should not be stored with the subject at all. It should
  come from the session type (in its name or its settings) and be stored with the
  session. Today in `main_2s2c_v2`: the `delay` column of `subjects` is copied to the
  Delay label by Add To Session, goes into `session_general_info['delay']`, and the
  session worker sleeps `int(start_delay)` seconds. An empty delay stops the worker in
  the first trial (T67). To settle before the change: which session types have a delay
  and how long each is; where the session stores it (the `session` table already has a
  `delay` column); and whether the `delay` column of `subjects` stays in the schema
  unused, because the rig's database has it. A session type with no delay must run with
  a delay of 0 and nothing to enter. This change replaces the fix of T67.
  *First part done 2026-12-23* (Ryan, spoken: leave the rest for later, take the delay out
  of the view, keep the column in the database, no check of the value). In
  `main_2s2c_v2` the `delay` column of the subjects table is hidden, Add To Session sets
  the Delay label to 0 without reading the subject, and nothing checks or fills the
  column. The database and its schema are unchanged. Every session therefore runs with a
  start delay of 0, the cue delay session types included, until the delay comes from the
  session type. The button check covers it: the column is hidden, a subject with an empty
  delay is added to a session and the session runs, and the database value stays empty.
- **T67 A subject added through the Add dialog has no start delay.** Found 2026-12-23 by
  the button test (T44), in `main_ryan` and `main_2s2c_v2` alike. `AddSubjectDialog` puts a
  delay of '0' in its data, but `SubjectsModel.add_subject` writes only the first six
  fields and the reward volume, so the `delay` column stays empty (the dialog carries the
  note `TODO: Add zero value to delay`). Add To Session then shows an empty delay, Start
  Session accepts it, and the session control worker stops in the first trial at
  `int(self.start_delay)` with a ValueError. The window stays in its running state, with
  the video still recording and no trial advancing. On the rig the delay has to be typed
  into the subjects table before the subject's first session. To do: write the delay in
  `add_subject`, and refuse to start a session whose delay is not a number. The button
  test asserts the empty delay as it is today, so it must change with the fix.
- **T66 Check the free space before a session starts. Done 2026-12-18.** `Start Session`
  in `main_2s2c_v2.py` first compares the free space of the data folder's drive with
  `min_free_gb` (local config, 50 GB by default, a little above the 95th percentile of a
  session's size). With too little, no session starts and a message names the space left
  and the space needed. The free space is logged at start-up. Test: `sim.storage_check`
  (a simulated drive with 1 GB free; `MAZE_CONTROL_SIM_FREE_GB`). Limits: the largest
  sessions (up to 113 GB) are bigger than the limit, and nothing watches the drive while a
  session records. A limit by session type, from its time limit and the video's size per
  minute, would close most of that gap. Added the same day: `data_mount` in the local
  config names the folder at which the data drive is mounted. When it is set, a session
  does not start and the upload does not run unless a drive is mounted there and the data
  folder is on it, so a drive that failed to mount cannot send a session to the system
  drive. On such a night the upload writes no report, because the reports folder is on
  the missing drive. Ryan plans a second internal SATA SSD for the data (2026-12-18).
  2026-12-22: the SSD is in (500 GB, ext4, mounted at `/mnt/maze-data` through fstab by
  UUID, 453 GB free), and the 5 TB WD Black is connected again (SMART passed, no bad
  sectors, 3.6 TB free). Ryan asked for the WD Black as a backup for a session the data
  drive cannot hold, with a warning to the user. Built the same day, not committed:
  `backup_data_dir` and `backup_data_mount` in the local config, and
  `storage.placement()`, which chooses the data folder whenever it can take the session
  and else the backup folder. `Start Session` then shows a warning that names the reason
  and the backup folder, and records there only after the user presses OK. With no usable
  backup the session is refused as before, and the message names both drives. At start-up
  the same finding goes to the log and the status bar. The nightly upload also uploads
  and removes sessions from the backup folder (report prefix `backup drive:`), and its
  report says when the backup drive was not connected. Tests: six start cases in
  `sim.storage_check`, a `backup` case in `sim.upload_check`. Not done: the rig's
  `local_config.json` is not changed. Caution for that step: the WD Black already holds
  `Maze Control Data/Session Data/LGT Data` with 32 older session folders, in the same
  layout the upload walks, so `backup_data_dir` must be a new, empty folder on that drive
  or the first nightly run would upload those sessions and delete them from the drive.
  The request as written:
- **T66 (as requested).** Asked for by Ryan, 2026-12-18, with
  the move to the internal drive (T4). When a session is started, read the free space on the
  drive that holds the data folder. Below the limit, do not start the session, and show a
  message that names the space left and the space needed. To settle: the limit. Measure the
  size of recorded sessions by type (the videos are nearly all of it) and take the largest
  with a margin. Also show the free space at start-up, and log it. Test with a simulated
  full drive.
- **T54 Logging on the Pi (after T49).** (The cue display script logs through `logging` to
  its output file since 2026-12-29, T78. The rest below is still to do.) Tracker and both cue
  display scripts: replace prints with logging to a daily file on the Pi, add the uncaught-error hooks, and forward each line
  over one more ZeroMQ port, so the control program writes it into the session and uptime
  logs (`maze.pi.*`). Each line carries the Pi's own time stamp. The frame loop must not wait
  on logging. Test the forwarding with the mock Pi.
- **T55 Status registers in the Arduino firmware (with T45).** First read the firmware
  (actuators, pumps, lights) to see which Modbus registers exist. Add status registers:
  commands received and rejected, last error code, restart count, time since power-up. The
  control program reads and logs them at session start, session end and after any failed
  command. No debug serial line over USB.
- **T56 Nightly upload of the day's data to Box.** Today the data reaches Box only when
  someone runs `rclone sync` by hand (the commands are in a note on the rig's desktop). Add
  a process on the rig that runs each night and uploads the day's session folders and the
  compressed uptime logs (`Maze Control Data/Uptime Logs`, T49). To settle first: the Box
  folders it writes to and whether the database goes too; copy and never delete on Box
  (`rclone copy`, not `sync`); skip a session that is still open; what it does when a data
  drive is not mounted (no longer applies once T4 moves all data to the internal drive); when
  a session's local copy is removed, since the internal drive would fill otherwise (only
  after a check that the copy on Box is complete). Decided 2026-12-18 (Ryan): no waiting
  period, the same nightly run deletes a file as soon as its upload has passed the check.
  Decided 2026-12-18 (Ryan): local copies are deleted, and every delete is checked first,
  file by file. The check compares hashes: Box keeps a SHA-1 of each stored file, so compute
  the local file's SHA-1, read Box's for the same path (`rclone check`, or `rclone lsjson
  --hash`), and delete only when the two are equal. A missing file, a different hash or a
  failed request to Box means the file stays and the run's log says so. A file left
  behind is checked again on the next night's run. Never delete a whole folder at once, and never the database;
  a log of each
  run with a check that every file arrived, and a visible warning in the control GUI when
  the last upload failed; started by a systemd timer or cron, outside the control program.
  The remote's name and Box paths stay out of the repository (ignored local configuration).
  Report, decided 2026-12-18 (Ryan): after every run, a report stays on the rig's screen
  until a user presses Ok, on good nights as well as bad ones. It lists the files
  uploaded, the files deleted, the files kept and why, the space freed and the free space
  left. The run writes the report to a file, so it survives a restart, and each night's
  report waits its turn if earlier ones are not yet acknowledged. Pressing Ok records who
  acknowledged it and when. The report is its own window on the rig's desktop, and the
  control program does not show it (Ryan, 2026-12-18). This replaces the warning in the
  control GUI named above. The control program therefore does not block a session on an
  unacknowledged report; the free-space check (T66) is what stops a session when uploads
  have failed for long enough to fill the drive.
  **Written 2026-12-18, not installed.** `mazecontrol/upload.py` (the run),
  `mazecontrol/upload_report.py` (the window), example timer and login files in
  `Ubuntu/upload/`, settings in the local config (`upload_remotes`: each folder of the data
  folder with its Box folder, so the session folders can stay in the folder the analysis
  reads). A folder changed in the last 60 minutes counts as open. Test: `sim.upload_check`,
  nine cases with a local folder in place of Box (complete, a file missing on Box, a file
  with other contents, rclone failing, an open session, a database, a folder with no Box
  folder, two runs at once, the window). Left to do: Ryan names the Box folders; install on
  the rig; one supervised run against Box with a copy of a real session, to confirm that
  Box returns SHA-1 hashes through this rclone (v1.63.0) and to time the upload of a 30 GB
  video; the database is not uploaded (it is not in the data folder).
- **T57 Security findings in the inherited code.** Since 2026-12-12 the lint runs bandit's
  rules (ruff's `S` group) on the code held to the standard, and that code passes.
  `main_2s2c_v2.py` and `mazecontrol/devices.py` are still exempt from lint; bandit
  reports 20 findings in them, to fix as each part is extracted:
  - 10 shell commands built from a string (`subprocess` with `shell=True`): the `ssh` and
    `scp` calls that start the tracker and the cue displays on the Pis and fetch
    `ntp_start_time.csv` (4 in the program, 6 in the device module). Replace with argument
    lists and no shell; a path or name with a space or quote breaks them today. With the
    device and video extractions.
  - 2 `os.system` calls in the sound set-up. With the sound extraction.
  - 8 database queries built by formatting values into the SQL text. Replace with query
    parameters. With the database extraction.
  Check when done: `uvx bandit -r Ubuntu/mazecontrol Ubuntu/main_2s2c_v2.py` reports
  nothing above low severity, and the two files leave the lint exemption.
- **T23 Show the video area when there's no feed.** `label_video_display` is an empty `QLabel`
  until frames arrive, so the area is invisible. Give it a fixed frame and border, and show
  "No connection" (or "Video not connected") until the first frame, and again when the stream
  closes or drops. (rig)
- **T46 Remove the legacy special cases from the session control thread.** Agreed 2026-12-09:
  the Imaging and "Diff LGT" session types, delays, conditional cue on/off, time-limit handling
  and dynamic probe triggers are not kept working through the refactor (see "Test scope").
  List every such branch in `WorkerSessionControlThread` and `connect_run_action_vector`
  (session-type name checks; a line-coverage run over the replays shows which never execute
  for manuscript types), take them out of the session-type menus first so no one can start a
  session that is no longer tested, then delete them, with the replays as the check that the
  manuscript types are unaffected. Exception (Ryan, 2026-12-16): `Fixed Cue On-Off Imaging`
  stays, and `sim.rat_batch` tests it. Do after T6, so the as-run tag still holds the old
  code. Each feature comes back as rows and columns of the action vector table.
  Plan (Ryan, 2027-01-01, revised the same day), which takes the subject's behavior out of
  the program. Not started. Decision: every session type that the Landmark Guided Task
  accepts stays in the program, including the Diff LGT, Rotating LGT and Imaging types. Only
  what the Landmark Guided Task does not use goes.
  - Facts, from reading `main_2s2c_v2.py` (8,704 lines): the Landmark branch of the session
    set-up accepts 57 session types plus `None`. The Path Integration branch accepts
    Exposure, Fixed, Fixed Switch 1, Fixed Switch N and `None`. The other two behaviors in
    the list start nothing. Rats have run 19 of the Landmark types since the first CM rat
    (the types of `checks/reference_runs.txt` without Fixed Cue On-Off Imaging). The other
    Landmark types stay untested by the reference set, as agreed on 2026-12-09.
  - What goes, about 200 lines: the Path Integration session builder (about 172 lines), the
    two rules for Fixed Switch 1 and Fixed Switch N in the session thread, the three-way
    choice of data folder, the "Enter behavior" check, and the behavior field of the Add
    Subject dialog. One nested pair builder that nothing calls
    (`generate_sg_pairs_retained_3`, 17 lines) can go with them.
  - Step 1: behavior leaves the subject table, the Session Control tab, the past-sessions
    table and the Add Subject dialog. Every subject is treated as "Landmark Guided Task",
    which is still written to the subjects and session tables, so the database columns stay
    filled and session data keeps going to `LGT Data`. The session type column gets the room
    (230 pixels in the subject table, 150 in the past-sessions table).
  - Step 2: the Add Subject dialog's list of session types (today Exposure, Fixed LGT,
    Rotating LGT 2, Rotating LGT 4, RDT Task, None) is brought up to date.
  - Step 3: delete the Path Integration code, one group per commit, with the quick checks
    after each.
  - Step 4: the simulation checks and the 64-session comparison run once at the end. The
    comparison must equal the stored reference with no remake. Any difference is a bug in the
    cleanup.
  - Unchanged: old rows in the database keep their behavior and type names, so a subject's
    history still displays. Delays, time limits and probe triggers are not part of this plan.
  - Not done under this plan: removing Landmark types that no rat has run since the first CM
    rat (about 3,100 lines of pair builders serve only those types). That removal needs a
    separate decision by Ryan.
  - Done 2027-01-01 (`c921a4f`), steps 1 and 3 in one commit. The program has one name,
    `BEHAVIOR = 'Landmark Guided Task'`, which it writes to the subjects and session tables.
    The behavior column of the subject table and of the past-sessions table is hidden, and
    the session type column has its width. On the Session Control tab the cue configuration
    and the session type start at the left, where behavior was. The Add Subject dialog has
    no behavior field. Deleted: the Path Integration branch of the session set-up (125
    lines), the rules for Fixed Switch 1 and Fixed Switch N (26 lines), their two checks at
    the session's start, the three-way choice of data folder and the "Enter behavior" check.
    `main_2s2c_v2.py` went from 4,823 to 4,614 lines. Checked on a scratch copy on the rig
    computer: smoke, session, button and storage checks pass for `main_2s2c_v2`, and smoke,
    session and button checks pass for `main_ryan`. The button check and the simulation
    helpers work with a program that has a behavior field (`main_ryan`) and with one that
    has none.
  - Open, step 2: the Add Subject list of session types. To decide by Ryan: which types the
    list offers. Today it offers two that the session set-up does not accept
    ('Rotating LGT 4', 'RDT Task') and 'None', which the dialog refuses (T70).
  - Open, step 4: the 16 simulation checks and the 64-session comparison.
- **T42 Device commands off the GUI thread, with the stagger made explicit.** Decision
  (Ryan, 2026-12-09): every networked device (the Modbus actuators, pumps and lights, the
  display Pis, the tracker Pi) is driven from its own thread or process, never from the GUI
  thread. Today, during a session, `connect_run_action_vector` sends the barrier commands in a
  plain loop on the GUI thread; the 250 ms `intermodbus_sleep_time` is only in
  `WorkerDeviceControlThread`, which the action-vector test button uses and the session path
  does not (the 250 ms in the SIL device log is the wait before the cue change). So the
  spacing between barriers in a session is whatever each serial write takes, and the GUI
  freezes for that long. Steps: (1) on the rig, measure the real spacing between barrier
  writes in a session, because that is the behaviour to reproduce or to change on purpose;
  (2) decide the intended spacing; (3) move the session path's device writes to a device
  worker with a command queue, one owner per serial bus; (4) give the simulated bus a write
  time so the SIL log shows the spacing. Do it together with T2. The SIL device log is the
  before/after check. (rig for step 1)
  **Step 2 decided (Ryan, 2026-12-25): 10 ms of rest after each barrier command**, in
  place of the 250 ms, wherever the new device code sends a barrier change. Measured with
  the rig checker (`Docs/rig_facts.md` section 1.7): all 16 barriers 48 ms apart, every
  command answered, no board reset. At 144 ms apart a barrier was deaf after its lowering,
  so every command of one change goes out before the first stroke ends. Each intersection
  has its own power supply. The session path already sends its barrier commands with no
  rest, so this changes the action-vector test button's worker and sets the rule for the
  device worker of step 3. **The test button's worker in `main_2s2c_v2.py` rests 10 ms since
  2026-12-25.** **Step 1 measured 2026-12-29** in a session on the real maze, with the bus's 10 ms
  silence in place and the commands still sent from the window's thread: 48 ms from one
  barrier command to the next (about 37 ms for the exchange, then the silence), the same in
  every change of 2 to 8 barriers. A change of 8 barriers held the window for 0.38 s. See
  `Docs/rig_facts.md` section 1.7.
  **Step 3 built 2026-12-29 for the Modbus devices.** `Bus.post` hands a command to the
  bus's own thread, which sends the posted commands in order. `main_2s2c_v2.py` posts every
  barrier, pump and light command, so the window no longer waits for the serial port, and
  it waits for the queue to empty when it closes. A failed command is logged and the ones
  after it still go out. Checks: `sim/post_check.py` posts 1 to 16 real barrier commands
  back to back under the frame-locked clock (it fails on a first version that stopped
  session time for good when 3 or more commands were queued), and `sim/bus_check.py`
  checks order, the thread and a failing command. All 15 simulation checks pass. Still
  open: the 64-session comparison and a new reference set (later steps now start up to
  0.15 s sooner after a barrier change, because the window no longer waits), a run on the
  real maze, and the cue displays and the tracker, whose commands still run on the
  window's thread with their 0.25 s waits.
  **Run on the real maze 2026-12-29** (Ryan at the rig, `d9e4788`, All UP, All DOWN, the
  lights and a short session with the RC car): 80 exchanges, all sent by the bus's thread,
  all answered on the first attempt, 48 ms apart as before. All DOWN (16 commands) went out
  in 0.72 s and the window stayed usable meanwhile. Nothing was left unsent at exit. Seen:
  (1) a pause of about 0.25 s in the window at each phase change, which is the wait before
  the cue command on the window's thread. (2) The cue command now leaves about 0.25 s after
  the barrier change is posted, whatever its size, so in a change of 7 or 8 barriers it
  goes out before the last barrier commands (sent up to 0.34 s after the first). Before
  T42 the cue followed the last barrier command by 0.25 s. **Decided
  (Ryan, 2026-12-29): the cue does not need to wait for the last barrier command.** Its
  time is counted from the phase change.
  **Cue displays moved the same day.** The queue and its thread are now
  `mazecontrol/posting.py` (`Poster`), used by the bus and by a second thread,
  `cue-displays`. The window posts every display command (cues, blank, white, grey, power,
  connect, exit) through `send_to_displays`, and the 0.25 s wait before a cue or after a
  light change is kept by that thread, so the window no longer pauses. At close the window
  waits up to 10 s for the displays' queue. The tracker needed no move: its start, stop
  and stream already run on the two video threads. Left on the window's thread: the 1 s
  wait after the sound stops when a session is closed.
  **Run on the real maze 2026-12-29** (`7d94940`, a short session with the RC car): all 6
  display commands were sent by the `cue-displays` thread, each answered by both Pis in 3
  to 5 ms, the cue about 0.25 s after its phase change as before. All 27 bus commands were
  answered on the first attempt. Ryan saw no pause at the phase changes. Nothing was left
  unsent at exit.
  **Compared with the reference set 2026-12-29** (`53503aa`, the 64 sessions, about 30
  minutes on six cores): all 64 passed their own checks. With times set aside, every
  session had the same trials, the same session events, the same scores in the database
  and the same commands in the same order to every device. Only timing changed, as
  intended: barrier and pump commands leave 0.15 to 0.25 s earlier in session time,
  because the session's next step no longer waits behind the 0.25 s of the cue displays.
  Lights, displays and sound shift by up to 0.9 s at the start and end of a session.
  Session events fall within 3 video frames of the reference, trial latency changes by
  0.25 s at most (median 0), and 56 sessions differ in length by up to 10 frames. No run
  is byte-equal to the earlier set, so **the reference set was remade from these runs**
  (Ryan's word, the same day) and `checks/reference_digest.json` rewritten. The earlier
  set is kept on the Linux machine under a dated name.
- **T18 `update_actuator_parameters` is broken and unused**: it indexes with `i` instead of
  `list_index` (pyflakes: undefined name), so it would raise if called; nothing calls it. Delete it
  or fix it with T2. **Deleted 2026-12-20** from `main_2s2c_v2.py`. `Actuator.update_parameters`
  in `mazecontrol/devices.py`, which it called, is now unused too. It is left for the rework
  of the device module, because as written it would overwrite register 5, the cycle count.
- **T24 Delete the unused `mutex = QMutex()`** (`main_ryan.py` L53, `main_2c2s.py` L52). Declared
  "to block variable access when multi-threading" and never locked. The one value the threads share,
  `WorkerSessionVideoThread.zone`, is a single reference written by the video worker and only read by
  the control worker; each access is atomic under the GIL, so nothing needs it.
  **Deleted 2026-12-20** from `main_2s2c_v2.py`, with its `QMutex` import. The two frozen
  programs keep theirs.
- **T25 Reset `WorkerSessionVideoThread.zone` at session start.** It is a class attribute
  (`main_ryan.py` L1259, written per frame at L1342), so until the tracker's first frame arrives,
  after the control program's 4 s wait, the worker's 7 s wait (L1309) and camera start-up, it still
  holds the previous session's last zone. Today only the "Place rat in starting arm" dialog (L8066)
  covers that window. Reset it to 0 in the worker's `__init__` (L1262), or have the control worker
  wait for the first frame; keep the attribute itself, since the P2a scripted rat drives sessions by
  setting it. (goldens)
- **T26 `WorkerSessionVideoThread.zone.copy()`** in the Exposure zone wait (`main_ryan.py` L888)
  works only because the tracker's value is a numpy scalar; a plain `int` there would raise. Wrap
  the read in `int(...)`, or let it go with P3a.
- **T27 [P3a] Zone entry as an event from the video worker.** The control worker polls the
  attribute every 10–100 ms in its zone loops. In the engine the video worker should raise the
  zone-entered event (a `Condition` notified per frame, or a Qt signal into the engine's queue), so
  the engine never polls and reacts within one frame.
  **Asked for by Ryan 2026-12-29, to follow T42**, in his words: the loop checks should not
  run on delays. A flag is released when a new frame comes in, and then the loop check runs.
  To settle in the design: the dwell times (a zone held for a set time becomes a count of
  frames, or stays a time measured between frames). A time-out on the wait, so a video
  stream that stops cannot hold the session (see T75). The reference set is remade,
  because events will be logged up to 100 ms earlier than today.
  **Built in `main_2s2c_v2.py` 2026-12-29.**
  - The 19 waits of `run_action_vector` go through one function, `zone_wait`. It waits on
    `frames.FrameSignal`, which the video worker publishes every frame to. The loops and
    their logic are as they were.
  - The dwell times stay times measured on the clock. They are now looked at once for each
    frame (33 ms at 30 frames per second), where the loops looked every 10 to 100 ms.
  - The wait ends after 0.1 s without a frame (`FRAME_WAIT_LIMIT`), so a stream that has
    stopped cannot hold the session. The end-session button and the end of the stream wake
    it at once.
  - Ryan's decision: one frame with the rat in a wrong well counts as an error. The time in
    the error zone is therefore 0 (it was 0.010 s, which with one look for each frame would
    have asked for two frames in a row). The 2 s out of the error zones before a well can
    count again is unchanged, and keeps a rat on the edge of a zone from being counted
    again and again.
  - An event row takes its frame, time stamp, position and zone from the frame the worker
    acted on (`FrameSignal.latest`), not from the window's copy. That removes the
    "event row one frame behind" quirk recorded under T47.
  - T25 and T26 went in with it: a session starts with zone 0, and the Exposure wait reads
    the zone as an `int`.
  - The fixed start waits of the video worker (7 s in a session, 3 s for the button) are
    gone as well: the worker waits until its frame socket has connected and the tracker
    has answered `Start`, and warns every 10 s while it has not.
  - In simulation: a thread that waits for a frame holds session time until it has reacted
    (`FrameSignal` with `sim.clock`), and the simulated tracker parks for a moment after
    each frame (`SETTLE` in `sim/pi.py`), so that the rat's next step is computed only after
    the session worker has reacted. Without that, the same session gave different results
    from run to run.
  - Not done: a session on the real maze with these changes.
- **T28 Pi tracker frame handoff** (`Raspberry-Pi/MotionTrack_ZeroMQ_picam2_mwb.py`; check the
  Pi's live copy against the repo first). Three processes pass frames through two `mp.Array`
  buffers with two integer flags (`img_lock`, `send_flag`): a single-slot, latest-frame mailbox, the
  right shape for a live tracker, but no lock is held across the handoff (the arrays' own locks are
  bypassed by `get_obj()`). When tracking plus packing exceed one frame period the next capture can
  overwrite the frame being read or the eleven metadata pixels before they are sent, and a processed
  frame whose flag is overwritten is never sent (CM000's 2e CSV shows 662 such one-frame losses in
  62,006 rows; the other four CSVs checked show none). Fixes: a double buffer with a slot index, or
  hold the array lock from the metadata stamp through the pack; a per-frame `mp.Event` instead of
  the two spin loops (L130–131, L182–183), which each burn a core on locked `.value` reads; remove
  the fork dependence before any Python upgrade on the Pi (`send_data_np` is defined only under the
  main guard but used in the child at L234 and L250, and `sys` is passed as a process argument at
  L327 and L333; Python 3.14 makes forkserver the Linux default, so both fail there); drop the two
  self-copies at L234 and L250 (`send_image` is already a view of `send_data`); fix `except err:` at
  L336. T7's pyflakes on `Raspberry-Pi/` catches the two undefined names. Any change here alters
  the data stream the workspace's tracking-data chapter describes (`08_tracking_data.md`, section 5),
  so record there which sessions ran the old tracker. (rig)
  **Installed 2026-12-28.** The Pi's live copy equalled the repo's (same MD5). The replacement
  is `Raspberry-Pi/motion_tracker.py`: one process with a capture thread and a tracking thread
  that pass each frame as a separate array, so nothing is shared that a capture can overwrite.
  The frames pass through a queue of four (Ryan: the record must keep every captured frame for
  post hoc analysis, so a late frame waits instead of being replaced; see T76); a frame dropped
  from a full queue is logged with its time stamp. No spinning loops, no dependence on fork.
  Same command line, ports, messages and frame layout, so no control program changes.
  How it was checked:
  - `Raspberry-Pi/tracker_check.py`, on any computer: the zone at all 57,600 positions and the
    tracking data for 600 pictures equal the old script's; a full queue drops the oldest frame
    and logs it; with a stand-in camera whose frames come in bursts no captured frame is missing
    and none carries another's data (the old script fails that part).
  - Recorded sessions (the saved video is lossless and each frame still carries the Pi's data
    pixels): 4,500 frames from CM063 1e (2025-03-12) and CM029 1e (2023-08-14), turned back to
    the camera's orientation and reduced to 240 px. The new and the old tracking code gave the
    same position on every frame. Against the position the Pi reported that day, at threshold
    200: a median of 1.0 to 1.4 units apart, the same zone on 95 to 99% of frames. It cannot be
    exact, because the Pi tracked the camera's own 240 px stream with a background learned from
    earlier frames.
  - On the Pi with the real camera (30 fps, nothing moving): 190 s, 5,708 frames captured and
    tracked, none dropped, never more than one waiting, no capture interval over 40 ms, about
    half of one core. The old script the same way for 60 s: two capture intervals over 50 ms,
    one frame lost, a first frame with unset data pixels, two cores at 100% (its waiting loops).
  - On the Pi with a 50 s clip of CM063 1e replayed at 30 fps by a stand-in for the camera,
    45 s through each tracker: the new one sent 1,350 frames, none dropped or late, 99.1% in
    the recorded zone, about 40% of one core; the old one none lost, 99.4%, two full cores.
  - From the rig's own `main_ryan` (Ryan, video opened for a minute): 1,923 frames captured and
    tracked, none dropped, Start and Stop answered.
  Two weaknesses found on review and fixed the same evening: the tracker waited without limit
  for the camera, so with a stalled camera 'Stop' got no answer (now it waits a second, logs
  the stall and goes on answering); and the time stamps came from the time of day, which
  jumps when the Pi's clock is corrected (now the monotonic clock). `tracker_check.py` stops
  its stand-in camera to check the first. Run again on the Pi with the real camera: 30 s,
  991 frames, none dropped.
  On the Pi `~/Code/MotionTrack_ZeroMQ_picam2_mwb.py` is now `motion_tracker.py`, and the script
  that ran until then is beside it as `MotionTrack_ZeroMQ_picam2_mwb_old_2026-12-28.py`; to go
  back, copy that file over the live name. The date is in the context package
  (`08_tracking_data.md`, section 5). Still to do: read the tracker's log after the first real
  session; and decide the repo's file names (the source is `Raspberry-Pi/motion_tracker.py`,
  while the file with the old name is still the old script, which `tracker_check.py`,
  `sim/pi_zones.py` and the context package's `check_context.py` read).
- **T75 Heartbeat from the host to the Pis.** Asked by Ryan 2026-12-28, so that the tracker and
  the two cue displays know when the Ubuntu machine or the network is down. Today none of them can
  tell: the display scripts block in `server.recv_string()` with no timeout, so the last cue stays
  up, and the tracker keeps capturing and publishing until it receives 'Stop'. Proposed: the host
  publishes a small heartbeat at a fixed interval on its own ZeroMQ PUB socket, from a thread that
  slow work cannot block, and each Pi polls for it with a timeout and counts the misses. Decided
  (Ryan, 2026-12-28): when the heartbeat stops, the tracker stops capturing and sending the video
  stream, and the cue displays keep showing the current cue. Still to decide: the interval and
  number of misses; what happens on the host's return; and whether the cue displays also send
  one, so the host notices a dead display.
  The other direction, for the tracker (Ryan, 2026-12-28: this belongs with the heartbeat): the
  host must notice when the tracker's frames stop. Today the video workers wait on the socket
  with no timeout, so a silent Pi leaves the session waiting with the zone at its last value and
  nothing logged (`FrameWatch` only sees frames that arrive). The frame stream is the
  tracker's own heartbeat: the video worker waits a set time for a frame (about a second), then
  logs an error and warns the operator. Recovery is a restart of the tracker: kill its
  process on the Pi (a tracker that has stopped will not answer 'Stop'), launch it again and
  repeat the 'Start' exchange. The new tracker counts steps and time from zero, so the video
  worker sets the two offsets it already adds to every frame and never changes
  (`step_correct`, `timestamp_correct`, `main_2s2c_v2.py` L1357–1362): the step offset is the
  last step received, the time offset is the new start time minus the old one, both read from
  `ntp_start_time.csv`, so the first file is copied before the second launch overwrites it. Each
  row of the coordinate CSV gets a segment number that marks the gap, as the stitched sessions
  have in the analysis tables (`source_segment`). The first positions after a restart are
  unreliable until the background is learned again. Still to decide: whether the session pauses
  while this happens, and after how many restarts it ends. A late addition to the refactor
  (Ryan): T28 comes first. (rig)
- **T76 The video workers act on the newest frame and record them all.** Asked by Ryan
  2026-12-28, with T28's queue. `motion_tracker.py` sends every captured frame in order, so when
  the tracking has fallen behind, up to four frames arrive late and close together. Today the
  video workers (`main_2s2c_v2.py`, `WorkerSessionVideoThread` and `WorkerVideoThread`) take one
  frame per pass of their loop, so the zone the control worker reads can be a few frames old
  until the backlog clears. Change: on each pass read every frame waiting on the socket, write
  all of them to the video and the coordinate list in order, and take the zone and the picture
  shown from the newest. Not in `main_ryan.py` or `main_2c2s.py` (frozen); there a backlog only
  makes the zone late by the frames waiting. Goes with T27. (rig)
  **The two video workers made one, 2026-12-29** (Ryan asked whether two were needed). In
  `main_2s2c_v2.py`, `WorkerSessionVideoThread` and `WorkerVideoThread` are now the single
  class `WorkerVideoThread`: one receive loop, and recording (the video file, the
  coordinates, the signals to the window and the database) only when it is given a
  session. There is one zone, `WorkerVideoThread.zone`, read by the session worker and by
  the Test Action Vector worker. Behaviour kept, with the differences between the two uses
  marked in the code: 7 s start wait for a session and 3 s for the video button, the
  thread names `session-video` and `video`, and the order of the last steps. The window
  keeps its two names, `worker_trsv` and `worker_trv`. The 15 simulation checks pass. The
  64-session comparison with the reference set is still to run. So this item, T25, T27,
  T75, T77 and T80 are each built once, in this worker. Where older notes in this file
  name `WorkerSessionVideoThread`, read `WorkerVideoThread` with a session for
  `main_2s2c_v2.py`. `main_ryan.py` keeps the two classes.
- **T77 Save the tracker's log with each session.** Asked by Ryan 2026-12-28. The tracker's
  output already goes to a file on the Pi (`~/Code/Logs/ryan_camera_output_<date_time>.txt`,
  named by the video worker that launches it). `motion_tracker.py` writes there a warning with
  the time stamp of each frame it drops and, at the end, the frames captured, tracked and dropped and the most
  that waited at once. When the session ends, `WorkerSessionVideoThread` copies that file into
  the session's folder, next to `ntp_start_time.csv`, so that a session whose data look odd can
  be checked against what happened on the Pi, and all sessions can be scanned for dropped
  frames. Also empty `~/Code/Logs` on the Pi from time to time
  (135 KB of directory entries by 2026-12). `main_2s2c_v2.py` only. (rig)
  **The cue displays' logs too (asked by Ryan 2026-12-29).** `cue_display.py` logs one line
  for each command: the command, its answer and the milliseconds from arrival to the
  picture on the screen. The launcher on each display Pi writes that to
  `~/Python/ZMQ_output.txt`, which starts empty each time the script is launched. The
  script runs across sessions (the control program starts it once and leaves it running),
  so the copy at the end of a session takes the lines since the session began, from both
  Pis, into the session's folder. The three Pis' clocks are not set from one source: on
  2026-12-29 the two display Pis' clocks were about two minutes apart, so a display log
  line is matched to the session by the control program's own log of the same command, not
  by the Pi's time stamp alone.
- **T78 The 0.25 s wait before a cue display command.** Raised 2026-12-29 after the cue
   displays got their own thread (T42). **Left for later on purpose (Ryan, 2026-12-29):
   he will run one last set of behavior sessions on the code as built so far, because it
   is working well, so the task's timing stays as it is until those sessions are done.**
   The wait is fixed in the control program, before each cue command and after each light
   change. It is not ZeroMQ time: on the real maze both display Pis answered a command in
   3 to 5 ms. No note says why the wait was added. The display script answers at once,
   draws and flips the screen, and then idles until 200 ms have passed since its last loop
   (`clock.tick(5)`), so a second display command within 200 ms of the first waits for that
   loop. Steps: (1) make the wait one named setting. (2) With the program closed, send
   display commands 0, 50, 100 and 250 ms apart and time each reply. (3) Short sessions
   with the wait at 0 and at 0.05 s, Ryan watching the cue against the barriers. A phone's
   slow-motion video of a screen and a barrier is enough to compare, and an exact time on
   the screen needs a camera or a light sensor. The manuscript's rats were run with the
   cue about 0.25 s after the barrier commands start, so a shorter wait is a deliberate
   change to the task's timing: Ryan's decision, to be dated here. (rig)
   **Steps 1 and 2 done 2026-12-29** (Ryan's go-ahead the same evening, from outside the
   lab). Step 1: the wait is `CUE_WAIT` in `main_2s2c_v2.py`, still 0.25 s, and the wait
   after a room-light or dim-light button is `LIGHTS_DISPLAY_WAIT`. Step 2, measured
   (`Docs/rig_facts.md` 4.1): a display Pi takes one command every 200 ms. After 200 ms or
   more of quiet a command is answered in about 5 ms. Sent sooner, it is held until the
   loop comes round (answers at 100, 150 and 200 ms for pauses of 100, 50 and 0 ms). So a
   wait of 0 costs nothing when the displays have been quiet for 200 ms, and gains nothing
   when another display command went out just before. A shorter loop on the Pis
   (`clock.tick(5)` in the display script) would remove that limit and is a change to the
   Pi's script. Step 3, the sessions Ryan watches, is left.
   **The display script replaced 2026-12-29** (asked by Ryan the same evening, after he
   said that a shift of a fraction of a second in when a cue appears does not matter for
   the behavior). `Raspberry-Pi/cue_display.py` is one script for both Pis, written to the
   coding standard, with the port and the two cue commands in `display.json`
   (`display_A.json`, `display_B.json`). It has no loop timer, so a command is taken when
   it arrives. It answers after the picture is on the screen, and it answers every command,
   also one it does not know. It logs each command with the time it took.
   `Raspberry-Pi/cue_display_check.py` checks it: the picture after each command equal,
   pixel for pixel, to the old scripts' for both Pis; the settings file; every command
   answered; the program started, driven over its socket and ended. The check passed on the
   Mac and on both Pis (Python 3.7, pygame 1.9). Installed on both Pis as
   `~/Python/StimulusDisplayRaspiZeroMQ.py` with `display.json` beside it. The file it
   replaced is `StimulusDisplayRaspiZeroMQ.py.20261229` in the same folder, and to go back
   is to copy that file over the new one. Measured after the change (`Docs/rig_facts.md`
   4.2): both Pis answer in about 11 ms at every spacing, the picture already drawn. Not
   done: a session on the maze with the new script (the control program has only been
   through the timing test's start, commands and exit).
   **`CUE_WAIT` set to 0, Ryan's decision of 2026-12-29** ("there's no reason there should
   be a delay on the send. It should just send"). A session now sends the cue command at
   the phase change, with the first barrier command, and the picture is on the screen about
   10 ms later. In `main_2s2c_v2.py` only. `main_ryan.py` keeps its 0.25 s. The room-light
   and dim-light buttons keep `LIGHTS_DISPLAY_WAIT` (0.25 s), which is not part of a
   session. This is a change to the task's timing on purpose: the stored reference set
   (64 sessions) was made with 0.25 s, so a comparison with it will differ in the time of
   every cue command until the set is remade. Still to do: one short session on the maze,
   Ryan watching the cue against the barriers, before his behavior sessions.

- **T79 Run Virtual button.** Asked by Ryan 2026-12-29, so that the person who designs a
   session type can watch it run. The headless checks test the data, and this is for the
   eye. **Set aside the same day (Ryan). What happened is kept here for the next attempt.**
   - First build (commits `bdb90df` and `da74d30`, reverted): a button on the Session
     Control tab asked for a speed, closed the window and started the program again in
     simulation (`mazecontrol/virtual.py`), with the walking rat and the window that draws
     the maze. Everything was written to a folder `virtual_run` next to the program, made
     new at each switch with a copy of the database and of the parameter files.
   - In simulation it worked: the button check passed, and a virtual session started with
     clicks offscreen ran 7 trials and 6 rewards with no frame missing.
   - From the desktop icon on the rig it failed. The program closed, `virtual_run` was made,
     and the restarted program ended within a second with status 1 and no message. The
     cause was not found. The same start works on the check copy without a screen, so it
     belongs to the launch from the desktop. One lead: once the simulation's print
     recorder (`sim/printed.py`) is installed, an error raised before the first whole
     line is printed can leave no text at all.
   - Ryan does not want the program to close and reopen. He wants virtual sessions inside
     the running program. That needs a switch at each hardware end while the program
     runs: the bus sending to a recorder in place of the serial port, the cue displays and
     the sound swapped for their stand-ins, the video taken from the simulated tracker
     without starting the tracker Pi, the simulated rat and the maze drawing started and
     closed with the mode, and the session files written to a `virtual_run` folder. It
     changes the device code that real sessions run through, so it needs a new comparison
     with the reference set, and it should not go onto the rig before his last behavior
     sessions are done unless he decides otherwise. Estimate: most of a day.
   - To decide before building: (1) Speed. Faster than real time works by replacing the
     program's clock when it starts, which cannot be done in a running program, so a
     virtual session there runs at real time. Asked for 10 times, the first build reached
     about 1.5 times on a busy machine. (2) The database. The open program writes to the
     real one, and a session raises its subject's session number. Either the rows of a
     virtual session are deleted when it ends, or virtual sessions are allowed only for
     subjects marked as test subjects.
   - The folder `virtual_run` that the failed try left in the rig's clone, with a copy of
     the database in it, was deleted the same day at Ryan's word. (rig)
- **T80 Save the session's data during the session.** Asked by Ryan 2026-12-29, on reading
  the session worker's `run` (`WorkerSessionControlThread`, `main_2s2c_v2.py`). The event
  rows and the trial rows are kept in two lists while the session runs. The two CSV files
  are written, and the scores sent to the database, only after the main control loop ends.
  If the program stops in the middle of a session (a crash, a power cut, the window
  killed), that session's events and trials are lost. The video worker has the same
  pattern for the coordinates file (step, time stamp, x, y, zone of every frame): it is
  written when the video worker ends. The video file itself is written frame by frame, and
  each frame carries those five values in its first pixels, so the coordinates can be
  read back from the video. The coordinates file is part of this item. To build: open
  both CSV files at the start of the session with their header, write each row when it is
  recorded, and flush the file after each row. The files at a clean end must be equal,
  byte for byte, to the files written today (the capture comparison checks that). To
  decide: what the database gets for a session that did not end (a row marked unfinished,
  or none), and whether the scores are also kept up to date in a small file beside the
  CSVs. A check stops a simulated session in the middle and reads the rows written so
  far. `main_2s2c_v2.py` only. Goes with the cleanup of `run` and `run_action_vector`.

- **T82 Backups of the Pis' SD cards, and a window that writes one onto a card (asked by Ryan
  2026-12-30).** The cards of the tracker and the two cue displays had no current backup.
  Built in `Ubuntu/pi_cards/`: `backup.py` copies each Pi's files and partition numbers over
  the network, `write_card.py` erases a card, writes a backup and compares the two, and
  `app.py` is the window for both, so no command has to be remembered. How to use it is in
  the README.
  *Choices.* Files and not a block image: a block image of a card in use can be inconsistent,
  and Display A's card is slightly smaller than Display B's, so an image of B would not fit
  A's. The new card keeps the old disk identifier, which the start-up files refer to. The
  Pi's swap file and `/tmp` are left out. The backup and the window refuse to work while a
  control program is open.
  *Checked 2026-12-30.* `sim.pi_cards_check` (backup and window, with stand-ins for the Pis
  and the card) and `checks/card_writer_check.sh` (a disk image written and compared in a
  container with the rig's Ubuntu version, and one changed byte found).
  *On the rig 2026-12-30.* The desktop icon `Pi Card Backup`, and the first backups of all
  three Pis on the data drive (12 GB together, 9.5 minutes, each read back in full).
  *Left.* A second copy on another drive or Box, and the proof: a spare card for each Pi,
  started in that Pi, with the tracker or display check run on it. No card has been written
  with a real reader yet.
- **T83 The start-and-goal pair builders in their own module, with the repeated parts shared
  (asked by Ryan, 2027-01-01).** `generate_start_goal_pairs` in `main_2s2c_v2.py` holds 37
  builders in 3,787 lines. Each builder writes out the same two parts again: the four-way
  block that turns the rat's cue and goal orientation into its base pairs, and a shuffle loop
  with its own copy of the checks for repeated starts, routes and goals. The builders use only
  the seed, their arguments and Python's `random`, and nothing of the window. Model: the
  cleanup already done in `corner-maze-rl` (`trial_sequence_gen.py` and
  `trial_sequence_validation.py`). The code here is derived from the rig's own builders and
  not copied from there, because it must draw its random numbers in the same order, so that
  each seed still gives the same session.
  - Step 1: move the builders unchanged into `Ubuntu/mazecontrol/pairs.py`.
  - Check: the output of the builders as they were, recorded for every session type, all four
    orientations and many seeds, is kept as a digest. A check compares the module with the
    digest. It covers the Diff LGT and Imaging types, which the reference sessions do not.
  - Step 2: share the repeat checks and the shuffle loops, one family per commit.
  - Step 3: replace the orientation blocks with tables.
  - Step 4: the simulation checks and the 64-session comparison, which must equal the stored
    reference with no remake. Open.
  - Done 2027-01-01, steps 1 to 3, in four commits (`65e88ff`, `e1e4b89`, `cdbd29a`,
    `0ab70e1`). `generate_start_goal_pairs` in `main_2s2c_v2.py` is one line that calls
    `pairs.generate`. The module has 868 lines (3,912 when it was moved). It holds the
    orientation tables, one counter of runs (`_runs`), one spacing rule with three gap tables
    (`_crowded`), one shuffle-until-valid loop (`_first_passing`), and one function per
    builder. `generate` is only the choice by session type. The module passes ruff and mypy.
  - How it was checked. `sim.pairs_check` compares a hash of the pairs of every session type,
    four orientations and 12 seeds with `sim/assets/pairs_digest.json`, which was recorded
    from the builders before the move (268 cases, the same under Python 3.11 and 3.12). It
    runs in `checks/rig_check.sh`. A scratch comparison against a copy of the old builders
    also compared the log lines: no difference in 56,400 calls for the Fixed, Dark and Rotate
    types, 11,400 for the Diff LGT types and 19,200 for the Rotating LGT types. Smoke,
    session, button and storage checks pass on a scratch copy on the rig computer.
  - Every quirk of the old loops is kept, because each one changes which shuffle is accepted
    and so changes the session a seed gives. Examples: a failed count that carries into the
    next try, a shuffle that is made and thrown away after a spacing failure (Diff LGT 2b and
    3b), and three different spacing rules among the Diff LGT types.
  - Deleted: the five 'retained' builders, which nothing called.
  - Found and not changed (each needs a decision by Ryan, because a fix changes the pairs a
    seed gives):
    - `fixed_cue_2a` with 32 trained trials ('Fixed No Cue Detour Imaging', 'Fixed Cue 2a
      Imaging', 'Fixed Cue On 2a Imaging') allows no run of three equal starts, so for most
      seeds it needs more than 60,000 random draws and the session set-up can hang for
      seconds or longer.
    - 'Diff LGT Cue Delay 1b' needs tens of thousands of draws for most seeds. 'Diff LGT Cue
      Delay', 'Rotate Detour' and 'Rotate Detour Moving' are slow for some seeds.
    - 'Diff LGT 3a' with orientation N/SE uses the goal shift of N/NE in its trained blocks,
      where 2a and 2b use the shift of N/SE. It looks like a copying error.
    - 'Rotate Detour 1b Moving' with orientation N/NE holds one route twice in its trained
      decks, where the other orientations hold two routes.
    - The type 'predetour' raises a TypeError (the goal is passed under a name the builder
      does not have). A session type that `generate` does not know raises an
      UnboundLocalError. An orientation outside the four now raises a KeyError.
- **T84 A session data file in the session's folder (asked by Ryan, 2027-01-01).** Until now
  the seed was saved only in the `session` table of `MazeControl.db`. The session's two CSV
  files hold no seed, session type or cue configuration, so a session could not be rebuilt
  without the database. Built in `main_2s2c_v2.py` and `Ubuntu/mazecontrol/session_info.py`:
  - When a session starts, the program writes
    `<subject>_session_info_<session number>_<date>_<time>.json` into the session's folder,
    beside the session's log. It is written at the start, so it exists after an early end or
    a crash. A failure to write it is logged and does not stop the session.
  - Contents: a format number, the program's name, the git commit of the code, the start
    time, the session's settings (session id, subject, session number, date, time, behavior,
    session type, cue configuration, seed, reward volume, delay, the two cue indexes), the
    start-and-goal pairs, and the action vector table as planned (readable and raw, with
    the column names).
  - Not in the file: changes that a session type's rule makes to the table during the
    session. They follow from the trial outcomes, which are in the trial file.
  - A run started with Test Action Vector has no folder and writes no file.
  - Check: `sim.session_check` reads the file back and confirms that its seed, session type
    and cue configuration give its pairs again through `pairs.generate`.
  - `sim/capture.py` masks the four lines of the file that differ between runs of one
    condition (code version, start time, date, time).
  - Open: every captured session now holds one more file, so the 64-session comparison will
    report that file as new for each session. After the comparison shows no other
    difference, the reference set must be remade.
- **T85 The control program sends a barrier's ramp as a time and reads the barrier's state
  and place (asked by Ryan, 2027-01-01).** The barrier firmware on `MazeBus.h`
  (`Arduino/src/barrier/main.cpp`, version 4 on the bench board) differs from the firmware
  on the maze's boards in two ways that the control program has to follow. The design is in
  `Docs/firmware_common.md`, section 7, and the bench measurements are in
  `Docs/rig_facts.md`, section 3.3.
  - Register 3 is the ramp's whole time in ms and no longer the time at each PWM value. A
    ramp below 20 ms is refused with error 3, so a board with the new firmware refuses every
    stroke that still carries a step of 1 to 5. **No maze board may get version 3 or later
    before this item is done.**
  - To change: `Ubuntu/actuator_parameters.json` and its example file (a ramp time for each
    barrier in place of the step), `mazecontrol/modbus.py` (`move_up`, `move_down`, the
    `deceleration_step` argument), `MazeControl_ZMQ.py` if it is still in use,
    `mazecontrol/rig_tests.py` (`DECEL_STEP_MS = 1` and the stroke's expected time) and the
    simulated bus `sim/bus.py` (the stroke's time).
  - A stroke lasts at most middle + ramp + end. With the current sensing on it ends earlier,
    at the fall of the current, so the program must not wait a fixed time.
  - To add, as the barrier part of T62 (read the state after a command, one action at a
    time): after a raise or a lowering the program polls the board until the stroke has
    ended. T62 says "wait the expected completion time, read the state". For a barrier with
    the sensing on, the expected time is only the longest time, so the program polls instead.
    Register 20 is the state (1 raising, 2 lowering, 0 idle, 100 fault). Register 17 is the
    place (0 not known, 1 up and 2 down shown by the fall of the current, 3 up and 4
    down by the stroke's time only). Registers 8 to 20 can be read in one request.
  - To decide: what the program does when a stroke ends with the place not confirmed (3 or
    4), with a fault, or with the place not known after a board restart.
  - Each barrier's times have to be tuned on the maze with its barrier mounted. The bench
    values were taken with no barrier on the rod. The steps are in `Arduino/README.md`,
    "How a barrier's stroke is set and calibrated".
  - The maze's boards also need the current sensing circuit for the place to be confirmed.
    Without it a board reports 3 or 4.
  - Calibration in two parts (Ryan, 2027-01-01). No stroke of either part may reach an end
    at full power, because that can jam the barrier:
    - A barrier setup window in the control program, for the first calibration of a
      barrier and for a recalibration by hand. It runs the method of the `calibrate`
      command of `Arduino/bench/bench.py`: a first round trip with a short middle time and
      a long end time, so that the rod crawls to each end, then round trips with the
      middle times worked out from each stroke's time. It writes each barrier's values to
      `actuator_parameters.json`.
    - An automatic calibration whenever the system is started for behavior, in the morning
      or later in the day. It starts from the values of the last day, runs each barrier up
      and down, and corrects each middle time from how long the stroke spent in the end
      time before the current fell. A motor that has become slower spends longer there.
    - The target is an arrival 200 ms after the ramp with the motor as it is at start-up
      (Ryan, 2027-01-01). It is to be looked at again after a full run on the maze, from
      the stroke times of whole sessions (Ryan, 2027-01-01).
    - To settle: the barriers one after the other or several at once (the 12 V supply),
      what happens to a barrier whose calibration fails, and whether the middle times are
      also corrected from the strokes of a session.
  - The calibration's values go into the session data file of T84 (Ryan, 2027-01-01): each
    barrier's travel times, its stroke values and the fall value, so that a change of the
    travel time over weeks can be seen. Each stroke's own time (register 7) could be logged
    in the session too.
  - Related items, read on 2027-01-01: T60 (the firmware itself, now written for the
    barrier), T62 (above), T55 (the status registers 20 to 37 of `MazeBus.h`, which the
    program is to read and log), T63 (the designer's warning takes a barrier's longest
    stroke from `actuator_parameters.json`, so it must use middle + ramp + end) and T11
    (covered by T60). No earlier item covers the ramp as a time or the place register.
- **T81 The session-type checks of the main loop as named functions (done in v2
  2026-12-30).** The seven checks at the top of the session worker's main loop, about 260
  lines, are `session_type_rules` and one function for each rule: `rule_random_goal_once`
  (Fixed Switch 1), `rule_random_goal_repeated` (Fixed Switch N),
  `rule_opposite_goal_at_trial` (Fixed Cue Switch, Dark Reverse, Fixed Cue Switch Twist),
  `rule_cue_off` (Fixed Cue On-Off Imaging), `rule_reversal_first` and
  `rule_reversal_second` (the four reversal types), `rule_rotate_goals` (Diff LGT Switch,
  Rotate Reverse and its Imaging type). The corner table and the loop that rewrites the
  remaining steps exist once (`GOALS`, `OPPOSITE`, `set_goal`). What the rules keep between
  steps is one object, `rule`.
  - Proof: the 64 reference sessions on the commit before and on the commit with the
    cleanup gave equal captures in 64 of 64.
  - Left: the detour check that runs after a step is still written out in the loop.
  - The comparison itself had to be made repeatable first, because since the cue wait of 0
    and the frame-driven loops several things happened at one instant in an order that
    chance decided. In `sim/` only: the device log's lines of one instant are put in a
    fixed order by sender (`capture._sender`). The harness starts a session only after the
    program's start-up commands are out (`rat_session`). The simulated tracker parks after
    each frame until the reaction to it has finished (`pi.SETTLE`). A line that another
    thread writes at the instant the session log opens is left out of the capture.
  - The reference set was remade on 2026-12-30 for the frame-driven loops. Against the
    set before: the same 2272 trials, 982 errors and 1443 perfect trials, in every
    session. The mean trial time went from 13.738 s to 13.782 s.


## Done

- **T3 [P0] The rig's newer `main_ryan` code.** 2026-12-16: the rig's live file (last edited
  2026-11-03) was compared with the repo's first version, which differs in 44 lines. Decisions
  (Ryan):
  - `Fixed Cue On-Off Imaging` goes into `main_2s2c_v2.py`: 80 trials in the Fixed Cue 1 order,
    cue on through the ITI, and from trial 16 on the cue goes off for good once 7 of the last 8
    trials were perfect. `main_ryan.py` stays frozen without it.
  - `Rotate Train` stays at 4 blocks (32 trials). The rig's live file has 10 (80 trials), which
    belongs to the reversal; `Rotate Reverse` has it in every version. No recorded session has
    more than 32 trials. The rig's older folder still has the 10.
  - The data drive is T4. Not merged: a 180 s per trial time limit for `Rotate Train Imaging`.
  Checked with the walking rat (`sim/rat_session.py` works out the criterion from what the rat
  did, and checks every cue command against it): 20 sessions, 4 pairings x 5 rats, all pass;
  the cue goes off after trial 16 or 19, and never for the rat that misses the criterion.
  The 62 reference sessions are unchanged: 61 equal the stored captures. The other one equals
  two separate clean captures of the same session, so it was the stored copy that had slipped
  (T52).

- **T34 [P2a] SIL: frame-locked clock.** `MAZE_CONTROL_SIM_CLOCK=frame` (`sim/clock.py`,
  `FrameTime`): `time.sleep` parks the calling thread with its wake time, and a scheduler thread
  moves session time to the earliest wake time once every thread it woke is parked again and
  the GUI thread has handled what was queued for it. The mock Pi is now two threads: one answers
  `Start`/`Stop`, the other sleeps on the program's clock until each frame is due, sends it and
  holds session time until the session video worker has taken it. A replay also holds the
  stream at the recorded start frame until the control worker is running. Threads that end
  without sleeping again are dropped after 50 ms of real time without clock activity. Session
  1598 on the rig copy, 2026-12-09: all 63 events equal the recording (timestamps within one
  frame), in 177 s against 11 minutes in real time; two runs gave the same 326 device commands
  in the same order at identical session times, and the same order as the real-time replay;
  with `OMP_NUM_THREADS=1` it takes 195 s on one core instead of eight. The scaled clock stays
  for watching a run at 2×.
  Later the same day: the stream start takes no session time (`hold`/`release`), session time
  waits for threads the program has just started (`QThread.start` is wrapped in SIL mode), and
  each replay saves its device log (`replay_device_log.jsonl`); five runs of session 1598 then
  gave byte-identical logs. Before these two fixes the session start could land 4 s apart
  between runs, and comparing runs through printed output was unreliable because prints from
  two threads share lines.

- **T40 [P2b] SIL: replay of one recorded session, checked against the recording.**
  `sim/make_case.py` builds a case from a session's raw folder and the processed tables
  (settings, seed, the recovered session-start time, the per-frame CSV and the recorded events);
  `sim/replay.py` sets the session up from it, replays the frames through the mock Pi, confirms
  "Place rat" when the stream reaches the recorded start time, and compares the run's
  `session_event` rows with the recorded ones. `sim/clock.py` adds a scaled clock
  (`MAZE_CONTROL_SIM_SPEED`). Session 1598 (CM016, `Fixed Cue Rotate`, N/SE, 16 trials, about
  11 minutes) on the rig copy, 2026-12-09: in real time all 63 events equal the recording
  (action vector, type, zone, start arm, goal, cue), 55 timestamps identical and the other 8
  one frame off (±35 ms); at 2× the same; at 4× one event's zone differs; at 10× and 20× the
  run diverges (see T34). The session start was confirmed one frame after the recovered time.
  Case data stays outside the repository.

- **T38 [P2a] SIL: mock Pi stream and seed stand-in.** `sim/pi.py` stands in for the tracker Pi
  on 127.0.0.1 (ports 5101/5102): it answers `Start`/`Stop` and publishes blank 480 × 480 × 3
  frames, packed like the Pi's, that carry step, timestamp, x, y and zone in pixels
  `[0..10, 0, 0]`. The source is the hand-driven subject (default) or a recorded coordinate CSV
  (`RecordedSource`, with a speed factor). The real `WorkerSessionVideoThread` and
  `WorkerVideoThread` now run unchanged in SIL mode, with only their `ssh` and `scp` calls
  skipped, so T30's stand-in worker classes are removed. `sim.seed` makes `add_seed` return a
  given seed, so a session's trial order can be repeated. Checked on the rig copy 2026-12-09:
  smoke check; `sim.stream_check` (5,348 of 5,348 frames equal the CSV, 178 s played in 18 s);
  `sim.session_check` twice with seed 1 (two trials each, the 49 device commands identical in
  both runs). Found on the way: without a fixed seed the check's trial order changed per run.

- **T30 [P2a] SIL: session video worker and a hand-driven subject.** (The stand-in worker
  described here was replaced by the mock Pi stream in T38; the zone window and the scratch
  session folder remain.) A stand-in for
  `WorkerSessionVideoThread` (`sim/tracker.py`: same signals, writes the `zone` class attribute
  each frame and the coordinate CSV at the end; no 7 s camera wait and no video file) and a
  "Simulated subject" window of zone buttons laid out as in the video frame (`sim/panel.py`). In
  SIL mode the session folder goes under `sim_run/Session Data`. Checked headless on the rig copy
  2026-12-09 (`python -m sim.session_check`): two complete Fixed Cue 1 trials with the real
  session control worker, 31 actuator and 2 pump commands, 9 `session_event` rows in the scratch
  database and the three CSV files. Not yet tried by hand on the rig's screen. The "Place rat in
  starting arm" and pause dialogs block the zone window while they are open (they are
  application-modal), so press Ok first and then click zones.

- **T29 [P2a] SIL: simulated launch.** `MAZE_CONTROL_SIM=1` starts `main_ryan.py` with no rig
  hardware (`Ubuntu/sim/`): `minimalmodbus.Instrument` is replaced by a recorder (the real
  `Actuator`, `SyringePump` and `RoomLights` classes still run), the cue displays and the white
  noise by recording stand-ins, the video-only worker by a simulated tracker. The program works
  in the self-ignoring scratch folder `Ubuntu/sim_run` (database built from `schema.sql`, copies
  of the `*.example.json` files, `device_log.jsonl`), and never opens the real database or
  `local_config.json`; the window title says SIMULATION. Checked headless on the rig 2026-12-09
  from a separate copy, `~/maze-control-sil` (`python -m sim.smoke`: 13 commands recorded; with
  the flag unset the module still uses the real `Instrument`).

- **T13 Light board (ID 21) confirmed** as the same generic Nano clone (LAFVIN Nano V3.0, ATmega328P) as the actuator and pump nodes, so all three sketches compile for `arduino:avr:nano` (T7).

- **T20 Pi connections without a passphrase.** The rig logs in automatically, so the GNOME keyring never unlocks and the `id_rsa` passphrase was asked after every restart. The rig now has `~/.ssh/maze_pis` (no passphrase), installed on the display Pis and the tracker with `from="<rig address>"`, and `~/.ssh/config` uses it for those three hosts (backup `config.bak-2026-11-13`). The display commands no longer force `-i ~/.ssh/id_rsa`. Checked with no agent: ssh to all three Pis and scp from the tracker work without a password. After the first restart the
  locked keyring still offered `id_rsa` (the `Host *` block added it to every host), so the
  `id_rsa` line now excludes the Pis and GitHub (backup `config.bak-2026-11-13b`).

- **T5 [P0] Runtime files out of git.** `actuator_parameters.json`, `syringe_pump_parameters_list_30ml.json` and `state_variables_ryan.json` are ignored, each with a tracked `.example.json` (calibration examples taken from the rig on 2026-11-13); `actuator_parameters.json` is no longer tracked and the unused `syringe_pump_parameters_milk_30ml.json` is deleted. The rig's clone uses the files copied from the old folder.

- **T19 [P0] Pi addresses in an ignored local config.** `Ubuntu/local_config.py` reads
  `Ubuntu/local_config.json` (ignored; `local_config.example.json` is tracked) for the tracking
  Pi (`raspberrypi-d`) and the two display Pis (`raspberrypi-a`, `raspberrypi-b`); startup stops
  if the file is missing. The rig's file is written; `raspberrypi-c` (.29) is unused and didn't
  answer a ping. The session data folder (T4) can go in the same file.
- **T1 Dead cue-light code and the LGTOM session type removed.** `CueLight` and `BoardLights`
  classes; the four cue-light nodes created at startup; the UV buttons and their slots; the
  cue-light checks in the device worker and the action-vector runner; the cue-light entry in the
  shared state list (barrier and cue states moved up one place). LGTOM, the only session type that
  turned the lights on (57 sessions, 2022-04-22 to 2022-05-09), is retired: removed from the
  dialog, its action vectors and its session branch. Checked: both files compile, no references
  left, pyflakes shows no new undefined names. Rig smoke test 2026-11-13: GUI launched from
  `~/maze-control`, both displays and the tracker connected, clean exit.
- **Database**: rig database copied into `~/maze-control/Ubuntu` (ignored by git); one path for
  the Qt and sqlite3 connections; startup stops if the file is missing; `Ubuntu/schema.sql` and
  the README's Database section. `eced3b0`
- **Plan**: `Docs/refactor_plan.md`. `bdaa6db`
- **Unused `npsocket` import** removed from `main_ryan.py`. `56b6a98`
- **Rig setup** (not in git): DNS fixed; deploy key and clone at `~/maze-control`; snapshot of the
  old folder on the rig and this Mac.
