# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT

"""Check which clippers receive a control move in a two-node drive."""

import unittest
from array import array
from unittest.mock import Mock

import audiocore
from audioeffects import Fuzz, Saturation


class TestDrive(unittest.TestCase):
    def build(self, cls, **options):
        source = audiocore.RawSample(array("h", bytes(1024)),
                                     sample_rate=48000, channel_count=2)
        effect = cls.create(source, 48000, **options)
        self.addCleanup(effect.deinit)
        return effect

    def test_lean_clipper_tracks_bias_without_reloading_an_unchanged_curve(self):
        effect = self.build(Saturation, oversample=4)
        for node in (effect._shaper, effect._lean):
            node.set = Mock(wraps=node.set)
        for value in (90, 90, 64):
            effect.set_macro(Saturation.MACRO_LABELS.index("Bias"), value)
        moves = effect._shaper.set.call_args_list
        self.assertEqual(effect._lean.set.call_args_list, moves)
        self.assertEqual(sum("curve" in move.kwargs for move in moves), 2)

    def test_cascade_shares_bias_but_only_drives_the_first_clipper(self):
        effect = self.build(Fuzz, character="cascade")
        for node in effect._shapers:
            node.set = Mock(wraps=node.set)
        effect.set_macro(Fuzz.MACRO_LABELS.index("Bias"), 90)
        first, second = effect._shapers
        self.assertIn("pre_gain", first.set.call_args.kwargs)
        second.set.assert_called_once_with(bias=first.set.call_args.kwargs["bias"])
