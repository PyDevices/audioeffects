# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT

"""The cost tool's Phase 5 additions (housekeeping, 2026-09-28).

`tools/measure_effect_cost.py` is a board tool and its timings are not
desktop facts, so this checks only what the desktop can: the two new palette
rows render what the boards rendered, and an effect target finds the palette
row it is measured beside without importing anything to do it.
"""

import os
import sys
import unittest
from array import array
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tools import measure_effect_cost as m                  # noqa: E402


def digest(key):
    probe = m.Probe()
    output, extras, keep = m.resolve("node:" + key)(probe)
    value = m._warm(output, extras, True)[0]
    del keep
    return value


class FrameCounts(unittest.TestCase):
    def test_sample_views_do_not_halve_the_frame_count(self):
        samples = array("h", [100, -100] * m.BLOCK_FRAMES)
        source = m.audiocore.RawSample(samples, channel_count=2,
                                       sample_rate=m.SAMPLE_RATE)
        self.addCleanup(source.deinit)
        with patch.object(m, "audiocore") as core, patch.object(m, "MIN_WALL_S", 0):
            core.get_buffer.return_value = (1, memoryview(samples))
            _, _, frames, pulls, _ = m._warm(source, (), False, blocks=1)
            with self.subTest(phase="warm"):
                self.assertEqual((frames, pulls), (m.BLOCK_FRAMES, 1))
            _, frames, pulls = m._timed(source, ())
            with self.subTest(phase="timed"):
                self.assertEqual(frames, pulls * m.BLOCK_FRAMES)


class TheNewRows(unittest.TestCase):
    def test_feedback_09_is_the_row_the_boards_took(self):
        # Both boards and both desktop legs rendered this at audiodsp
        # v0.6.2; at v0.6.1 it
        # was d9fb49a51cd7379a, which is why the row exists.
        self.assertEqual(digest("audiospace.FeedbackDelay@fb0.9"),
                         "3b76320cb19450a8")
        # The 0.45 row renders other bytes; a 0.9 row that fell back to it
        # would be red here.
        self.assertEqual(digest("audiospace.FeedbackDelay"),
                         "a6abc903a9e8e073")

    def test_the_damping_row_turns_the_loop_low_pass_on(self):
        # The +options row runs the loop shifter (loop_semitones 12, a
        # 25 ms window), so audiodsp v0.6.6's two shifter fixes move it: the
        # band limit on the upward pass and the splice that matches a chord
        # as a chord each change its bytes, and both together give these.
        # Before v0.6.6 it was e7a07359012d7a8e, and 9e06dd6c5d8a2f38 with
        # damping. The base and fb0.9 rows run no shifter and did not move.
        # audiodsp#284, a splice that nothing near fits searching on out to
        # a whole window, moved both again; they were 7dfa014ed463ea16 and
        # 101319c53132701d before it.
        options = digest("audiospace.FeedbackDelay@options")
        self.assertEqual(options, "845477cccfdef016")
        self.assertEqual(digest("audiospace.FeedbackDelay@options+damping"),
                         "181eec0ad19eae28")


class TheBesideRow(unittest.TestCase):
    def test_a_class_target_names_its_class(self):
        for target, name in (
                ("rebuilt:DigitalDelay@5", "DigitalDelay"),
                ("effect:SlapbackDelay#3", "SlapbackDelay"),
                ("rebuilt:Fuzz@ch-cascade@os2@4", "Fuzz"),
                ("DigitalDelay", "DigitalDelay"),
                ("source", None),
                ("node:audiospace.FeedbackDelay", None),
                ("audiospace.FeedbackDelay@options", None)):
            self.assertEqual(m._class_name(target), name, target)

    def test_every_named_row_is_a_node_row(self):
        for name, key in m.BESIDE.items():
            self.assertIn(key, m.NODES, name)
            self.assertIs(m.resolve("node:" + key), m.NODES[key])
        self.assertEqual(m.BESIDE["DigitalDelay"],
                         "audiospace.FeedbackDelay@options")
        self.assertEqual(m.BESIDE["SlapbackDelay"],
                         "audiospace.FeedbackDelay@options")
        with self.assertRaises(ValueError):
            m.resolve("node:audiospace.FeedbackDelay@nosuchrow")


if __name__ == "__main__":
    unittest.main()
