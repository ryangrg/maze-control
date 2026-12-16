# Post-hoc Well-Visit Detection Spec

Goal: from per-frame trial coordinate logs, reproduce the live goal-zone entry sequence (`goal_zones_visited`) that [Ubuntu/main_2c2s.py](Ubuntu/main_2c2s.py) records during trials.

## Source file
`Ubuntu/main_2c2s.py` (8223 lines). All line refs below are in this file.

## Input data
Session event log. Header defined at L534:
`['act_idx', 'act_type', 'frame', 'time_stamp', 'zone', 'x_cord', 'y_cord', ...]`
- `zone` is already computed per frame — prefer it over recomputing from x/y.
- Scope analysis to rows where `act_type == 4` (trial). Each trial runs from an `act_type==4` start row until the reward zone exit (see L621 trigger).

## Trial-scoped state (per trial)
- `trigger_zone` = `action_vector[1]` for that trial row (the rewarded well, one of {1,5,17,21}).
- `error_zones = [1, 5, 17, 21]` with `trigger_zone` removed (L626-627).
- `goal_zones_visited = []` — append in temporal order.

## Detection rules (replicate L621-745)

### Error-well visit (L703-727)
Count a visit to an error zone when BOTH hold on entry:
- Continuously in that error zone for ≥ `pass_time_in_error_zone = 0.010 s` (L628).
- Time since the last registered error-well visit ≥ `pass_time_out_of_error_zone = 2 s` (L629). This debounce prevents re-counting while the animal lingers/re-enters the same well.

On register: `goal_zones_visited.append(zone)`; `error_count += 1`; reset "time out of error zone" clock (L719-722).

### Reward-well entry (L729-740, terminates trial)
- Continuously in `trigger_zone` for ≥ `pass_time_reward_zone = 0.250 s` (L575).
- On trigger: `goal_zones_visited.append(zone)` and trial ends (L737-740).

### Timing source
Use the log's `time_stamp` column for all elapsed-time comparisons — do not use wall clock. "Continuous" = consecutive frames with the same zone value; break on any frame whose zone differs.

## Optional: first/second turn L/R (L642-700)
Keyed on `trial_start_arm` ∈ {15, 12, 7, 10}. Example for arm 15:
- turn_1: zone 12 → R, zone 10 → L
- turn_2: zone 16 or 6 → R; zone 14 or 8 → L

Full table at L642-700. Only needed if reproducing `turn_1` / `turn_2` outputs in addition to well order.

## Optional: rebuild zone from (x, y)
If `zone` column is missing, invert `zone_cordinates(zone)` at L7199-7243.
- 240×240 grid, 21 zones.
- Zones 2-4, 6-16, 18-20 are axis-aligned rectangles: returns `[x1, y1], [x2, y2]` (inclusive).
- Corner zones 1, 5, 17, 21 are triangles: returns 3 vertices (two legs + hypotenuse).
- Goal wells = {1, 5, 17, 21}.

## Pseudocode

```python
PASS_IN_ERROR = 0.010
PASS_OUT_ERROR = 2.0
PASS_REWARD = 0.250
GOAL_WELLS = {1, 5, 17, 21}

def visits_for_trial(frames, trigger_zone):
    # frames: list of (time_stamp, zone) for one trial, in order
    error_zones = GOAL_WELLS - {trigger_zone}
    visited = []
    last_error_exit_ts = frames[0][0]   # "time_out_of_error_zone"
    in_error_registered = False          # debounce within a single stay
    run_start_ts = None
    run_zone = None

    for ts, z in frames:
        if z != run_zone:
            run_zone, run_start_ts = z, ts
            if z not in error_zones:
                in_error_registered = False
                last_error_exit_ts = ts  # clock resets when out of error zones

        dwell = ts - run_start_ts

        if z == trigger_zone and dwell >= PASS_REWARD:
            visited.append(z)
            return visited  # trial ends

        if z in error_zones and not in_error_registered:
            if dwell >= PASS_IN_ERROR and (ts - last_error_exit_ts) >= PASS_OUT_ERROR:
                visited.append(z)
                in_error_registered = True
                last_error_exit_ts = ts

    return visited  # trial ended without reward (timeout / aborted)
```

Note: the live code's `time_out_of_error_zone` updates only while *in* an error zone after registration (L710-713). The simplification above (reset on leaving error zones) matches intent — verify against a known trial before trusting it.

## Key line references
- Constants: L574-576, L628-629
- Trial loop: L621-745
- Error-visit debounce: L703-727
- Reward entry: L729-740
- Append points: L720, L738
- Zone geometry: L7199-7243
- Log header: L534
- Live zone source (for reference only): L1214 `WorkerSessionVideoThread.zone = image_frame[10, 0, 0]` — zone is encoded in the video frame by the Pi before logging.
