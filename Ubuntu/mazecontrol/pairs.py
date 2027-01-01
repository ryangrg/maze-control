"""The start-and-goal pairs of a session: which arm each trial starts in and where its goal is.

generate() returns the list of pairs for one session type, from the session's seed and the
subject's cue and goal orientation. The same seed always gives the same list.

The builders below were moved here unchanged from main_2s2c_v2.py (T83 in
Docs/refactor_todo.md). They are not yet held to the coding standard. sim/pairs_check.py
compares what they return with a digest recorded from the code as it was.
"""

import copy
import logging
import random
from collections.abc import Callable, Iterable, Sequence
from typing import TypeVar

log_gui = logging.getLogger('maze.gui')  # the logger these lines have always been written to

# A pair is (start arm, goal corner, route type). Arms and corners count clockwise:
# NE 0, SE 1, SW 2, NW 3. Route types: LL 0, RR 1, RL 2, LR 3.
Pair = tuple[int, int, int]
# A route as (start arm counted from the goal corner, route type).
Route = tuple[int, int]
# A pair that may carry a fourth item, the cue (on 1, off 0), as the cue-delay types do.
Trial = tuple[int, ...]
T = TypeVar('T', bound=tuple[int, ...])

# The two routes a subject is trained on, for each cue and goal orientation.
TRAINED: dict[str, tuple[Route, ...]] = {
    'N/NE': ((1, 1), (-1, 3)),
    'N/SE': ((0, 0), (2, 2)),
    'N/SW': ((-1, 3), (1, 1)),
    'N/NW': ((2, 2), (0, 0)),
}
TRAINED_TWIST: dict[str, tuple[Route, ...]] = {
    'N/NE': ((1, 1), (2, 2)),
    'N/SE': ((1, 1), (2, 2)),
    'N/SW': ((-1, 3), (0, 0)),
    'N/NW': ((-1, 3), (0, 0)),
}
# The route a subject first meets in a novel-route (detour) session.
NOVEL: dict[str, Route] = {'N/NE': (-2, 2), 'N/SE': (1, 1), 'N/SW': (0, 0), 'N/NW': (-1, 3)}
NOVEL_TWIST: dict[str, Route] = {'N/NE': (-1, 3), 'N/SE': (0, 0), 'N/SW': (1, 1), 'N/NW': (-2, 2)}
NOVEL_3A: dict[str, Route] = {'N/NE': (0, 0), 'N/SE': (-1, 3), 'N/SW': (2, 2), 'N/NW': (1, 1)}

# How far the goal of route 0 lies clockwise of the start arm, for each orientation, in
# the session types whose goal moves with the start.
ROUTE_SHIFT: dict[str, int] = {'N/NW': 0, 'N/NE': 1, 'N/SE': 2, 'N/SW': 3}
# The same for the trained blocks of Diff LGT 3a, where 'N/SE' has always had 1.
ROUTE_SHIFT_3A: dict[str, int] = {**ROUTE_SHIFT, 'N/SE': 1}
# The goal's shift for routes 0 to 3 of a discrimination block, for each orientation.
DISCRIMINATION_SHIFT: dict[str, tuple[int, ...]] = {
    'N/NW': (2, 0, 1, 3),
    'N/NE': (1, 3, 2, 0),
    'N/SE': (2, 0, 3, 1),
    'N/SW': (3, 1, 0, 2),
}

CLOSE = 16  # trials: two runs of three equal starts nearer than this are too close

# Which gaps between neighbouring runs of three are measured, by the number of runs (see
# _crowded()). The builders have always differed in this.
GAPS_ALL: dict[int, tuple[int, ...]] = {2: (0,), 3: (0, 1)}
GAPS_OF_THREE: dict[int, tuple[int, ...]] = {3: (0, 1)}  # two runs may lie anywhere
GAPS_LAST: dict[int, tuple[int, ...]] = {2: (0,), 3: (1,)}  # of three runs, only the last gap


def _pairs(goal: int, routes: tuple[Route, ...]) -> list[Pair]:
    """Return the pairs of the given routes to one goal corner."""
    return [((goal + step) % 4, goal, route) for step, route in routes]


def _shuffled(chunks: list[list[T]]) -> list[T]:
    """Shuffle each chunk in place, in order, and return them joined.

    A chunk that appears twice is shuffled twice, and keeps its order for the next call.
    """
    sg_pairs: list[T] = []
    for chunk in chunks:
        random.shuffle(chunk)
        sg_pairs += chunk
    return sg_pairs


def _runs(
    trials: Sequence[Trial], index: int, value: int | None = None, last: int | None = None
) -> tuple[int, list[int]]:
    """Count the runs of one equal item in a list of trials.

    Args:
        trials: The trials, in order.
        index: The item that is compared: start 0, goal 1, route 2, cue 3.
        value: Count only the runs of this value. None counts the runs of every value.
        last: A place at which three equal items after it count as one more run of three,
            as some builders have always counted the end of their list. None for the others.

    Returns:
        The number of places where four items in a row are equal, and the place of every
        run of three.
    """
    fourpeats = 0
    threepeats = []
    for i in range(len(trials) - 3):
        first, one, two, three = (trials[i + k][index] for k in range(4))
        if value is not None and first != value:
            continue
        if first == one == two == three:
            fourpeats += 1
        if first == one == two:
            threepeats.append(i)
        if i == last and one == two == three:
            threepeats.append(i)
    return fourpeats, threepeats


def _accepted(sg_pairs: list[Pair], limit: int, spaced: bool, last: int | None = None) -> tuple[bool, list[int]]:
    """Apply the rule for repeated starts to one shuffled list.

    Args:
        sg_pairs: The pairs, in trial order.
        limit: The most runs of three equal starts allowed. Four in a row are never allowed.
        spaced: Whether the runs of three must also lie CLOSE trials apart.
        last: See _runs().

    Returns:
        Whether the list passes, and the places of its runs of three.
    """
    fourpeats, threepeats = _runs(sg_pairs, 0, last=last)
    crowded = spaced and _crowded(threepeats, CLOSE, GAPS_ALL)
    passed = fourpeats == 0 and len(threepeats) <= limit and not crowded
    return passed, threepeats


def fixed_cue_1(list_size: int, ort: str, trained: dict[str, tuple[Route, ...]] = TRAINED) -> list[Pair]:
    """Build list_size blocks of eight trials on the two trained routes to one random goal."""
    index_size = list_size * 8
    log_gui.debug('%s', index_size)
    goal_loc = random.randint(0, 3)
    block = _pairs(goal_loc, trained[ort]) * 4
    fails = 0
    while True:
        sg_pairs = _shuffled([block] * list_size)
        passed, threepeats = _accepted(sg_pairs, limit=2, spaced=True, last=index_size - 4)
        if passed:
            break
        fails += 1
    log_gui.debug('fails:  %s', fails)
    log_gui.debug('Repeat loc:  %s', threepeats)
    return sg_pairs


def fixed_cue_2a(
    list_size: int,
    ort: str,
    trained_blocks: int = 8,
    trained: dict[str, tuple[Route, ...]] = TRAINED,
    novel: dict[str, Route] = NOVEL,
    log_each_try: bool = False,
) -> list[Pair]:
    """Build trained trials followed by blocks of six that are mostly the novel route.

    The first block of six starts with a novel-route trial. A later block that comes out in
    the same order as the six trials before it is left out of that try, as it always was.

    Args:
        list_size: One more than the number of blocks of six.
        ort: The subject's cue and goal orientation.
        trained_blocks: How many times the two trained routes open the session.
        trained: The trained routes for each orientation.
        novel: The novel route for each orientation.
        log_each_try: Whether each try writes a line to the log.
    """
    index_size = trained_blocks * 2 + (list_size - 1) * 6
    goal_loc = random.randint(0, 3)
    sg_pairs_trained = _pairs(goal_loc, trained[ort]) * trained_blocks
    sg_pairs_test = _pairs(goal_loc, trained[ort] + (novel[ort],) * 4)
    temp_item = sg_pairs_test[-1]
    fails = 0
    passed = False
    while not passed:
        if log_each_try:
            log_gui.debug('looping')
        repeated_block = False
        sg_pairs: list[Pair] = []
        for i in range(list_size):
            if i < 1:
                random.shuffle(sg_pairs_trained)
                sg_pairs += sg_pairs_trained
            elif i == 1:
                sg_pairs_test.remove(temp_item)
                random.shuffle(sg_pairs_test)
                sg_pairs += [temp_item, *sg_pairs_test]
                sg_pairs_test.append(temp_item)
            else:
                random.shuffle(sg_pairs_test)
                if sg_pairs[-6:] == sg_pairs_test:
                    repeated_block = True
                else:
                    sg_pairs += sg_pairs_test
        passed, threepeats = _accepted(sg_pairs, limit=0, spaced=False, last=index_size - 4)
        if not passed:
            fails += 1
        passed = passed and not repeated_block
    log_gui.debug('fails:  %s', fails)
    log_gui.debug('threepeat:  %s', len(threepeats))
    log_gui.debug('threepeat loc:  %s', threepeats)
    return sg_pairs


def _spaced_blocks(chunks: list[list[Pair]]) -> list[Pair]:
    """Shuffle the chunks until at most three spaced runs of three equal starts remain."""
    while True:
        sg_pairs = _shuffled(chunks)
        if _accepted(sg_pairs, limit=3, spaced=True)[0]:
            return sg_pairs


def fixed_cue_2b(list_size: int, ort: str) -> list[Pair]:
    """Build list_size blocks of twelve trials on the trained routes and the novel route."""
    goal_loc = random.randint(0, 3)
    block = _pairs(goal_loc, (*TRAINED[ort], NOVEL[ort])) * 4
    return _spaced_blocks([block] * list_size)


def fixed_cue_3(list_size: int) -> list[Pair]:
    """Build list_size blocks of sixteen trials from all four arms to one random goal."""
    goal_loc = random.randint(0, 3)
    block = [(start, goal_loc, (start - goal_loc) % 4) for start in range(4)] * 4
    return _spaced_blocks([block] * list_size)


def fixed_cue_3a(list_size: int, ort: str) -> list[Pair]:
    """Build two trained blocks of eight, then blocks of six that are mostly a detour."""
    goal_loc = random.randint(0, 3)
    warmup = _pairs(goal_loc, TRAINED[ort]) * 4
    detour = _pairs(goal_loc, TRAINED[ort] + (NOVEL_3A[ort],) * 4)
    return _spaced_blocks([warmup if i < 2 else detour for i in range(list_size)])


def differentiate_1(list_size: int, ort: str, twist: bool = False) -> list[tuple[int, int, int]]:
    """Build list_size blocks of eight trials, two from each arm, with a goal that moves.

    The third item of a pair says which of the two turns the trial is (0 or 1), not a route
    type. Four equal starts in a row, and four equal turns in a row, are broken up by
    swapping a trial with a random one until none is left.

    Args:
        list_size: The number of blocks of eight.
        ort: The subject's cue and goal orientation.
        twist: Whether the pairs are those of the Twist session types.
    """
    log_gui.debug('%s', ort)
    near = ort in ('N/NE', 'N/SW')
    log_gui.debug('NE or SW' if near else 'SE or NW')
    if twist and near:
        block = [((i + 1) % 4, i, 0) for i in range(4)] + [((i + 2) % 4, i, 1) for i in range(4)]
    elif twist:
        block = [((i - 1) % 4, i, 1) for i in range(4)] + [(i, i, 0) for i in range(4)]
    else:
        block = _two_turn_block(ort)
    sg_pairs = _shuffled([block] * list_size)
    size = list_size * 8
    passed = False
    while not passed:
        passed = True
        # The first trial of each run is read from the list as it was before this pass's swaps,
        # and the three after it from the list as it is now. Every seed depends on that.
        for i, first in enumerate(sg_pairs[:-3]):
            rest = sg_pairs[i + 1 : i + 4]
            if all(pair[0] == first[0] for pair in rest) or all(pair[2] == first[2] for pair in rest):
                if i < 2:
                    rand_idx = random.randint(i + 4, size - 1)
                elif i < size - 4:
                    rand_idx = random.choice([random.randint(0, i - 1), random.randint(i + 4, size - 1)])
                else:
                    rand_idx = random.randint(0, i - 1)
                sg_pairs[i], sg_pairs[rand_idx] = sg_pairs[rand_idx], sg_pairs[i]
                passed = False
    return sg_pairs


def _two_turn_block(ort: str, second: int = 1, cue: int | None = None) -> list[Trial]:
    """Return the block of eight trials, two from each arm, whose goal moves with the start.

    Args:
        ort: The subject's cue and goal orientation.
        second: The third item of the second four trials. The first four have 0.
        cue: A fourth item for every trial (cue on 1, off 0), or None for none.
    """
    tail = () if cue is None else (cue,)
    shifts = (1, -1) if ort in ('N/NE', 'N/SW') else (0, 2)
    return [
        (i, (i + shift) % 4, turn, *tail)
        for shift, turn in zip(shifts, (0, second))
        for i in range(4)
    ]


def _routes(shift: int, routes: Iterable[int], cue: int | None = None) -> list[Trial]:
    """Return one trial from each arm for each route, ordered by arm and then by route.

    Args:
        shift: How far the goal of route 0 lies clockwise of the start arm.
        routes: The route numbers. Route j has its goal j corners further on.
        cue: A fourth item for every trial (cue on 1, off 0), or None for none.
    """
    tail = () if cue is None else (cue,)
    return [(i, (j + i + shift) % 4, j, *tail) for i in range(4) for j in routes]


def _discrimination_block(ort: str) -> list[Trial]:
    """Return the 24 trials of a discrimination block: two routes once and two twice per arm."""
    return [
        (i % 4, (i + shift) % 4, route)
        for route, shift in enumerate(DISCRIMINATION_SHIFT[ort])
        for i in range(4 if route < 2 else 8)
    ]


def _crowded(threepeats: list[int], close: int, gaps: dict[int, tuple[int, ...]]) -> bool:
    """Say whether the runs of three in one list lie too close together.

    Args:
        threepeats: The places of the runs of three, in order.
        close: Two runs nearer than this many trials are too close.
        gaps: For a number of runs, which gaps between neighbours are measured (gap 0 lies
            between the first two runs). A number that is not a key is never too close.
    """
    return any(threepeats[g + 1] - threepeats[g] < close for g in gaps.get(len(threepeats), ()))


def _first_passing(
    draw: Callable[[], list[T]],
    limit: int,
    close: int,
    gaps: dict[int, tuple[int, ...]] = GAPS_ALL,
    cue: bool = False,
    redraw: bool = False,
) -> list[T]:
    """Draw lists until one passes the rule for repeated starts, goals and routes.

    Four equal items in a row are never allowed. Runs of three are limited in number and
    must be spaced, separately for the start, the goal and the route.

    Args:
        draw: Makes one shuffled list. It is called once for each try.
        limit: The most runs of three allowed for each item.
        close: See _crowded().
        gaps: See _crowded().
        cue: Whether the fourth item is held to the same rule, with cue-on and cue-off runs
            counted apart.
        redraw: Whether a list that fails only on spacing is followed by one more draw that
            is thrown away, as two builders have always done.
    """
    items = [(2, None), (1, None), (0, None)] + ([(3, 1), (3, 0)] if cue else [])
    while True:
        trials = draw()
        runs = [_runs(trials, index, value=value) for index, value in items]
        if any(fourpeats or len(threepeats) > limit for fourpeats, threepeats in runs):
            continue
        if not any(_crowded(threepeats, close, gaps) for _, threepeats in runs):
            return trials
        if redraw:
            draw()


def differentiate_2a(list_size: int, ort: str) -> list[Trial]:
    """Build two warm-up blocks of eight, then blocks of twelve with three routes per arm."""
    log_gui.debug('NE or SW' if ort in ('N/NE', 'N/SW') else 'SE or NW')
    warmup = _two_turn_block(ort)
    test = _routes(ROUTE_SHIFT[ort], range(3))
    chunks = [warmup if i < 2 else test for i in range(list_size)]
    return _first_passing(lambda: _shuffled(chunks), limit=3, close=16)


def differentiate_2b(list_size: int, ort: str) -> list[Trial]:
    """Build list_size blocks of twelve trials with three routes per arm."""
    chunks = [_routes(ROUTE_SHIFT[ort], range(3))] * list_size
    return _first_passing(lambda: _shuffled(chunks), limit=3, close=16, redraw=True)


def discrimination_3a(list_size: int, ort: str) -> list[Trial]:
    """Build one discrimination block of 24, then blocks of twelve with three routes per arm."""
    test = _discrimination_block(ort)
    trained = _routes(ROUTE_SHIFT_3A[ort], range(3))
    chunks = [trained if i > 0 else test for i in range(list_size)]
    return _first_passing(lambda: _shuffled(chunks), limit=3, close=24)


def discrimination_3b(list_size: int, ort: str) -> list[Trial]:
    """Build list_size discrimination blocks of 24 trials."""
    chunks = [_discrimination_block(ort)] * list_size
    return _first_passing(lambda: _shuffled(chunks), limit=3, close=24, redraw=True)


def discrimination_4(list_size: int) -> list[Trial]:
    """Build list_size blocks of sixteen trials, every route from every arm."""
    chunks = [_routes(0, range(4))] * list_size
    return _first_passing(lambda: _shuffled(chunks), limit=3, close=16)


def discrimination_cue_delay(list_size: int) -> list[Trial]:
    """Build list_size blocks of 32 trials, every route from every arm with the cue on and off."""
    chunks = [_routes(0, range(4), cue=1) + _routes(0, range(4), cue=0)] * list_size
    return _first_passing(
        lambda: _shuffled(chunks), limit=4, close=32, gaps=GAPS_OF_THREE, cue=True
    )


def discrimination_all_cue_delay(list_size: int) -> list[Trial]:
    """Build list_size blocks of sixteen cue-off trials, every route from every arm."""
    chunks = [_routes(0, range(4), cue=0)] * list_size
    return _first_passing(lambda: _shuffled(chunks), limit=3, close=24, gaps=GAPS_LAST)


def discrimination_split_cue_delay(list_size: int) -> list[Trial]:
    """Build two cue-on blocks of sixteen trials, then cue-off blocks of sixteen."""
    cue_on = _routes(0, range(4), cue=1)
    cue_off = _routes(0, range(4), cue=0)

    def draw() -> list[Trial]:
        """Shuffle a fresh copy of each block, so every try starts from the same order."""
        return _shuffled([list(cue_on if i < 2 else cue_off) for i in range(list_size)])

    return _first_passing(draw, limit=4, close=24, gaps=GAPS_LAST)


def differentiate_cue_delay_1a(list_size: int, ort: str) -> list[Trial]:
    """Build one cue-on block of eight trials with a moving goal, then cue-off blocks."""
    log_gui.debug('%s', ort)
    log_gui.debug('NE or SW' if ort in ('N/NE', 'N/SW') else 'SE or NW')
    cue_on = _two_turn_block(ort, cue=1)
    cue_off = _two_turn_block(ort, cue=0)
    chunks = [cue_on if i < 1 else cue_off for i in range(list_size)]
    return _first_passing(lambda: _shuffled(chunks), limit=3, close=16)


def differentiate_cue_delay_1b(list_size: int, ort: str) -> list[Trial]:
    """Build list_size blocks of sixteen trials with a moving goal, cue on and cue off mixed."""
    log_gui.debug('%s', ort)
    log_gui.debug('NE or SW' if ort in ('N/NE', 'N/SW') else 'SE or NW')
    chunks = [_two_turn_block(ort, cue=1) + _two_turn_block(ort, cue=0)] * list_size
    return _first_passing(
        lambda: _shuffled(chunks), limit=4, close=32, gaps=GAPS_OF_THREE, cue=True
    )


def rotate_detour_1a(list_size: int, ort: str) -> list[Trial]:
    """Build two warm-up blocks of eight, then blocks of six that are mostly the detour.

    Each block of six holds the detour from every arm and two of the eight trained trials,
    which are dealt out in an order drawn once, before the first try.
    """
    warmup = _two_turn_block(ort, second=2)
    detour = _routes(ROUTE_SHIFT[ort], [1])
    trained = _routes(ROUTE_SHIFT[ort], [0, 2])
    random.shuffle(trained)

    def draw() -> list[Trial]:
        """Shuffle the warm-up blocks, then deal the trained trials into the detour blocks."""
        deck = trained.copy()
        return _shuffled(
            [warmup if i < 2 else detour + [deck.pop(), deck.pop()] for i in range(list_size)]
        )

    return _first_passing(draw, limit=3, close=16)


def rotate_detour_1b(list_size: int, ort: str) -> list[Trial]:
    """Build list_size blocks of eight: the detour from every arm and four trained trials.

    The trained trials come from two decks of eight, two from each deck for a block. For
    'N/NE' both decks hold route 2 twice from every arm, as they always have.
    """
    detour = _routes(ROUTE_SHIFT[ort], [1])
    if ort == 'N/NE':
        decks = [_routes(ROUTE_SHIFT[ort], [2]) * 2 for _ in range(2)]
    else:
        decks = [_routes(ROUTE_SHIFT[ort], [0, 2]) for _ in range(2)]
    for deck in decks:
        random.shuffle(deck)

    def draw() -> list[Trial]:
        """Shuffle a copy of each deck, then deal both into the detour blocks."""
        deck_a, deck_b = decks[0].copy(), decks[1].copy()
        random.shuffle(deck_a)
        random.shuffle(deck_b)
        return _shuffled(
            [
                detour + [deck_a.pop(), deck_b.pop(), deck_a.pop(), deck_b.pop()]
                for _ in range(list_size)
            ]
        )

    return _first_passing(draw, limit=3, close=16)


def generate(_seed, pair_type=None, cue_goal_index=None, goal_location=None):
    """Return the start-and-goal pairs of one session.

    Args:
        _seed: The session's seed.
        pair_type: The session type.
        cue_goal_index: The subject's cue and goal orientation, for example 'N/NE'.
        goal_location: The goal's corner, for the 'predetour' type only.

    Returns:
        The list of pairs, or None for the session type 'None'.
    """
    # function for running all cue presentations
    def generate_sg_pairs_1(sg_idx_):
        processing = True
        while processing:
            random.shuffle(sg_idx_)
            sg_pairs_list = [[(i, (i + j) % 4) for i in range(4)] for j in range(4)]
            sg_pairs_used = []
            start_list = []
            goal_list = []

            # First pull from sg_pair_list
            sg_pairs_used.append(sg_pairs_list[sg_idx_[0]].pop(random.randint(0, 3)))
            start_list.append(sg_pairs_used[0][0])
            goal_list.append(sg_pairs_used[0][1])

            # Second pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in sg_pairs_list[sg_idx_[1]]
                if sgp[0] not in set(start_list)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            sg_pairs_list[sg_idx_[1]].remove(sg_pairs_used[1])
            start_list.append(sg_pairs_used[1][0])
            goal_list.append(sg_pairs_used[1][1])

            # Third pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in sg_pairs_list[sg_idx_[2]]
                if sgp[0] not in set(start_list) and sgp[1] not in set(goal_list)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            sg_pairs_list[sg_idx_[2]].remove(sg_pairs_used[2])
            start_list.append(sg_pairs_used[2][0])
            goal_list.append(sg_pairs_used[2][1])

            # Fourth pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in sg_pairs_list[sg_idx_[3]]
                if sgp[0] not in set(start_list) and sgp[1] not in set(goal_list)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            sg_pairs_list[sg_idx_[3]].remove(sg_pairs_used[3])
            start_list.append(sg_pairs_used[3][0])
            goal_list.append(sg_pairs_used[3][1])

            # made it!
            processing = False
        return sg_pairs_list, sg_pairs_used, start_list, goal_list

    def generate_sg_pairs_2(sg_idx_, _sg_pairs_list, _sg_pairs_used, _start_list, _goal_list):
        process_atempts = 0
        processing = True
        while processing:
            random.shuffle(sg_idx_)
            sg_pairs_list = copy.deepcopy(_sg_pairs_list)
            sg_pairs_used = copy.deepcopy(_sg_pairs_used)
            start_list = copy.deepcopy(_start_list)
            goal_list = copy.deepcopy(_goal_list)

            # First pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in sg_pairs_list[sg_idx_[0]]
                if goal_list.count(sgp[1]) < 2
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                process_atempts += 1
                if process_atempts > 24:
                    return False, None, None
                else:
                    continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            sg_pairs_list[sg_idx_[0]].remove(sg_pairs_used[4])
            start_list.append(sg_pairs_used[4][0])
            goal_list.append(sg_pairs_used[4][1])

            # Second pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in sg_pairs_list[sg_idx_[1]]
                if (start_list.count(sgp[0]) < 2 and
                    goal_list.count(sgp[1]) < 2)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                process_atempts += 1
                if process_atempts > 24:
                    return False, None, None
                else:
                    continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            sg_pairs_list[sg_idx_[1]].remove(sg_pairs_used[5])
            start_list.append(sg_pairs_used[5][0])
            goal_list.append(sg_pairs_used[5][1])

            # Third pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in sg_pairs_list[sg_idx_[2]]
                if (start_list.count(sgp[0]) < 2 and
                    goal_list.count(sgp[1]) < 2)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                process_atempts += 1
                if process_atempts > 24:
                    return False, None, None
                else:
                    continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            sg_pairs_list[sg_idx_[2]].remove(sg_pairs_used[6])
            start_list.append(sg_pairs_used[6][0])
            goal_list.append(sg_pairs_used[6][1])

            # Fourth pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in sg_pairs_list[sg_idx_[3]]
                if (start_list.count(sgp[0]) < 2 and
                    goal_list.count(sgp[1]) < 2)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                process_atempts += 1
                if process_atempts > 24:
                    return False, None, None
                else:
                    continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            sg_pairs_list[sg_idx_[3]].remove(sg_pairs_used[7])
            start_list.append(sg_pairs_used[7][0])
            goal_list.append(sg_pairs_used[7][1])

            processing = False
        return True, sg_pairs_list, sg_pairs_used

    def generate_sg_pairs_3(sg_idx_):
        processing = True
        while processing:
            sg_pairs_unused, sg_pairs_used, start_list, goal_list = generate_sg_pairs_1(sg_idx_)
            sg_pairs_used = swap_adjacent_matches_1(sg_pairs_used)
            process_state, sg_pairs_unused, sg_pairs_used = generate_sg_pairs_2(sg_idx_, sg_pairs_unused,
                                                                                sg_pairs_used,
                                                                                start_list, goal_list)
            if process_state == False:
                continue
            else:
                sg_pairs_used = swap_adjacent_matches_2(sg_pairs_used)
                sg_pairs_unused = [sgpu[i] for sgpu in sg_pairs_unused for i in range(2)]
                sg_pairs_list = sg_pairs_used + sg_pairs_unused
                sg_pairs_list = swap_adjacent_matches_3(sg_pairs_list)
                return sg_pairs_list

    def swap_adjacent_matches_1(sg_pairs):
        random.shuffle(sg_pairs)
        for i in range(1, 4):
            if sg_pairs[i - 1][0] == sg_pairs[i][0] or sg_pairs[i - 1][1] == sg_pairs[i][1]:
                sg_pairs[i], sg_pairs[(i + 1) % 4] = sg_pairs[(i + 1) % 4], sg_pairs[i]
        return sg_pairs

    def swap_adjacent_matches_2(sg_pairs):
        sg_pairs_a = sg_pairs[:4]
        sg_pairs_b = sg_pairs[4:]
        random.shuffle(sg_pairs_b)
        sg_pairs = sg_pairs_a + sg_pairs_b
        processing = True
        swapped = False
        while processing:
            idx = [4, 5, 6, 7]
            swapped = False
            for i in range(4, 8):
                if sg_pairs[i - 1][0] == sg_pairs[i][0] or sg_pairs[i - 1][1] == sg_pairs[i][1]:
                    idx.remove(i)
                    random.shuffle(idx)
                    sg_pairs[i], sg_pairs[idx[0]] = sg_pairs[idx[0]], sg_pairs[i]
                    swapped = True
                    break
            if swapped == False:
                processing = False
        return sg_pairs

    def swap_adjacent_matches_3(sg_pairs):
        sg_pairs_a = sg_pairs[:8]
        sg_pairs_b = sg_pairs[8:]
        random.shuffle(sg_pairs_b)
        sg_pairs = sg_pairs_a + sg_pairs_b
        processing = True
        swapped = False
        while processing:
            idx = [8, 9, 10, 11, 12, 13, 14, 15]
            swapped = False
            for i in range(8, 16):
                if (sg_pairs[i - 1][0] == sg_pairs[i][0] or
                        sg_pairs[i - 1][1] == sg_pairs[i][1]):
                    idx.remove(i)
                    random.shuffle(idx)
                    sg_pairs[i], sg_pairs[idx[0]] = sg_pairs[idx[0]], sg_pairs[i]
                    swapped = True
                    break
            if swapped == False:
                processing = False
        return sg_pairs

    # functions for retained condition
    def generate_sg_pairs_retained_1(sg_idx_, pair_type):
        processing = True
        while processing:
            sg_pairs_list = [[(i, (i + j) % 4) for i in range(4)] for j in range(4)]
            del sg_pairs_list[pair_type]
            random.shuffle(sg_idx_)
            sg_pairs_used = []
            start_list = []
            goal_list = []

            # First pull from sg_pair_list
            rd = random.randint(0, 3)
            sg_pairs_used.append(sg_pairs_list[sg_idx_[0]].pop(rd))
            start_list.append(sg_pairs_used[0][0])
            goal_list.append(sg_pairs_used[0][1])

            # Second pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in sg_pairs_list[sg_idx_[1]]
                if sgp[0] not in set(start_list) and sgp[1] not in set(goal_list)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                sg_pairs_list.clear()
                continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            sg_pairs_list[sg_idx_[1]].remove(sg_pairs_used[1])
            start_list.append(sg_pairs_used[1][0])
            goal_list.append(sg_pairs_used[1][1])

            # Third pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in sg_pairs_list[sg_idx_[2]]
                if sgp[0] not in set(start_list) and sgp[1] not in set(goal_list)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                sg_pairs_list.clear()
                continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            sg_pairs_list[sg_idx_[2]].remove(sg_pairs_used[2])
            start_list.append(sg_pairs_used[2][0])
            goal_list.append(sg_pairs_used[2][1])
            # made it!
            processing = False
        return sg_pairs_list, sg_pairs_used, start_list, goal_list

    def generate_sg_pairs_retained_2(sg_idx_, _sg_pairs_list, _sg_pairs_used, _start_list, _goal_list):
        process_atempts = 0
        processing = True
        while processing:
            random.shuffle(sg_idx_)
            __sg_pairs_list = copy.deepcopy(_sg_pairs_list)
            sg_pairs_used = copy.deepcopy(_sg_pairs_used)
            start_list = copy.deepcopy(_start_list)
            goal_list = copy.deepcopy(_goal_list)

            # First pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in __sg_pairs_list[sg_idx_[0]]
                if goal_list.count(sgp[1]) < 2
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                process_atempts += 1
                if process_atempts > 24:
                    return False, None, None
                else:
                    continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            __sg_pairs_list[sg_idx_[0]].remove(sg_pairs_used[3])
            start_list.append(sg_pairs_used[3][0])
            goal_list.append(sg_pairs_used[3][1])

            # Second pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in __sg_pairs_list[sg_idx_[1]]
                if (start_list.count(sgp[0]) < 2 and
                    goal_list.count(sgp[1]) < 2)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                process_atempts += 1
                if process_atempts > 24:
                    return False, None, None
                else:
                    continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            __sg_pairs_list[sg_idx_[1]].remove(sg_pairs_used[4])
            start_list.append(sg_pairs_used[4][0])
            goal_list.append(sg_pairs_used[4][1])

            # Third pull from sg_pair_list
            sg_pairs_temp = [
                sgp
                for sgp in __sg_pairs_list[sg_idx_[2]]
                if (start_list.count(sgp[0]) < 2 and
                    goal_list.count(sgp[1]) < 2)
            ]
            sg_pairs_temp_len = len(sg_pairs_temp)
            if sg_pairs_temp_len == 0:
                process_atempts += 1
                if process_atempts > 24:
                    return False, None, None
                else:
                    continue
            elif sg_pairs_temp_len == 1:
                sg_pairs_used.append(sg_pairs_temp[0])
            else:
                sg_pairs_used.append(sg_pairs_temp[random.randint(0, sg_pairs_temp_len - 1)])
            __sg_pairs_list[sg_idx_[2]].remove(sg_pairs_used[5])
            start_list.append(sg_pairs_used[5][0])
            goal_list.append(sg_pairs_used[5][1])

            processing = False
        return True, __sg_pairs_list, sg_pairs_used

    def generate_sg_pairs_retained_3(sg_idx_, pair_type):
        processing = True
        while processing:
            sg_pairs_unused, sg_pairs_used, start_list, goal_list = generate_sg_pairs_retained_1(sg_idx_,
                                                                                                 pair_type)
            process_state, sg_pairs_unused, sg_pairs_used = generate_sg_pairs_retained_2(sg_idx_, sg_pairs_unused,
                                                                                         sg_pairs_used,
                                                                                         start_list, goal_list)
            if process_state == False:
                continue
            else:
                sg_pairs_used = swap_adjacent_matches_retained_2(sg_pairs_used)
                sg_pairs_unused = [sgpu[i] for sgpu in sg_pairs_unused for i in range(2)]
                sg_pairs_list = sg_pairs_used + sg_pairs_unused
                sg_pairs_list = swap_adjacent_matches_retained_3(sg_pairs_list)
                return sg_pairs_list

    def swap_adjacent_matches_retained_2(sg_pairs):
        sg_pairs_a = sg_pairs[:3]
        sg_pairs_b = sg_pairs[3:]
        random.shuffle(sg_pairs_b)
        sg_pairs = sg_pairs_a + sg_pairs_b
        processing = True
        while processing:
            idx = [3, 4, 5]
            swapped = False
            for i in range(3, 6):
                if sg_pairs[i - 1][0] == sg_pairs[i][0]:
                    idx.remove(i)
                    random.shuffle(idx)
                    sg_pairs[i], sg_pairs[idx[0]] = sg_pairs[idx[0]], sg_pairs[i]
                    swapped = True
                    break
            if swapped == False:
                processing = False
        return sg_pairs

    def swap_adjacent_matches_retained_3(sg_pairs):
        sg_pairs_a = sg_pairs[:6]
        sg_pairs_b = sg_pairs[6:]
        random.shuffle(sg_pairs_b)
        sg_pairs = sg_pairs_a + sg_pairs_b
        processing = True
        swapped = False
        while processing:
            idx = [6, 7, 8, 9, 10, 11]
            swapped = False
            for i in range(6, 12):
                if (sg_pairs[i - 1][0] == sg_pairs[i][0] or
                        sg_pairs[i - 1][1] == sg_pairs[i][1]):
                    idx.remove(i)
                    random.shuffle(idx)
                    sg_pairs[i], sg_pairs[idx[0]] = sg_pairs[idx[0]], sg_pairs[i]
                    swapped = True
                    break
            if swapped == False:
                processing = False
        return sg_pairs

    def generate_sg_training(list_size):
        sg_pairs_list = [[(i, j) for i in range(4)] for j in range(4)]
        sg_idx = [0, 1, 2, 3]
        idx = random.choice(sg_idx)
        sg_pairs = []
        for _ in range(list_size):
            sg_pairs_temp = sg_pairs_list[idx].copy()
            random.shuffle(sg_pairs_temp)
            sg_pairs += sg_pairs_temp
        return sg_pairs

    def generate_sg_rotating_4A(list_size):
        sg_pairs = []
        sg_pairs_list = [[(i, j) for i in range(4)] for j in range(4)]
        sg_idx = [0, 1, 2, 3]
        random.shuffle(sg_idx)

        for i in sg_idx:
            for _ in range(list_size):
                sg_pairs_temp = sg_pairs_list[i].copy()
                random.shuffle(sg_pairs_temp)
                sg_pairs += sg_pairs_temp
        return sg_pairs

    def generate_sg_rotating_2(list_size):
        sg_pairs_list = [[(i, j) for i in range(4)] for j in range(4)]
        sg_idx = [[0, 1], [0, 2], [1, 2], [1, 3], [2, 3], [2, 0], [3, 0], [3, 1]]
        sg_idx_pair = random.choice(sg_idx)

        sg_pairs = []
        for _ in range(list_size):
            sg_pairs_temp_1 = sg_pairs_list[sg_idx_pair[0]].copy()
            sg_pairs_temp_2 = sg_pairs_list[sg_idx_pair[1]].copy()
            sg_pairs_temp_3 = sg_pairs_temp_1 + sg_pairs_temp_2
            random.shuffle(sg_pairs_temp_3)
            processing = True
            while processing:
                idx = [i for i in range(8)]
                swapped = False
                for i in range(2, 8):
                    if (sg_pairs_temp_3[i - 1][1] == sg_pairs_temp_3[i][1] and
                            sg_pairs_temp_3[i - 2][1] == sg_pairs_temp_3[i][1]):
                        idx.remove(i)
                        idx.remove(i - 1)
                        idx.remove(i - 2)
                        rnd_idx = random.choice(idx)
                        sg_pairs_temp_3[i], sg_pairs_temp_3[rnd_idx] = sg_pairs_temp_3[rnd_idx], sg_pairs_temp_3[i]
                        swapped = True
                        break
                if swapped == False:
                    processing = False
            sg_pairs += sg_pairs_temp_3

        return sg_pairs

    def generate_sg_predetour(ort, goal):
        if goal == 'Northeast':
            goal_loc = 0
        elif goal == 'Southeast':
            goal_loc = 1
        elif goal == 'Southwest':
            goal_loc = 2
        elif goal == 'Northwest':
            goal_loc = 3

        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc - 1) % 4, goal_loc, 3)]
        elif ort == 'N/SE':
            sg_pairs_list = [(goal_loc, goal_loc, 0), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc + 1) % 4, goal_loc, 1)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc + 2) % 4, goal_loc, 2), (goal_loc, goal_loc, 0)]

        random.shuffle(sg_pairs_list)

        return sg_pairs_list

    random.seed(_seed)
    if pair_type == 'x Fixed LGT' or pair_type == 'x Fixed' or pair_type == 'x Fixed Switch 1' or pair_type == 'x Fixed Switch N':
        sg_pairs = generate_sg_training(12)
    elif pair_type == 'Rotating LGT 2':
        sg_pairs = generate_sg_rotating_2(6)
    elif pair_type == 'Rotating LGT 4A':
        sg_pairs = generate_sg_rotating_4A(3)
    elif pair_type == 'Rotating LGT 4B':
        sg_idx = [0, 1, 2, 3]
        sg_pairs_1 = generate_sg_pairs_3(sg_idx)
        sg_pairs_2 = generate_sg_pairs_3(sg_idx)
        sg_pairs_3 = generate_sg_pairs_3(sg_idx)
        sg_pairs = sg_pairs_1 + sg_pairs_2 + sg_pairs_3
    elif pair_type == 'Diff LGT 1' or pair_type == 'Diff LGT Cue ITI 1':
        sg_pairs = differentiate_1(4, cue_goal_index)
    elif pair_type == 'Diff LGT 2a':
        sg_pairs = differentiate_2a(6, cue_goal_index)
    elif pair_type == 'Diff LGT 2b':
        sg_pairs = differentiate_2b(4, cue_goal_index)
    elif pair_type == 'Diff LGT 3a':
        sg_pairs = discrimination_3a(3, cue_goal_index)
    elif pair_type == 'Diff LGT 3b':
        sg_pairs = discrimination_3b(2, cue_goal_index)
    elif pair_type == 'Diff LGT 4':
        sg_pairs = discrimination_4(3)
    elif pair_type == 'Diff LGT Switch':
        sg_pairs = discrimination_4(4)
    elif pair_type == 'Diff LGT Cue Delay':
        sg_pairs = discrimination_cue_delay(2)
    elif pair_type == 'Diff LGT All Cue Delay':
        sg_pairs = discrimination_all_cue_delay(3)
    elif pair_type == 'Diff LGT Split Cue Delay':
        sg_pairs = discrimination_split_cue_delay(4)
    elif pair_type == 'Diff LGT Cue Delay 1a':
        sg_pairs = differentiate_cue_delay_1a(6, cue_goal_index)
    elif pair_type == 'Diff LGT Cue Delay 1b':
        sg_pairs = differentiate_cue_delay_1b(4, cue_goal_index)
    elif pair_type in ['Fixed Cue 1', 'Fixed Cue 1 Imaging',
                       'Fixed Cue On 1 Imaging']:  # Add new detour name here for beggining of detour trials
        sg_pairs = fixed_cue_1(4, cue_goal_index)
    elif pair_type in ['Fixed Cue On-Off Imaging']:
        sg_pairs = fixed_cue_1(10, cue_goal_index)
    elif pair_type in ['Fixed Cue 1 Twist', 'Fixed No Cue Twist']:
        sg_pairs = fixed_cue_1(4, cue_goal_index, TRAINED_TWIST)
    elif pair_type in ['Fixed Cue Novel Route Twist']:
        sg_pairs = fixed_cue_2a(5, cue_goal_index, trained=TRAINED_TWIST, novel=NOVEL_TWIST, log_each_try=True)
    elif pair_type == 'Fixed Cue 2b':
        sg_pairs = fixed_cue_2b(4, cue_goal_index)
    elif pair_type in ['Fixed Cue 2a']:  # These are novel foute/detour sessions
        sg_pairs = fixed_cue_2a(5, cue_goal_index)
    elif pair_type == 'Fixed Cue 3':
        sg_pairs = fixed_cue_3(3)
    elif pair_type in ['Fixed Cue 3a', 'Fixed Cue 3a Imaging']:
        sg_pairs = fixed_cue_3a(6, cue_goal_index)
    elif pair_type in ['Fixed Cue Switch', 'Fixed Cue Switch Imaging', 'Fixed Cue On Switch Imaging']:
        sg_pairs = fixed_cue_1(10, cue_goal_index)
    elif pair_type in ['Fixed Cue Switch Twist']:
        sg_pairs = fixed_cue_1(10, cue_goal_index, TRAINED_TWIST)
    elif pair_type in ['Dark Train', 'Fixed No Cue', 'Fixed No Cue Imaging']:
        sg_pairs = fixed_cue_1(4, cue_goal_index)
    elif pair_type in ['Fixed Cue Rotate', 'Fixed Cue Rotate Imaging']:
        sg_pairs = differentiate_1(2, cue_goal_index)
    elif pair_type in ['Fixed Cue Rotate Twist']:
        sg_pairs = differentiate_1(2, cue_goal_index, twist=True)
    elif pair_type in ['Dark Detour', 'Dark Detour No Cue', 'Fixed No Cue Detour']:
        sg_pairs = fixed_cue_2a(5, cue_goal_index)
    elif pair_type in ['Fixed No Cue Detour Imaging','Fixed Cue 2a Imaging','Fixed Cue On 2a Imaging']:
        sg_pairs = fixed_cue_2a(5, cue_goal_index, trained_blocks=16)
    elif pair_type in ['Dark Reverse', 'Fixed No Cue Switch', 'Fixed No Cue Switch Imaging']:
        sg_pairs = fixed_cue_1(10, cue_goal_index)
    elif pair_type in ['Rotate Train', 'Rotate Train Imaging']:
        sg_pairs = differentiate_1(4, cue_goal_index)
    elif pair_type in ['Rotate Detour', 'Rotate Detour Imaging']:
        sg_pairs = fixed_cue_2a(5, cue_goal_index)
    elif pair_type in ['Rotate Detour Moving', 'Rotate Detour Moving Imaging']:
        sg_pairs = rotate_detour_1a(6, cue_goal_index)
    elif pair_type in ['Rotate Detour 1b Moving', 'Rotate Detour 1b Moving Imaging']:
        sg_pairs = rotate_detour_1b(4, cue_goal_index)
    elif pair_type in ['Rotate Reverse', 'Rotate Reverse Imaging']:
        sg_pairs = differentiate_1(10, cue_goal_index)
    elif pair_type == 'predetour':
        sg_pairs = generate_sg_predetour(cue_goal_index, goal_location=goal_location)
    elif pair_type == 'None':
        sg_pairs = None
    else:
        pass

    return sg_pairs
