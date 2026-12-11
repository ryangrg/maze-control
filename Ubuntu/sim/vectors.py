"""The layout of an action vector, as the control program builds and reads it.

A session is a list of action vectors. Each is a list of numbers whose positions are fixed by
the program (main_ryan.py, WorkerSessionControlThread.run_action_vector). The harness reads
the same positions, so they are named once here.
"""

# Columns
TYPE = 0  # what kind of step the vector is (the constants below)
TRIGGER_ZONE = 1  # zone the rat must be in for the step to go on; 0 for none
PAUSE = 2  # seconds to wait after the step
DOORS = slice(3, 19)  # doors B1..B16: 1 raised, 0 lowered
CUES = slice(19, 23)  # cue monitors north, east, south, west: 1 lit
PUMPS = slice(23, 27)  # reward pumps NE, SE, SW, NW: 1 gives a reward

# Values of the TYPE column
PRESESSION = 0
ITI = 1  # between trials
PRETRIAL = 2  # the rat waits in the start arm
TRIAL_START = 3  # the start arm opens
TRIAL = 4  # the rat looks for the goal well; ends with the reward
EXPOSURE_REWARD = 5  # an Exposure session's step: a reward at any well but the last one
