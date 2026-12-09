# maze-control refactor to-do

The working list for [refactor_plan.md](refactor_plan.md). The plan is the map (phases, ground
rules, what depends on what); this file is the queue of concrete work. Both change as we go.

How to use it

- Work one item at a time from **Now**. When it's done, move it to **Done** with its commit.
- Anything new we run into goes into **Pool** first, with a line on what and where.
- Reprioritise by moving items between sections or reordering them. IDs stay fixed, so they can
  be referred to after a reorder; new items take the next free number.
- Tags: `[P0]`…`[P7]` the plan phase it belongs to; **(goldens)** don't do before P2b, because it
  changes session flow and needs the golden tests to show nothing else changed; **(rig)** needs
  checking on the real maze; **(protocol)** changes what the rat experiences, so it is a
  decision for future cohorts, not a fix.

## Now

The software-in-the-loop (SIL) harness comes first: it is the safe base for changing the control
side. It is built on the rig first (its Python environment already has every dependency), then
on the Mac.

1. **T31 [P2a] SIL: scripted subject.** A subject that walks real paths and runs one session
   type start to finish unattended (a Fixed Cue type; Exposure as the fallback). Going to the
   pending trigger zone is not enough (found in T30): a trial start (type 3) waits for the arm's
   end zone and then for the arm zone next to it (9→10, 3→7, 13→12, 19→15), and from the third
   action vector on the ITI (type 1, trigger zone 0) waits on zones near the reward and the next
   start arm (`run_action_vector`, "Condition 1"). `sim/session_check.py` has the two-trial
   version of this subject.
2. **T32 [P2a] SIL on the Mac.** Dedicated `~/venvs/maze-control` on Python 3.11 (the rig's
   version) from a tracked requirements file exported from `mazeControlpy11`; PyAudio needs
   PortAudio (`brew install portaudio`). The shared `ai-venv` lacks PyQt5, minimalmodbus,
   pyserial, PyAudio, msgpack and msgpack_numpy and stays as it is.
3. **T33 [P2a] SIL: headless run under pytest** (`QT_QPA_PLATFORM=offscreen`; `sim/smoke.py`
   becomes the first test; pytest is not in the rig's environment).
4. **T34 [P2a] SIL: virtual clock** for the 58 `time.time()` and 55 `time.sleep()` calls in
   `main_ryan.py`, so a session runs in seconds.
5. **T35 [P2b] Golden recordings** of `device_log.jsonl` per session type, then CI (T7).
6. **T2 Modbus bus and timing.** One bus object per serial port: lock (one transaction at a
   time), minimum gap between transactions, retry policy that reports a final failure (today
   `attempt <= self.tries` is always true) and reads that return their value. Named constants
   for registers and command codes; device classes take a bus and an ID; node IDs in one place.
   The 250 ms barrier stagger stays in `main_ryan.py` for now (T16). The SIL recorder replaces
   `minimalmodbus.Instrument`, below the classes T2 rewrites, so its register-level log should
   be unchanged by T2 apart from timing.

## Next

2. **T3 [P0] Sync the rig's newer `main_ryan` code** (`Fixed Cue On-Off Imaging`, `Rotate
   Train` at 10 pairs, other edits). The IP addresses are already done (T19); don't bring the
   rig's hard-coded addresses back in.
   The rig's copy still has the cue-light and LGTOM code removed in T1, so merge its changes into
   the repo's file rather than copying it over.
3. **T4 [P0] Session data folder into the local config** (rig: Seagate drive; repo: WD_BLACK).
4. **T6 [P0] Tag the as-run state** after T3, e.g. `as-run-2026-11-03`.
5. **T7 [P1] Lint and compile CI**: `py_compile` and pyflakes on the Python (`Ubuntu/` and `Raspberry-Pi/`); `arduino-cli compile`
   with warnings for `arduino:avr:nano`; GitHub Actions on every push.

## Pool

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
- **T15 Rig tidy-up at cutover**: PyCharm run config on `~/maze-control`; the live file is
  `main_ryan .py` (space in the name); archive the dated copies of `main_ryan` (leave other
  people's files alone); the rig's `~/.ssh/config` sets `User root` for every host.
- **T16 [P6] Retune or drop the 250 ms barrier stagger** after the firmware fix; keep it if the
  12 V rail needs it. (rig) (protocol)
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
- **T23 Show the video area when there's no feed.** `label_video_display` is an empty `QLabel`
  until frames arrive, so the area is invisible. Give it a fixed frame and border, and show
  "No connection" (or "Video not connected") until the first frame, and again when the stream
  closes or drops. (rig)
- **T18 `update_actuator_parameters` is broken and unused**: it indexes with `i` instead of
  `list_index` (pyflakes: undefined name), so it would raise if called; nothing calls it. Delete it
  or fix it with T2.
- **T24 Delete the unused `mutex = QMutex()`** (`main_ryan.py` L53, `main_2c2s.py` L52). Declared
  "to block variable access when multi-threading" and never locked. The one value the threads share,
  `WorkerSessionVideoThread.zone`, is a single reference written by the video worker and only read by
  the control worker; each access is atomic under the GIL, so nothing needs it.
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

## Done

- **T30 [P2a] SIL: session video worker and a hand-driven subject.** A stand-in for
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
