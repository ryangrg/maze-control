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

log_gui = logging.getLogger('maze.gui')  # the logger these lines have always been written to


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

    def generate_sg_differentiate_1(list_size, ort):
        # Third index is tell if reward is to the right or to the left.
        log_gui.debug('%s', ort)
        if ort == 'N/NE' or ort == 'N/SW':
            log_gui.debug('NE or SW')
            sg_pairs_list = [(i, (i + 1) % 4, 0) for i in range(4)] + [(i, (i - 1) % 4, 1) for i in range(4)]
        else:
            log_gui.debug('SE or NW')
            sg_pairs_list = [(i, i, 0) for i in range(4)] + [(i, (i + 2) % 4, 1) for i in range(4)]

        sg_pairs = []
        for _ in range(list_size):
            random.shuffle(sg_pairs_list)
            sg_pairs += sg_pairs_list.copy()

        passed = False
        check = 0
        while not passed:
            passed = True
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if ((sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][
                    0]) or
                        (sgp[2] == 1 and sg_pairs[i + 1][2] == 1 and sg_pairs[i + 2][2] == 1 and sg_pairs[i + 3][
                            2] == 1) or
                        (sgp[2] == 0 and sg_pairs[i + 1][2] == 0 and sg_pairs[i + 2][2] == 0 and sg_pairs[i + 3][
                            2] == 0)
                ):
                    if i < 2:
                        rand_idx = random.randint(i + 4, list_size * 8 - 1)
                    elif i < list_size * 8 - 4:
                        rand_idx_list = [random.randint(0, i - 1), random.randint(i + 4, list_size * 8 - 1)]
                        rand_idx = random.choice(rand_idx_list)
                    else:
                        rand_idx = random.randint(0, i - 1)
                    sg_pairs[i], sg_pairs[rand_idx] = sg_pairs[rand_idx], sg_pairs[i]

                    passed = False
            check += 1
        return sg_pairs

    def generate_sg_differentiate_1_twist(list_size, ort):
        # Third index is tell if reward is to the right or to the left.
        log_gui.debug('%s', ort)
        if ort == 'N/NE' or ort == 'N/SW':
            log_gui.debug('NE or SW')
            sg_pairs_list = [((i + 1) % 4, i, 0) for i in range(4)] + [((i + 2) % 4, i, 1) for i in range(4)]
        else:
            log_gui.debug('SE or NW')
            sg_pairs_list = [((i - 1) % 4, i, 1) for i in range(4)] + [(i, i, 0) for i in range(4)]

        sg_pairs = []
        for _ in range(list_size):
            random.shuffle(sg_pairs_list)
            sg_pairs += sg_pairs_list.copy()

        passed = False
        check = 0
        while not passed:
            passed = True
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if ((sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][
                    0]) or
                        (sgp[2] == 1 and sg_pairs[i + 1][2] == 1 and sg_pairs[i + 2][2] == 1 and sg_pairs[i + 3][
                            2] == 1) or
                        (sgp[2] == 0 and sg_pairs[i + 1][2] == 0 and sg_pairs[i + 2][2] == 0 and sg_pairs[i + 3][
                            2] == 0)
                ):
                    if i < 2:
                        rand_idx = random.randint(i + 4, list_size * 8 - 1)
                    elif i < list_size * 8 - 4:
                        rand_idx_list = [random.randint(0, i - 1), random.randint(i + 4, list_size * 8 - 1)]
                        rand_idx = random.choice(rand_idx_list)
                    else:
                        rand_idx = random.randint(0, i - 1)
                    sg_pairs[i], sg_pairs[rand_idx] = sg_pairs[rand_idx], sg_pairs[i]

                    passed = False
            check += 1
        return sg_pairs

    def generate_sg_differentiate_2a(list_size, ort):
        if ort == 'N/NE' or ort == 'N/SW':
            log_gui.debug('NE or SW')
            sg_pairs_list_warmup = [(i, (i + 1) % 4, 0) for i in range(4)] + [(i, (i - 1) % 4, 1) for i in range(4)]
        else:
            log_gui.debug('SE or NW')
            sg_pairs_list_warmup = [(i, i, 0) for i in range(4)] + [(i, (i + 2) % 4, 1) for i in range(4)]

        if ort == 'N/NW':
            # Third index: LL = 0, LR = 1, RL =2
            sg_pairs_list_test = [(i, (j + i) % 4, j) for i in range(4) for j in range(3)]
        elif ort == 'N/NE':
            # Third index:  LR= 0, RL = 1, RR =2
            sg_pairs_list_test = [(i, (j + i + 1) % 4, j) for i in range(4) for j in range(3)]
        elif ort == 'N/SE':
            # Third index:  RL= 0, RR = 1, LL =2
            sg_pairs_list_test = [(i, (j + i + 2) % 4, j) for i in range(4) for j in range(3)]
        elif ort == 'N/SW':
            # Third index:  RR= 0, LL = 1, LR =2
            sg_pairs_list_test = [(i, (j + i + 3) % 4, j) for i in range(4) for j in range(3)]

        start_repeat_limit = 3
        goal_repeat_limit = 3
        route_repeat_limit = 3
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            for i in range(list_size):
                if i < 2:
                    random.shuffle(sg_pairs_list_warmup)
                    sg_pairs += sg_pairs_list_warmup.copy()
                else:
                    random.shuffle(sg_pairs_list_test)
                    sg_pairs += sg_pairs_list_test.copy()
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 16) or
                    (len(route_repeat_loc) == 2 and route_repeat_loc[1] - route_repeat_loc[0] < 16)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 16):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 16) or
                    (len(goal_repeat_loc) == 2 and goal_repeat_loc[1] - goal_repeat_loc[0] < 16)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 16):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 16) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 16)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        # return sg_pairs, fails, [(start_threepeat, start_repeat_loc), (goal_threepeat, goal_repeat_loc),
        #                          (route_threepeat, route_repeat_loc)]
        return sg_pairs

    def generate_sg_differentiate_2b(list_size, ort):
        if ort == 'N/NW':
            # Third index: LL = 0, LR = 1, RL =2
            sg_pairs_list = [(i, (j + i) % 4, j) for i in range(4) for j in range(3)]
        elif ort == 'N/NE':
            # Third index:  LR= 0, RL = 1, RR =2
            sg_pairs_list = [(i, (j + i + 1) % 4, j) for i in range(4) for j in range(3)]
        elif ort == 'N/SE':
            # Third index:  RL= 0, RR = 1, LL =2
            sg_pairs_list = [(i, (j + i + 2) % 4, j) for i in range(4) for j in range(3)]
        elif ort == 'N/SW':
            # Third index:  RR= 0, LL = 1, LR =2
            sg_pairs_list = [(i, (j + i + 3) % 4, j) for i in range(4) for j in range(3)]

        start_repeat_limit = 3
        goal_repeat_limit = 3
        route_repeat_limit = 3
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_list)
                sg_pairs += sg_pairs_list.copy()
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 16) or
                    (len(route_repeat_loc) == 2 and route_repeat_loc[1] - route_repeat_loc[0] < 16)):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 16):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 16) or
                    (len(goal_repeat_loc) == 2 and goal_repeat_loc[1] - goal_repeat_loc[0] < 16)):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 16):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 16) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 16)):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        # return sg_pairs, fails, [(start_threepeat, start_repeat_loc), (goal_threepeat, goal_repeat_loc),
        #                          (route_threepeat, route_repeat_loc)]
        return sg_pairs

    def generate_sg_discrimination_3a(list_size, ort):
        sg_pairs_list_trained = []
        sg_pairs_list_test = []

        if ort == 'N/NW':
            # Third index: LL = 0, LR = 1, RL =2
            sg_pairs_list_trained = [(i, (j + i) % 4, j) for i in range(4) for j in range(3)]
        elif ort == 'N/NE':
            # Third index:  LR= 0, RL = 1, RR =2
            sg_pairs_list_trained = [(i, (j + i + 1) % 4, j) for i in range(4) for j in range(3)]
        elif ort == 'N/SE':
            # Third index:  RL= 0, RR = 1, LL =2
            sg_pairs_list_trained = [(i, (j + i + 1) % 4, j) for i in range(4) for j in range(3)]
        elif ort == 'N/SW':
            # Third index:  RR= 0, LL = 1, LR =2
            sg_pairs_list_trained = [(i, (j + i + 3) % 4, j) for i in range(4) for j in range(3)]

        if ort == 'N/NW':
            # Third index: 0 = RL, 1 = LL, 2 = LR, 3 = RR
            sg_pairs_list_0 = [(i, (i + 2) % 4, 0) for i in range(4)]
            sg_pairs_list_1 = [(i, i, 1) for i in range(4)]
            sg_pairs_list_2 = [(i % 4, (i + 1) % 4, 2) for i in range(8)]
            sg_pairs_list_3 = [(i % 4, (i + 3) % 4, 3) for i in range(8)]
            sg_pairs_list_test += sg_pairs_list_0 + sg_pairs_list_1 + sg_pairs_list_2 + sg_pairs_list_3
        elif ort == 'N/NE':
            # Third index: 0 = LR, 1 = RR, 2 = RL, 3 = LL
            sg_pairs_list_0 = [(i, (i + 1) % 4, 0) for i in range(4)]
            sg_pairs_list_1 = [(i, (i + 3) % 4, 1) for i in range(4)]
            sg_pairs_list_2 = [(i % 4, (i + 2) % 4, 2) for i in range(8)]
            sg_pairs_list_3 = [(i % 4, i % 4, 3) for i in range(8)]
            sg_pairs_list_test += sg_pairs_list_0 + sg_pairs_list_1 + sg_pairs_list_2 + sg_pairs_list_3
        elif ort == 'N/SE':
            # Third index: 0 = RL, 1 = LL, 2 = RR, 3 = LR
            sg_pairs_list_0 = [(i, (i + 2) % 4, 0) for i in range(4)]
            sg_pairs_list_1 = [(i, i, 1) for i in range(4)]
            sg_pairs_list_2 = [(i % 4, (i + 3) % 4, 2) for i in range(8)]
            sg_pairs_list_3 = [(i % 4, (i + 1) % 4, 3) for i in range(8)]
            sg_pairs_list_test += sg_pairs_list_0 + sg_pairs_list_1 + sg_pairs_list_2 + sg_pairs_list_3
        elif ort == 'N/SW':
            # Third index: 0 = RR, 1 = LR, 2 = LL, 3 = RL
            sg_pairs_list_0 = [(i, (i + 3) % 4, 0) for i in range(4)]
            sg_pairs_list_1 = [(i, (i + 1) % 4, 1) for i in range(4)]
            sg_pairs_list_2 = [(i % 4, i % 4, 2) for i in range(8)]
            sg_pairs_list_3 = [(i % 4, (i + 2) % 4, 3) for i in range(8)]
            sg_pairs_list_test += sg_pairs_list_0 + sg_pairs_list_1 + sg_pairs_list_2 + sg_pairs_list_3

        start_repeat_limit = 3
        goal_repeat_limit = 3
        route_repeat_limit = 3
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0

        while not passed:
            passed = True
            sg_pairs.clear()
            for i in range(list_size):
                if i > 0:
                    random.shuffle(sg_pairs_list_trained)
                    sg_pairs += sg_pairs_list_trained.copy()
                else:
                    random.shuffle(sg_pairs_list_test)
                    sg_pairs += sg_pairs_list_test.copy()

            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 24) or
                    (len(route_repeat_loc) == 2 and route_repeat_loc[1] - route_repeat_loc[0] < 24)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 24):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 24) or
                    (len(goal_repeat_loc) == 2 and goal_repeat_loc[1] - goal_repeat_loc[0] < 24)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 24):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 24) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 24)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 24):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        return sg_pairs

    def generate_sg_discrimination_3b(list_size, ort):
        sg_pairs_list = []
        if ort == 'N/NW':
            # Third index: 0 = RL, 1 = LL, 2 = LR, 3 = RR
            sg_pairs_list_0 = [(i, (i + 2) % 4, 0) for i in range(4)]
            sg_pairs_list_1 = [(i, i, 1) for i in range(4)]
            sg_pairs_list_2 = [(i % 4, (i + 1) % 4, 2) for i in range(8)]
            sg_pairs_list_3 = [(i % 4, (i + 3) % 4, 3) for i in range(8)]
            sg_pairs_list += sg_pairs_list_0 + sg_pairs_list_1 + sg_pairs_list_2 + sg_pairs_list_3
        elif ort == 'N/NE':
            # Third index: 0 = LR, 1 = RR, 2 = RL, 3 = LL
            sg_pairs_list_0 = [(i, (i + 1) % 4, 0) for i in range(4)]
            sg_pairs_list_1 = [(i, (i + 3) % 4, 1) for i in range(4)]
            sg_pairs_list_2 = [(i % 4, (i + 2) % 4, 2) for i in range(8)]
            sg_pairs_list_3 = [(i % 4, i % 4, 3) for i in range(8)]
            sg_pairs_list += sg_pairs_list_0 + sg_pairs_list_1 + sg_pairs_list_2 + sg_pairs_list_3
        elif ort == 'N/SE':
            # Third index: 0 = RL, 1 = LL, 2 = RR, 3 = LR
            sg_pairs_list_0 = [(i, (i + 2) % 4, 0) for i in range(4)]
            sg_pairs_list_1 = [(i, i, 1) for i in range(4)]
            sg_pairs_list_2 = [(i % 4, (i + 3) % 4, 2) for i in range(8)]
            sg_pairs_list_3 = [(i % 4, (i + 1) % 4, 3) for i in range(8)]
            sg_pairs_list += sg_pairs_list_0 + sg_pairs_list_1 + sg_pairs_list_2 + sg_pairs_list_3
        elif ort == 'N/SW':
            # Third index: 0 = RR, 1 = LR, 2 = LL, 3 = RL
            sg_pairs_list_0 = [(i, (i + 3) % 4, 0) for i in range(4)]
            sg_pairs_list_1 = [(i, (i + 1) % 4, 1) for i in range(4)]
            sg_pairs_list_2 = [(i % 4, i % 4, 2) for i in range(8)]
            sg_pairs_list_3 = [(i % 4, (i + 2) % 4, 3) for i in range(8)]
            sg_pairs_list += sg_pairs_list_0 + sg_pairs_list_1 + sg_pairs_list_2 + sg_pairs_list_3

        start_repeat_limit = 3
        goal_repeat_limit = 3
        route_repeat_limit = 3
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0

        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_list)
                sg_pairs += sg_pairs_list.copy()
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 24) or
                    (len(route_repeat_loc) == 2 and route_repeat_loc[1] - route_repeat_loc[0] < 24)):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 24):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 24) or
                    (len(goal_repeat_loc) == 2 and goal_repeat_loc[1] - goal_repeat_loc[0] < 24)):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 24):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 24) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 24)):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 24):
                sg_pairs = []
                for _ in range(list_size):
                    random.shuffle(sg_pairs_list)
                    sg_pairs += sg_pairs_list.copy()
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        return sg_pairs

    def generate_sg_discrimination_4(list_size):
        sg_pairs_list = [(i, (j + i) % 4, j) for i in range(4) for j in range(4)]
        start_repeat_limit = 3
        goal_repeat_limit = 3
        route_repeat_limit = 3
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0

        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_list)
                sg_pairs += sg_pairs_list.copy()
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 16) or
                    (len(route_repeat_loc) == 2 and route_repeat_loc[1] - route_repeat_loc[0] < 16)):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 16):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 16) or
                    (len(goal_repeat_loc) == 2 and goal_repeat_loc[1] - goal_repeat_loc[0] < 16)):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 16):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 16) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 16)):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        return sg_pairs

    def generate_sg_discrimination_cue_delay(list_size):
        sg_pairs_list_on = [(i, (j + i) % 4, j, 1) for i in range(4) for j in range(4)]
        sg_pairs_list_off = [(i, (j + i) % 4, j, 0) for i in range(4) for j in range(4)]
        sg_pairs_list = sg_pairs_list_on + sg_pairs_list_off
        start_repeat_limit = 4
        goal_repeat_limit = 4
        route_repeat_limit = 4
        cue_on_repeat_limit = 4
        cue_off_repeat_limit = 4
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        cue_on_threepeat = 0
        cue_off_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        cue_on_fourpeat = 0
        cue_off_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        cue_on_repeat_loc = []
        cue_off_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0

        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_list)
                sg_pairs += sg_pairs_list
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[3] == 1 and sg_pairs[i + 1][3] == 1 and sg_pairs[i + 2][3] == 1 and sg_pairs[i + 3][3] == 1:
                    cue_on_fourpeat += 1
                if sgp[3] == 0 and sg_pairs[i + 1][3] == 0 and sg_pairs[i + 2][3] == 0 and sg_pairs[i + 3][3] == 0:
                    cue_off_fourpeat += 1
                if sgp[3] == 1 and sg_pairs[i + 1][3] == 1 and sg_pairs[i + 2][3] == 1:
                    cue_on_threepeat += 1
                    cue_on_repeat_loc.append(i)
                if sgp[3] == 0 and sg_pairs[i + 1][3] == 0 and sg_pairs[i + 2][3] == 0:
                    cue_off_threepeat += 1
                    cue_off_repeat_loc.append(i)
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit

            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    cue_on_fourpeat > 0 or cue_off_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit or
                    cue_on_threepeat > cue_on_repeat_limit or
                    cue_off_threepeat > cue_off_repeat_limit):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch goal threepeats that are too close together for first occurance
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch start threepeats that are too close together for first occurance
            if len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            # Catch cue threepeats that are too close together for first occurance
            if len(cue_on_repeat_loc) == 3 and (cue_on_repeat_loc[1] - cue_on_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(cue_on_repeat_loc) == 3 and (cue_on_repeat_loc[2] - cue_on_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(cue_off_repeat_loc) == 3 and (cue_off_repeat_loc[1] - cue_off_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(cue_off_repeat_loc) == 3 and (cue_off_repeat_loc[2] - cue_off_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
        return sg_pairs

    def generate_sg_discrimination_all_cue_delay(list_size):
        sg_pairs_list_off = [(i, (j + i) % 4, j, 0) for i in range(4) for j in range(4)]
        sg_pairs_list = sg_pairs_list_off
        start_repeat_limit = 3
        goal_repeat_limit = 3
        route_repeat_limit = 3
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0

        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_list)
                sg_pairs += sg_pairs_list
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit

            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if len(route_repeat_loc) == 2 and (route_repeat_loc[1] - route_repeat_loc[0] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch goal threepeats that are too close together for first occurance
            if len(goal_repeat_loc) == 2 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch start threepeats that are too close together for first occurance
            if len(start_repeat_loc) == 2 and (start_repeat_loc[1] - start_repeat_loc[0] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

        return sg_pairs

    def generate_sg_discrimination_split_cue_delay(list_size):
        sg_pairs_list_on = [(i, (j + i) % 4, j, 1) for i in range(4) for j in range(4)]
        sg_pairs_list_off = [(i, (j + i) % 4, j, 0) for i in range(4) for j in range(4)]
        start_repeat_limit = 4
        goal_repeat_limit = 4
        route_repeat_limit = 4
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0

        while not passed:
            passed = True
            sg_pairs.clear()
            for i in range(list_size):
                if i < 2:
                    sg_pairs_temp = sg_pairs_list_on.copy()
                    random.shuffle(sg_pairs_temp)
                else:
                    sg_pairs_temp = sg_pairs_list_off.copy()
                    random.shuffle(sg_pairs_temp)
                sg_pairs += sg_pairs_temp
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit

            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if len(route_repeat_loc) == 2 and (route_repeat_loc[1] - route_repeat_loc[0] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch goal threepeats that are too close together for first occurance
            if len(goal_repeat_loc) == 2 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch start threepeats that are too close together for first occurance
            if len(start_repeat_loc) == 2 and (start_repeat_loc[1] - start_repeat_loc[0] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 24):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

        return sg_pairs

    def generate_sg_differentiate_cue_delay_1a(list_size, ort):
        # Third index is tell if reward is to the right or to the left.
        log_gui.debug('%s', ort)
        if ort == 'N/NE' or ort == 'N/SW':
            log_gui.debug('NE or SW')
            sg_pairs_list_on = [(i, (i + 1) % 4, 0, 1) for i in range(4)] + [(i, (i - 1) % 4, 1, 1) for i in
                                                                             range(4)]
            sg_pairs_list_off = [(i, (i + 1) % 4, 0, 0) for i in range(4)] + [(i, (i - 1) % 4, 1, 0) for i in
                                                                              range(4)]
        else:
            log_gui.debug('SE or NW')
            sg_pairs_list_on = [(i, i, 0, 1) for i in range(4)] + [(i, (i + 2) % 4, 1, 1) for i in range(4)]
            sg_pairs_list_off = [(i, i, 0, 0) for i in range(4)] + [(i, (i + 2) % 4, 1, 0) for i in range(4)]

        start_repeat_limit = 3
        goal_repeat_limit = 3
        route_repeat_limit = 3
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0

        while not passed:
            passed = True
            sg_pairs.clear()
            for i in range(list_size):
                if i < 1:
                    random.shuffle(sg_pairs_list_on)
                    sg_pairs += sg_pairs_list_on.copy()
                else:
                    random.shuffle(sg_pairs_list_off)
                    sg_pairs += sg_pairs_list_off.copy()

            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 16) or
                    (len(route_repeat_loc) == 2 and route_repeat_loc[1] - route_repeat_loc[0] < 16)):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 16):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 16) or
                    (len(goal_repeat_loc) == 2 and goal_repeat_loc[1] - goal_repeat_loc[0] < 16)):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 16):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 16) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 16)):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        return sg_pairs

    def generate_sg_differentiate_cue_delay_1b(list_size, ort):
        # Third index is tell if reward is to the right or to the left.
        log_gui.debug('%s', ort)
        if ort == 'N/NE' or ort == 'N/SW':
            log_gui.debug('NE or SW')
            sg_pairs_list_on = [(i, (i + 1) % 4, 0, 1) for i in range(4)] + [(i, (i - 1) % 4, 1, 1) for i in
                                                                             range(4)]
            sg_pairs_list_off = [(i, (i + 1) % 4, 0, 0) for i in range(4)] + [(i, (i - 1) % 4, 1, 0) for i in
                                                                              range(4)]
            sg_pairs_list = sg_pairs_list_on + sg_pairs_list_off
        else:
            log_gui.debug('SE or NW')
            sg_pairs_list_on = [(i, i, 0, 1) for i in range(4)] + [(i, (i + 2) % 4, 1, 1) for i in range(4)]
            sg_pairs_list_off = [(i, i, 0, 0) for i in range(4)] + [(i, (i + 2) % 4, 1, 0) for i in range(4)]
            sg_pairs_list = sg_pairs_list_on + sg_pairs_list_off

        start_repeat_limit = 4
        goal_repeat_limit = 4
        route_repeat_limit = 4
        cue_on_repeat_limit = 4
        cue_off_repeat_limit = 4
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        cue_on_threepeat = 0
        cue_off_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        cue_on_fourpeat = 0
        cue_off_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        cue_on_repeat_loc = []
        cue_off_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_list)
                sg_pairs += sg_pairs_list
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[3] == 1 and sg_pairs[i + 1][3] == 1 and sg_pairs[i + 2][3] == 1 and sg_pairs[i + 3][3] == 1:
                    cue_on_fourpeat += 1
                if sgp[3] == 0 and sg_pairs[i + 1][3] == 0 and sg_pairs[i + 2][3] == 0 and sg_pairs[i + 3][3] == 0:
                    cue_off_fourpeat += 1
                if sgp[3] == 1 and sg_pairs[i + 1][3] == 1 and sg_pairs[i + 2][3] == 1:
                    cue_on_threepeat += 1
                    cue_on_repeat_loc.append(i)
                if sgp[3] == 0 and sg_pairs[i + 1][3] == 0 and sg_pairs[i + 2][3] == 0:
                    cue_off_threepeat += 1
                    cue_off_repeat_loc.append(i)
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit

            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    cue_on_fourpeat > 0 or cue_off_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit or
                    cue_on_threepeat > cue_on_repeat_limit or
                    cue_off_threepeat > cue_off_repeat_limit):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch goal threepeats that are too close together for first occurance
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch start threepeats that are too close together for first occurance
            if len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            # Catch cue threepeats that are too close together for first occurance
            if len(cue_on_repeat_loc) == 3 and (cue_on_repeat_loc[1] - cue_on_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(cue_on_repeat_loc) == 3 and (cue_on_repeat_loc[2] - cue_on_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(cue_off_repeat_loc) == 3 and (cue_off_repeat_loc[1] - cue_off_repeat_loc[0] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(cue_off_repeat_loc) == 3 and (cue_off_repeat_loc[2] - cue_off_repeat_loc[1] < 32):
                cue_on_threepeat = 0
                cue_off_threepeat = 0
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                cue_on_fourpeat = 0
                cue_off_fourpeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                cue_on_repeat_loc = []
                cue_off_repeat_loc = []
                fails += 1
                passed = False
                continue
        #
        # while not passed:
        #     passed = True
        #     sg_pairs.clear()
        #     for i in range(list_size):
        #         random.shuffle(sg_pairs_list)
        #         sg_pairs += sg_pairs_list_off.copy()
        #
        #     for i, sgp in enumerate(sg_pairs[0:-3]):
        #         if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
        #             route_fourpeat += 1
        #         if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
        #             goal_fourpeat += 1
        #         if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
        #             start_fourpeat += 1
        #         if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
        #             route_threepeat += 1
        #             route_repeat_loc.append(i)
        #         if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
        #             goal_threepeat += 1
        #             goal_repeat_loc.append(i)
        #         if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
        #             start_threepeat += 1
        #             start_repeat_loc.append(i)
        #     # Catch four repeats or over threepeat limit
        #     if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
        #             route_threepeat > route_repeat_limit or
        #             goal_threepeat > goal_repeat_limit or
        #             start_threepeat > start_repeat_limit):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #
        #     # Catch route threepeats that are too close together for first occurance
        #     if (len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 32) or
        #             (len(route_repeat_loc) == 2 and route_repeat_loc[1] - route_repeat_loc[0] < 32)):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #     if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 32):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #
        #     # Catch route threepeats that are too close together for first occurance
        #     if (len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 32) or
        #             (len(goal_repeat_loc) == 2 and goal_repeat_loc[1] - goal_repeat_loc[0] < 32)):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #     if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 32):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #
        #     # Catch route threepeats that are too close together for first occurance
        #     if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 32) or
        #             (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 32)):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #     if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 32):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #
        #     # Catch cue threepeats that are too close together for first occurance
        #     if len(cue_on_repeat_loc) == 3 and (cue_on_repeat_loc[1] - cue_on_repeat_loc[0] < 32):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #     if len(cue_on_repeat_loc) == 3 and (cue_on_repeat_loc[2] - cue_on_repeat_loc[1] < 32):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #     if len(cue_off_repeat_loc) == 3 and (cue_off_repeat_loc[1] - cue_off_repeat_loc[0] < 32):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
        #     if len(cue_off_repeat_loc) == 3 and (cue_off_repeat_loc[2] - cue_off_repeat_loc[1] < 32):
        #         start_threepeat = 0
        #         goal_threepeat = 0
        #         route_threepeat = 0
        #         cue_on_threepeat = 0
        #         cue_off_threepeat = 0
        #         start_fourpeat = 0
        #         goal_fourpeat = 0
        #         route_fourpeat = 0
        #         cue_on_fourpeat = 0
        #         cue_off_fourpeat = 0
        #         route_repeat_loc = []
        #         goal_repeat_loc = []
        #         start_repeat_loc = []
        #         cue_on_repeat_loc = []
        #         cue_off_repeat_loc = []
        #         sg_pairs = []
        #         fails += 1
        #         passed = False
        #         continue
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

    def generate_sg_fixed_cue_1(list_size, ort):
        index_size = list_size * 8
        log_gui.debug('%s', index_size)
        # NE:0, SE:1, SW:2, NW:3
        goal_loc = random.randint(0, 3)
        # LL:0, RR:1, RL:2, LR:3
        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc - 1) % 4, goal_loc, 3)]
        elif ort == 'N/SE':
            sg_pairs_list = [(goal_loc, goal_loc, 0), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc + 1) % 4, goal_loc, 1)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc + 2) % 4, goal_loc, 2), (goal_loc, goal_loc, 0)]
        sg_pairs_temp = sg_pairs_list * 4

        start_repeat_limit = 2
        start_threepeat = 0
        start_fourpeat = 0
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_temp)
                sg_pairs += sg_pairs_temp.copy()
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
                if i == index_size - 4 and sg_pairs[i + 1][0] == sg_pairs[i + 2][0] and sg_pairs[i + 1][0] == \
                        sg_pairs[i + 3][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (start_fourpeat > 0 or start_threepeat > start_repeat_limit):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and ((start_repeat_loc[1] - start_repeat_loc[0]) < 16) or
                    (len(start_repeat_loc) == 2 and ((start_repeat_loc[1] - start_repeat_loc[0]) < 16))):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        log_gui.debug('fails:  %s', fails)
        log_gui.debug('Repeat loc:  %s', start_repeat_loc)
        return sg_pairs

    def generate_sg_fixed_cue_1_twist(list_size, ort):
        index_size = list_size * 8
        log_gui.debug('%s', index_size)
        # NE:0, SE:1, SW:2, NW:3
        goal_loc = random.randint(0, 3)
        # LL:0, RR:1, RL:2, LR:3
        # (start_arm, goal_loc, route_type)
        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/SE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), (goal_loc, goal_loc, 0)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), (goal_loc, goal_loc, 0)]
        sg_pairs_temp = sg_pairs_list * 4

        start_repeat_limit = 2
        start_threepeat = 0
        start_fourpeat = 0
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_temp)
                sg_pairs += sg_pairs_temp.copy()
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
                if i == index_size - 4 and sg_pairs[i + 1][0] == sg_pairs[i + 2][0] and sg_pairs[i + 1][0] == \
                        sg_pairs[i + 3][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (start_fourpeat > 0 or start_threepeat > start_repeat_limit):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and ((start_repeat_loc[1] - start_repeat_loc[0]) < 16) or
                    (len(start_repeat_loc) == 2 and ((start_repeat_loc[1] - start_repeat_loc[0]) < 16))):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        log_gui.debug('fails:  %s', fails)
        log_gui.debug('Repeat loc:  %s', start_repeat_loc)
        return sg_pairs

    def generate_sg_fixed_cue_2a(list_size, ort):
        index_size = 16 + (list_size - 1) * 6
        # NE:0, SE:1, SW:2, NW:3
        goal_loc = random.randint(0, 3)

        # LL:0, RR:1, RL:2, LR:3
        # Acquistion trials
        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc - 1) % 4, goal_loc, 3)]
        elif ort == 'N/SE':
            sg_pairs_list = [(goal_loc, goal_loc, 0), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc + 1) % 4, goal_loc, 1)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc + 2) % 4, goal_loc, 2), (goal_loc, goal_loc, 0)]
        sg_pairs_trained = sg_pairs_list * 8  # 16 trained trials to start
        sg_pairs_list = []

        # LL:0, RR:1, RL:2, LR:3
        # Detour/Novel-route trials
        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc - 1) % 4, goal_loc, 3),
                             ((goal_loc - 2) % 4, goal_loc, 2), ((goal_loc - 2) % 4, goal_loc, 2),
                             ((goal_loc - 2) % 4, goal_loc, 2), ((goal_loc - 2) % 4, goal_loc, 2)]
        elif ort == 'N/SE':
            sg_pairs_list = [(goal_loc, goal_loc, 0), ((goal_loc + 2) % 4, goal_loc, 2),
                             ((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 1) % 4, goal_loc, 1),
                             ((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 1) % 4, goal_loc, 1)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc + 1) % 4, goal_loc, 1),
                             (goal_loc, goal_loc, 0), (goal_loc, goal_loc, 0),
                             (goal_loc, goal_loc, 0), (goal_loc, goal_loc, 0)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc + 2) % 4, goal_loc, 2), (goal_loc, goal_loc, 0),
                             ((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc - 1) % 4, goal_loc, 3),
                             ((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc - 1) % 4, goal_loc, 3)]
        sg_pairs_test = sg_pairs_list

        start_threepeat_limit = 0
        start_threepeat = 0
        start_fourpeat = 0
        start_repeat_loc = []
        sg_pairs = []
        temp_item = sg_pairs_test[-1]
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            for i in range(list_size):
                if i < 1:
                    random.shuffle(sg_pairs_trained)
                    sg_pairs += sg_pairs_trained.copy()
                elif i == 1:
                    sg_pairs_test.remove(temp_item)
                    random.shuffle(sg_pairs_test)
                    sg_pairs += [temp_item] + sg_pairs_test.copy()
                    sg_pairs_test.append(temp_item)
                else:
                    random.shuffle(sg_pairs_test)
                    if sg_pairs[-6:] == sg_pairs_test:
                        passed = False
                        continue
                    else:
                        sg_pairs += sg_pairs_test.copy()

            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
                if i == index_size - 4 and sg_pairs[i + 1][0] == sg_pairs[i + 2][0] and sg_pairs[i + 1][0] == \
                        sg_pairs[i + 3][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (start_fourpeat > 0 or start_threepeat > start_threepeat_limit):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

        log_gui.debug('fails:  %s', fails)
        log_gui.debug('threepeat:  %s', start_threepeat)
        log_gui.debug('threepeat loc:  %s', start_repeat_loc)
        return sg_pairs

    def generate_sg_detour_32PLUS24(list_size, ort):
        index_size = 32 + (list_size - 1) * 6
        # NE:0, SE:1, SW:2, NW:3
        goal_loc = random.randint(0, 3)

        # LL:0, RR:1, RL:2, LR:3
        # Acquisition trials
        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc - 1) % 4, goal_loc, 3)]
        elif ort == 'N/SE':
            sg_pairs_list = [(goal_loc, goal_loc, 0), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc + 1) % 4, goal_loc, 1)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc + 2) % 4, goal_loc, 2), (goal_loc, goal_loc, 0)]
        sg_pairs_trained = sg_pairs_list * 16  # 32 trained trials to start
        sg_pairs_list = []

        # LL:0, RR:1, RL:2, LR:3
        # Detour/Novel-route trials
        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc - 1) % 4, goal_loc, 3),
                             ((goal_loc - 2) % 4, goal_loc, 2), ((goal_loc - 2) % 4, goal_loc, 2),
                             ((goal_loc - 2) % 4, goal_loc, 2), ((goal_loc - 2) % 4, goal_loc, 2)]
        elif ort == 'N/SE':
            sg_pairs_list = [(goal_loc, goal_loc, 0), ((goal_loc + 2) % 4, goal_loc, 2),
                             ((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 1) % 4, goal_loc, 1),
                             ((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 1) % 4, goal_loc, 1)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc + 1) % 4, goal_loc, 1),
                             (goal_loc, goal_loc, 0), (goal_loc, goal_loc, 0),
                             (goal_loc, goal_loc, 0), (goal_loc, goal_loc, 0)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc + 2) % 4, goal_loc, 2), (goal_loc, goal_loc, 0),
                             ((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc - 1) % 4, goal_loc, 3),
                             ((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc - 1) % 4, goal_loc, 3)]
        sg_pairs_test = sg_pairs_list

        start_threepeat_limit = 0
        start_threepeat = 0
        start_fourpeat = 0
        start_repeat_loc = []
        sg_pairs = []
        temp_item = sg_pairs_test[-1]
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            for i in range(list_size):
                if i < 1:
                    random.shuffle(sg_pairs_trained)
                    sg_pairs += sg_pairs_trained.copy()
                elif i == 1:
                    sg_pairs_test.remove(temp_item)
                    random.shuffle(sg_pairs_test)
                    sg_pairs += [temp_item] + sg_pairs_test.copy()
                    sg_pairs_test.append(temp_item)
                else:
                    random.shuffle(sg_pairs_test)
                    if sg_pairs[-6:] == sg_pairs_test:
                        passed = False
                        continue
                    else:
                        sg_pairs += sg_pairs_test.copy()

            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
                if i == index_size - 4 and sg_pairs[i + 1][0] == sg_pairs[i + 2][0] and sg_pairs[i + 1][0] == \
                        sg_pairs[i + 3][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (start_fourpeat > 0 or start_threepeat > start_threepeat_limit):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

        log_gui.debug('fails:  %s', fails)
        log_gui.debug('threepeat:  %s', start_threepeat)
        log_gui.debug('threepeat loc:  %s', start_repeat_loc)
        return sg_pairs

    def generate_sg_fixed_cue_2a_twist(list_size, ort):
        index_size = 16 + (list_size - 1) * 6
        # NE:0, SE:1, SW:2, NW:3
        goal_loc = random.randint(0, 3)

        # LL:0, RR:1, RL:2, LR:3
        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/SE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), (goal_loc, goal_loc, 0)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), (goal_loc, goal_loc, 0)]
        sg_pairs_trained = sg_pairs_list * 8  # 16 trained trials to start

        sg_pairs_list = []
        # LL:0, RR:1, RL:2, LR:3
        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 2) % 4, goal_loc, 2),
                             ((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc - 1) % 4, goal_loc, 3),
                             ((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc - 1) % 4, goal_loc, 3)]
        elif ort == 'N/SE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 2) % 4, goal_loc, 2),
                             (goal_loc, goal_loc, 0), (goal_loc, goal_loc, 0),
                             (goal_loc, goal_loc, 0), (goal_loc, goal_loc, 0)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), (goal_loc, goal_loc, 0),
                             ((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 1) % 4, goal_loc, 1),
                             ((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 1) % 4, goal_loc, 1)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), (goal_loc, goal_loc, 0),
                             ((goal_loc - 2) % 4, goal_loc, 2), ((goal_loc - 2) % 4, goal_loc, 2),
                             ((goal_loc - 2) % 4, goal_loc, 2), ((goal_loc - 2) % 4, goal_loc, 2)]
        sg_pairs_test = sg_pairs_list

        start_threepeat_limit = 0
        start_threepeat = 0
        start_fourpeat = 0
        start_repeat_loc = []
        sg_pairs = []
        temp_item = sg_pairs_test[-1]
        passed = False
        fails = 0

        while not passed:
            log_gui.debug('looping')
            passed = True
            sg_pairs.clear()
            for i in range(list_size):
                if i < 1:
                    random.shuffle(sg_pairs_trained)
                    sg_pairs += sg_pairs_trained.copy()
                elif i == 1:
                    sg_pairs_test.remove(temp_item)
                    random.shuffle(sg_pairs_test)
                    sg_pairs += [temp_item] + sg_pairs_test.copy()
                    sg_pairs_test.append(temp_item)
                else:
                    random.shuffle(sg_pairs_test)
                    if sg_pairs[-6:] == sg_pairs_test:
                        passed = False
                        continue
                    else:
                        sg_pairs += sg_pairs_test.copy()

            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
                if i == index_size - 4 and sg_pairs[i + 1][0] == sg_pairs[i + 2][0] and sg_pairs[i + 1][0] == \
                        sg_pairs[i + 3][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (start_fourpeat > 0 or start_threepeat > start_threepeat_limit):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

        log_gui.debug('fails:  %s', fails)
        log_gui.debug('threepeat:  %s', start_threepeat)
        log_gui.debug('threepeat loc:  %s', start_repeat_loc)
        return sg_pairs

    def generate_sg_fixed_cue_2b(list_size, ort):
        # NE:0, SE:1, SW:2, NW:3
        goal_loc = random.randint(0, 3)
        # LL:0, RR:1, RL:2, LR:3
        if ort == 'N/NE':
            sg_pairs_list = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc - 1) % 4, goal_loc, 3),
                             ((goal_loc - 2) % 4, goal_loc, 2)]
        elif ort == 'N/SE':
            sg_pairs_list = [(goal_loc, goal_loc, 0), ((goal_loc + 2) % 4, goal_loc, 2),
                             ((goal_loc + 1) % 4, goal_loc, 1)]
        elif ort == 'N/SW':
            sg_pairs_list = [((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc + 1) % 4, goal_loc, 1),
                             (goal_loc, goal_loc, 0)]
        elif ort == 'N/NW':
            sg_pairs_list = [((goal_loc + 2) % 4, goal_loc, 2), (goal_loc, goal_loc, 0),
                             ((goal_loc - 1) % 4, goal_loc, 3)]
        sg_pairs_temp = sg_pairs_list * 4

        start_repeat_limit = 3
        start_threepeat = 0
        start_fourpeat = 0
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_temp)
                sg_pairs += sg_pairs_temp.copy()
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (start_fourpeat > 0 or start_threepeat > start_repeat_limit):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 16) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 16)):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        return sg_pairs

    def generate_sg_fixed_cue_3(list_size, ort):
        # NE:0, SE:1, SW:2, NW:3
        goal_loc = random.randint(0, 3)
        # LL:0, RR:1, RL:2, LR:3
        if goal_loc == 0:
            sg_pairs_list = [(0, goal_loc, 0), (1, goal_loc, 1), (2, goal_loc, 2), (3, goal_loc, 3)]
        elif goal_loc == 1:
            sg_pairs_list = [(0, goal_loc, 3), (1, goal_loc, 0), (2, goal_loc, 1), (3, goal_loc, 2)]
        elif goal_loc == 2:
            sg_pairs_list = [(0, goal_loc, 2), (1, goal_loc, 3), (2, goal_loc, 0), (3, goal_loc, 1)]
        elif goal_loc == 3:
            sg_pairs_list = [(0, goal_loc, 1), (1, goal_loc, 2), (2, goal_loc, 3), (3, goal_loc, 0)]

        sg_pairs_temp = sg_pairs_list * 4

        start_repeat_limit = 3
        start_threepeat = 0
        start_fourpeat = 0
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            for _ in range(list_size):
                random.shuffle(sg_pairs_temp)
                sg_pairs += sg_pairs_temp.copy()
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (start_fourpeat > 0 or start_threepeat > start_repeat_limit):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 16) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 16)):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        return sg_pairs

    # This function just use the training from the first two routes and the a detour with the cue above the startarm
    def generate_sg_fixed_cue_3a(list_size, ort):
        # NE:0, SE:1, SW:2, NW:3
        goal_loc = random.randint(0, 3)
        # LL:0, RR:1, RL:2, LR:3
        if ort == 'N/NE':
            sg_pairs_temp = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc - 1) % 4, goal_loc, 3)]
        elif ort == 'N/SE':
            sg_pairs_temp = [(goal_loc, goal_loc, 0), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/SW':
            sg_pairs_temp = [((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc + 1) % 4, goal_loc, 1)]
        elif ort == 'N/NW':
            sg_pairs_temp = [((goal_loc + 2) % 4, goal_loc, 2), (goal_loc, goal_loc, 0)]
        sg_pairs_warmup = sg_pairs_temp * 4
        if ort == 'N/NE':
            sg_pairs_detour = [((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc - 1) % 4, goal_loc, 3),
                               (goal_loc, goal_loc, 0), (goal_loc, goal_loc, 0),
                               (goal_loc, goal_loc, 0), (goal_loc, goal_loc, 0)]
        elif ort == 'N/SE':
            sg_pairs_detour = [(goal_loc, goal_loc, 0), ((goal_loc + 2) % 4, goal_loc, 2),
                               ((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc - 1) % 4, goal_loc, 3),
                               ((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc - 1) % 4, goal_loc, 3)]
        elif ort == 'N/SW':
            sg_pairs_detour = [((goal_loc - 1) % 4, goal_loc, 3), ((goal_loc + 1) % 4, goal_loc, 1),
                               ((goal_loc + 2) % 4, goal_loc, 2), ((goal_loc + 2) % 4, goal_loc, 2),
                               ((goal_loc + 2) % 4, goal_loc, 2), ((goal_loc + 2) % 4, goal_loc, 2)]
        elif ort == 'N/NW':
            sg_pairs_detour = [((goal_loc + 2) % 4, goal_loc, 2), (goal_loc, goal_loc, 0),
                               ((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 1) % 4, goal_loc, 1),
                               ((goal_loc + 1) % 4, goal_loc, 1), ((goal_loc + 1) % 4, goal_loc, 1)]

        start_repeat_limit = 3
        start_threepeat = 0
        start_fourpeat = 0
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            # Create Full List
            for i in range(list_size):
                if i < 2:
                    random.shuffle(sg_pairs_warmup)
                    sg_pairs += sg_pairs_warmup.copy()
                elif i >= 2:
                    random.shuffle(sg_pairs_detour)
                    sg_pairs += sg_pairs_detour.copy()

            # Check list for unwanted repeats
            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (start_fourpeat > 0 or start_threepeat > start_repeat_limit):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 16) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 16)):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                start_threepeat = 0
                start_fourpeat = 0
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

        return sg_pairs

    def generate_sg_rotate_detour_1a(list_size, ort):
        if ort == 'N/NE' or ort == 'N/SW':
            sg_pairs_list_warmup = [(i, (i + 1) % 4, 0) for i in range(4)] + [(i, (i - 1) % 4, 2) for i in range(4)]
        else:
            sg_pairs_list_warmup = [(i, i, 0) for i in range(4)] + [(i, (i + 2) % 4, 2) for i in range(4)]

        if ort == 'N/NW':
            # Third index: LL = 0, LR = 1, RL =2
            sg_pairs_list_test_detour = [(i, (j + i) % 4, j) for i in range(4) for j in [1]]
            sg_pairs_list_test_train = [(i, (j + i) % 4, j) for i in range(4) for j in [0, 2]]
            random.shuffle(sg_pairs_list_test_train)
        elif ort == 'N/NE':
            # Third index:  LR= 0, RL = 1, RR =2
            sg_pairs_list_test_detour = [(i, (j + i + 1) % 4, j) for i in range(4) for j in [1]]
            sg_pairs_list_test_train = [(i, (j + i + 1) % 4, j) for i in range(4) for j in [0, 2]]
            random.shuffle(sg_pairs_list_test_train)
        elif ort == 'N/SE':
            # Third index:  RL= 0, RR = 1, LL =2
            sg_pairs_list_test_detour = [(i, (j + i + 2) % 4, j) for i in range(4) for j in [1]]
            sg_pairs_list_test_train = [(i, (j + i + 2) % 4, j) for i in range(4) for j in [0, 2]]
            random.shuffle(sg_pairs_list_test_train)
        elif ort == 'N/SW':
            # Third index:  RR= 0, LL = 1, LR =2
            sg_pairs_list_test_detour = [(i, (j + i + 3) % 4, j) for i in range(4) for j in [1]]
            sg_pairs_list_test_train = [(i, (j + i + 3) % 4, j) for i in range(4) for j in [0, 2]]
            random.shuffle(sg_pairs_list_test_train)

        start_repeat_limit = 3
        goal_repeat_limit = 3
        route_repeat_limit = 3
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            sg_pairs_list_test_train_cp = sg_pairs_list_test_train.copy()
            for i in range(list_size):
                if i < 2:
                    random.shuffle(sg_pairs_list_warmup)
                    sg_pairs += sg_pairs_list_warmup.copy()
                else:
                    sg_pairs_list_test = sg_pairs_list_test_detour + [sg_pairs_list_test_train_cp.pop(),
                                                                      sg_pairs_list_test_train_cp.pop()]
                    random.shuffle(sg_pairs_list_test)
                    sg_pairs += sg_pairs_list_test.copy()

            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 16) or
                    (len(route_repeat_loc) == 2 and route_repeat_loc[1] - route_repeat_loc[0] < 16)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 16):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 16) or
                    (len(goal_repeat_loc) == 2 and goal_repeat_loc[1] - goal_repeat_loc[0] < 16)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 16):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 16) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 16)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        # return sg_pairs, fails, [(start_threepeat, start_repeat_loc), (goal_threepeat, goal_repeat_loc),
        #                          (route_threepeat, route_repeat_loc)]
        return sg_pairs

    def generate_sg_rotate_detour_1b(list_size, ort):
        if ort == 'N/NE' or ort == 'N/SW':
            sg_pairs_list_warmup = [(i, (i + 1) % 4, 0) for i in range(4)] + [(i, (i - 1) % 4, 2) for i in range(4)]
        else:
            sg_pairs_list_warmup = [(i, i, 0) for i in range(4)] + [(i, (i + 2) % 4, 2) for i in range(4)]

        if ort == 'N/NW':
            # Third index: LL = 0, LR = 1, RL =2
            sg_pairs_list_test_detour = [(i, (j + i) % 4, j) for i in range(4) for j in [1]]
            sg_pairs_list_test_train_a = [(i, (j + i) % 4, j) for i in range(4) for j in [0, 2]]
            sg_pairs_list_test_train_b = [(i, (j + i) % 4, j) for i in range(4) for j in [0, 2]]
            random.shuffle(sg_pairs_list_test_train_a)
            random.shuffle(sg_pairs_list_test_train_b)
        elif ort == 'N/NE':
            # Third index:  LR= 0, RL = 1, RR =2
            sg_pairs_list_test_detour = [(i, (j + i + 1) % 4, j) for i in range(4) for j in [1]]
            sg_pairs_list_test_train_a = [(i % 4, (j + i + 1) % 4, j % 4) for i in range(8) for j in [2]]
            sg_pairs_list_test_train_b = [(i % 4, (j + i + 1) % 4, j % 4) for i in range(8) for j in [2]]
            random.shuffle(sg_pairs_list_test_train_a)
            random.shuffle(sg_pairs_list_test_train_b)
        elif ort == 'N/SE':
            # Third index:  RL= 0, RR = 1, LL =2
            sg_pairs_list_test_detour = [(i, (j + i + 2) % 4, j) for i in range(4) for j in [1]]
            sg_pairs_list_test_train_a = [(i, (j + i + 2) % 4, j) for i in range(4) for j in [0, 2]]
            sg_pairs_list_test_train_b = [(i, (j + i + 2) % 4, j) for i in range(4) for j in [0, 2]]
            random.shuffle(sg_pairs_list_test_train_a)
            random.shuffle(sg_pairs_list_test_train_b)
        elif ort == 'N/SW':
            # Third index:  RR= 0, LL = 1, LR =2
            sg_pairs_list_test_detour = [(i, (j + i + 3) % 4, j) for i in range(4) for j in [1]]
            sg_pairs_list_test_train_a = [(i, (j + i + 3) % 4, j) for i in range(4) for j in [0, 2]]
            sg_pairs_list_test_train_b = [(i, (j + i + 3) % 4, j) for i in range(4) for j in [0, 2]]
            random.shuffle(sg_pairs_list_test_train_a)
            random.shuffle(sg_pairs_list_test_train_b)

        start_repeat_limit = 3
        goal_repeat_limit = 3
        route_repeat_limit = 3
        start_threepeat = 0
        goal_threepeat = 0
        route_threepeat = 0
        start_fourpeat = 0
        goal_fourpeat = 0
        route_fourpeat = 0
        route_repeat_loc = []
        goal_repeat_loc = []
        start_repeat_loc = []
        sg_pairs = []
        passed = False
        fails = 0
        while not passed:
            passed = True
            sg_pairs.clear()
            sg_pairs_list_test_train_a_cp = sg_pairs_list_test_train_a.copy()
            sg_pairs_list_test_train_b_cp = sg_pairs_list_test_train_b.copy()
            random.shuffle(sg_pairs_list_test_train_a_cp)
            random.shuffle(sg_pairs_list_test_train_b_cp)
            for i in range(list_size):
                sg_pairs_list_test = sg_pairs_list_test_detour + [sg_pairs_list_test_train_a_cp.pop(),
                                                                  sg_pairs_list_test_train_b_cp.pop(),
                                                                  sg_pairs_list_test_train_a_cp.pop(),
                                                                  sg_pairs_list_test_train_b_cp.pop()
                                                                  ]

                random.shuffle(sg_pairs_list_test)
                sg_pairs += sg_pairs_list_test.copy()

            for i, sgp in enumerate(sg_pairs[0:-3]):
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2] and sgp[2] == sg_pairs[i + 3][2]:
                    route_fourpeat += 1
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1] and sgp[1] == sg_pairs[i + 3][1]:
                    goal_fourpeat += 1
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0] and sgp[0] == sg_pairs[i + 3][0]:
                    start_fourpeat += 1
                if sgp[2] == sg_pairs[i + 1][2] and sgp[2] == sg_pairs[i + 2][2]:
                    route_threepeat += 1
                    route_repeat_loc.append(i)
                if sgp[1] == sg_pairs[i + 1][1] and sgp[1] == sg_pairs[i + 2][1]:
                    goal_threepeat += 1
                    goal_repeat_loc.append(i)
                if sgp[0] == sg_pairs[i + 1][0] and sgp[0] == sg_pairs[i + 2][0]:
                    start_threepeat += 1
                    start_repeat_loc.append(i)
            # Catch four repeats or over threepeat limit
            if (route_fourpeat > 0 or goal_fourpeat > 0 or start_fourpeat > 0 or
                    route_threepeat > route_repeat_limit or
                    goal_threepeat > goal_repeat_limit or
                    start_threepeat > start_repeat_limit):
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(route_repeat_loc) == 3 and (route_repeat_loc[1] - route_repeat_loc[0] < 16) or
                    (len(route_repeat_loc) == 2 and route_repeat_loc[1] - route_repeat_loc[0] < 16)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(route_repeat_loc) == 3 and (route_repeat_loc[2] - route_repeat_loc[1] < 16):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(goal_repeat_loc) == 3 and (goal_repeat_loc[1] - goal_repeat_loc[0] < 16) or
                    (len(goal_repeat_loc) == 2 and goal_repeat_loc[1] - goal_repeat_loc[0] < 16)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(goal_repeat_loc) == 3 and (goal_repeat_loc[2] - goal_repeat_loc[1] < 16):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue

            # Catch route threepeats that are too close together for first occurance
            if (len(start_repeat_loc) == 3 and (start_repeat_loc[1] - start_repeat_loc[0] < 16) or
                    (len(start_repeat_loc) == 2 and start_repeat_loc[1] - start_repeat_loc[0] < 16)):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
            if len(start_repeat_loc) == 3 and (start_repeat_loc[2] - start_repeat_loc[1] < 16):
                sg_pairs = []
                route_threepeat = 0
                goal_threepeat = 0
                start_threepeat = 0
                start_fourpeat = 0
                goal_fourpeat = 0
                route_fourpeat = 0
                route_repeat_loc = []
                goal_repeat_loc = []
                start_repeat_loc = []
                fails += 1
                passed = False
                continue
        # return sg_pairs, fails, [(start_threepeat, start_repeat_loc), (goal_threepeat, goal_repeat_loc),
        #                          (route_threepeat, route_repeat_loc)]
        return sg_pairs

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
        sg_pairs = generate_sg_differentiate_1(4, cue_goal_index)
    elif pair_type == 'Diff LGT 2a':
        sg_pairs = generate_sg_differentiate_2a(6, cue_goal_index)
    elif pair_type == 'Diff LGT 2b':
        sg_pairs = generate_sg_differentiate_2b(4, cue_goal_index)
    elif pair_type == 'Diff LGT 3a':
        sg_pairs = generate_sg_discrimination_3a(3, cue_goal_index)
    elif pair_type == 'Diff LGT 3b':
        sg_pairs = generate_sg_discrimination_3b(2, cue_goal_index)
    elif pair_type == 'Diff LGT 4':
        sg_pairs = generate_sg_discrimination_4(3)
    elif pair_type == 'Diff LGT Switch':
        sg_pairs = generate_sg_discrimination_4(4)
    elif pair_type == 'Diff LGT Cue Delay':
        sg_pairs = generate_sg_discrimination_cue_delay(2)
    elif pair_type == 'Diff LGT All Cue Delay':
        sg_pairs = generate_sg_discrimination_all_cue_delay(3)
    elif pair_type == 'Diff LGT Split Cue Delay':
        sg_pairs = generate_sg_discrimination_split_cue_delay(4)
    elif pair_type == 'Diff LGT Cue Delay 1a':
        sg_pairs = generate_sg_differentiate_cue_delay_1a(6, cue_goal_index)
    elif pair_type == 'Diff LGT Cue Delay 1b':
        sg_pairs = generate_sg_differentiate_cue_delay_1b(4, cue_goal_index)
    elif pair_type in ['Fixed Cue 1', 'Fixed Cue 1 Imaging',
                       'Fixed Cue On 1 Imaging']:  # Add new detour name here for beggining of detour trials
        sg_pairs = generate_sg_fixed_cue_1(4, cue_goal_index)
    elif pair_type in ['Fixed Cue On-Off Imaging']:
        sg_pairs = generate_sg_fixed_cue_1(10, cue_goal_index)
    elif pair_type in ['Fixed Cue 1 Twist', 'Fixed No Cue Twist']:
        sg_pairs = generate_sg_fixed_cue_1_twist(4, cue_goal_index)
    elif pair_type in ['Fixed Cue Novel Route Twist']:
        sg_pairs = generate_sg_fixed_cue_2a_twist(5, cue_goal_index)
    elif pair_type == 'Fixed Cue 2b':
        sg_pairs = generate_sg_fixed_cue_2b(4, cue_goal_index)
    elif pair_type in ['Fixed Cue 2a']:  # These are novel foute/detour sessions
        sg_pairs = generate_sg_fixed_cue_2a(5, cue_goal_index)
    elif pair_type == 'Fixed Cue 3':
        sg_pairs = generate_sg_fixed_cue_3(3, cue_goal_index)
    elif pair_type in ['Fixed Cue 3a', 'Fixed Cue 3a Imaging']:
        sg_pairs = generate_sg_fixed_cue_3a(6, cue_goal_index)
    elif pair_type in ['Fixed Cue Switch', 'Fixed Cue Switch Imaging', 'Fixed Cue On Switch Imaging']:
        sg_pairs = generate_sg_fixed_cue_1(10, cue_goal_index)
    elif pair_type in ['Fixed Cue Switch Twist']:
        sg_pairs = generate_sg_fixed_cue_1_twist(10, cue_goal_index)
    elif pair_type in ['Dark Train', 'Fixed No Cue', 'Fixed No Cue Imaging']:
        sg_pairs = generate_sg_fixed_cue_1(4, cue_goal_index)
    elif pair_type in ['Fixed Cue Rotate', 'Fixed Cue Rotate Imaging']:
        sg_pairs = generate_sg_differentiate_1(2, cue_goal_index)
    elif pair_type in ['Fixed Cue Rotate Twist']:
        sg_pairs = generate_sg_differentiate_1_twist(2, cue_goal_index)
    elif pair_type in ['Dark Detour', 'Dark Detour No Cue', 'Fixed No Cue Detour']:
        sg_pairs = generate_sg_fixed_cue_2a(5, cue_goal_index)
    elif pair_type in ['Fixed No Cue Detour Imaging','Fixed Cue 2a Imaging','Fixed Cue On 2a Imaging']:
        sg_pairs = generate_sg_detour_32PLUS24(5, cue_goal_index)
    elif pair_type in ['Dark Reverse', 'Fixed No Cue Switch', 'Fixed No Cue Switch Imaging']:
        sg_pairs = generate_sg_fixed_cue_1(10, cue_goal_index)
    elif pair_type in ['Rotate Train', 'Rotate Train Imaging']:
        sg_pairs = generate_sg_differentiate_1(4, cue_goal_index)
    elif pair_type in ['Rotate Detour', 'Rotate Detour Imaging']:
        sg_pairs = generate_sg_fixed_cue_2a(5, cue_goal_index)
    elif pair_type in ['Rotate Detour Moving', 'Rotate Detour Moving Imaging']:
        sg_pairs = generate_sg_rotate_detour_1a(6, cue_goal_index)
    elif pair_type in ['Rotate Detour 1b Moving', 'Rotate Detour 1b Moving Imaging']:
        sg_pairs = generate_sg_rotate_detour_1b(4, cue_goal_index)
    elif pair_type in ['Rotate Reverse', 'Rotate Reverse Imaging']:
        sg_pairs = generate_sg_differentiate_1(10, cue_goal_index)
    elif pair_type == 'predetour':
        sg_pairs = generate_sg_predetour(cue_goal_index, goal_location=goal_location)
    elif pair_type == 'None':
        sg_pairs = None
    else:
        pass

    return sg_pairs
