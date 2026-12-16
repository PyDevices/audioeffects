# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT

"""`LowPass` - the two-pole analog prototype every synth and console
low-pass is a version of, digitised without losing its tail.

The player's text is the class docstring; the `CLAIMS` table in the
class's test file ties its claim sentences to tests.
"""

# Design notes, moved from the module docstring.
#
# Rebuilt from scratch for the effects program's Phase 2 against
# its dossier. The old `eq.py:LowPass` is not consulted except
# for the seven defects the dossier's section 7 names.
#
# **Where those two sentences stop being exact.** The Phase 2 gate audit
# (2026-09-07) disconfirmed four of the five traits off the point they were
# measured at, and the evidence pack's section 1 carries each with its cause.
# In a player's terms:
#
# * **The corner gain is the resonance to 0.05 dB everywhere except the bottom
#   of the Frequency knob at the top of the Resonance knob, at 24 dB/oct.** At
#   f0 20 Hz, Q 16, 24 dB/oct the corner stands **0.44 dB low** (0.09 dB at
#   31.5 Hz, inside the bar by 40 Hz). The cause is float32 coefficients at a
#   pole that close to z = 1, not the design; the same reading comes off the
#   built sections' own coefficients with no audio in the loop. It is a
#   quarter-decibel on a peak 24 dB tall - it does not change what the filter
#   is for, and it is written here because a trait that says "exactly" has to
#   say where.
# * **The shape is one curve at every corner from 31.5 Hz up. Below 25 Hz it
#   is not**, by 0.079 dB between 20 and 25 Hz against a 0.05 bar - same
#   cause, and it gets worse rather than better on a board where `mp_float_t`
#   is single.
# * **"Rings for Q periods" is a 12 dB/oct statement, below about a sixth of
#   the sample rate.** Above 12 kHz at 48 kHz the ring measured in periods of
#   f0 stretches (2.75 periods at Q 2, against a 1.60-2.50 band), because the
#   decay is set by the warped pole and f0 is not it. At 24 dB/oct the ring is
#   **1.36x the Resonance number at Q 2 rising to 1.71x at Q 16** - measured
#   2.74 / 6.54 / 13.49 / 27.42 periods at 500 Hz, 48 kHz - so it is longer
#   than the knob says at every Q and the knob is not a period count at that
#   slope. (The evidence pack's independent record calls this "a uniform
#   1.85x"; its own numbers, which reproduce exactly, do not say that, and the
#   correction is in the pack.)
# * **Rate-honest to 0.1 dB of the closed form everywhere except that same
#   corner**: f0 20 Hz, Q 16, 24 dB/oct reads 0.378 dB out at 48 kHz and
#   0.293 dB at 44.1 kHz, and 0.008 dB at 22.05 kHz. The failure is
#   rate-dependent because the warp is smallest at a low corner.
#
# The one trait that survived an independent refutation is the roll-off:
# **-12.03 dB/oct on the warped axis, unity at DC, at every corner and every
# rate** - swept over the whole Frequency travel it is within **0.0104 dB** of
# its 0.05 dB bar.
#
# **Portability tier: audiodsp** (`REQUIRES = ("audiotone",)`). Both filter
# sections and the trim are `audiotone.Biquad` - float state, and a tail
# that reaches exact zero. The ported `synthio.Biquad` cannot: a `LowPass` at
# 100 Hz parks on 1 LSB of DC and a 40 Hz one at Q 8 on 4 LSB, and they hold
# it for ever (audiodsp#23, dossier A3 and A14), which is Tier 1's first
# invariant failing at exactly the corners this class is for. That is the
# dossier's section 8 question 1, settled here for this class.
#
# **Cost.** Three sections, always built - and *all three run whatever their
# `mix` is*: `audiodsp_filter_f32.c:216-241` has no branch on `mix`, so a
# section left as a wire costs what a working section costs. Measured on the
# boards 2026-09-07: **5.6 % of one stereo block's real-time deadline on the
# ESP32-P4 and 9.6 % on the S3**, against a dossier budget of 1.5 % / 5 %.
# **Over budget on both, and there is no `" - lean"` patch**: the class has no
# macro that removes a section, and measured across every setting its surface
# can reach the desktop cost moves less than the same setting moves between
# passes (0.013 ms/block against 0.016-0.022). It still runs in real time on both
# boards with room to spare - the budget was instruction-count arithmetic that
# could not see a node graph's per-block Python, and it is the budget that is
# being contested, not the class's fitness for use.
#
# **Latency: zero samples, at every setting and every rate.** Every section is
# a recursive biquad reading no sample it has not been given. No option on
# this class adds a lookahead, a partition or a window, so there is no
# latency-adding option to default off and none to name in milliseconds.
#
# `capabilities = ()`: nothing in a low-pass is measured in beats - its two
# controls are hertz and a dimensionless Q - and this class never reads
# `self._transport()`.
#
# **Mix, and what it means at 24 dB/oct.** Mix is the section-level crossfade
# `audiotone.Biquad` already has, set on every section at once. At 0 every section
# writes its input sample back unchanged, so the whole class is a byte-exact
# wire (measured: a three-section chain at `mix=0` hashes to the source's own
# digest). At 1 it is the full cascade. In between, at 12 dB/oct it is exactly
# the dry/wet blend it reads as; at 24 dB/oct it is that blend applied to each
# of the two sections in turn, which is a smooth walk from wire to cascade but
# is not one half of the fourth-order response. The alternative - a splitter
# and a mixer around the pair - costs two more nodes and would put an int16
# sum on the dry path, so it is not taken; the honest sentence is here
# instead.

VENDOR = "PyDevices"

from . import _component
import audioeffects._pass_filter as _pass_filter

audiotone = _pass_filter.audiotone


#: The fourth-order Butterworth Q pair. At 24 dB/oct the first section holds
#: the lower one fixed and the resonance rides the second alone, so that
#: `|H(f0)|` is the product `0.5412 * 1.3066 * Q/0.7071 = Q` - the same
#: reading of the Resonance knob at both slopes. Scaling *both* Qs would
#: square it (Resonance 2 would stand +15 dB up rather than +6) and T1 would
#: hold at one slope and not the other. Measured, both slopes, Q 0.5 to 16:
#: within 0.001 dB of 20*log10(Q) **at f0 1 kHz**. Swept over the whole
#: Frequency travel by the gate audit it holds to 0.011 dB at 12 dB/oct and
#: leaves the bar at 24 dB/oct only at f0 20-31.5 Hz with Q 16 (worst
#: -0.2717 dB).
BUTTERWORTH_LOW = _pass_filter.BUTTERWORTH_LOW
BUTTERWORTH_HIGH = _pass_filter.BUTTERWORTH_HIGH

#: The Q at which the pair above is exactly Butterworth, and the resonance
#: the panel's own "flat" position stands for.
FLAT_Q = _pass_filter.FLAT_Q

#: The clamp in `audiotone.Biquad` (`AUDIODSP_FILTER_F32_MIN_Q` / `MAX_Q`),
#: mirrored because the module does not export it. Resonance 16 at
#: 24 dB/oct asks for 29.56, which is inside it.
MIN_Q = _pass_filter.MIN_Q
MAX_Q = _pass_filter.MAX_Q

#: The trim is one high shelf at a subsonic corner, which is a broadband
#: gain everywhere above it: no node on the palette gives gain above unity
#: (`MixerVoice.level` clamps to 0..1, `audioutility.Multiply` only
#: attenuates), and there is no route from Python to a biquad's `b`
#: coefficients, so the shelf is how a low-pass gets its make-up. Measured
#: on this node at 48 000 / 44 100 / 22 050 Hz and -12/-6/+6/+12 dB: flat to
#: 0.010 dB from 50 Hz to 15 kHz, 0.100 dB worst at 20 Hz. A 10 Hz corner
#: reads 0.95 dB out at 20 Hz, which is why the corner is 5.
TRIM_CORNER_HZ = _pass_filter.TRIM_CORNER_HZ
TRIM_Q = _pass_filter.TRIM_Q

#: A trim under this is built as a wire rather than a pass of arithmetic
#: that must come back byte-identical. MIDI 64 is the exact centre of a
#: BIPOLAR span since audiocomponents#87, so the detent itself is 0.000 dB;
#: what this floor still covers is the codes either side of it.
FLAT_DB = _pass_filter.FLAT_DB


class LowPass(_pass_filter._PassFilter):
    """A low-pass: above the corner the signal rolls away.

    **Controls.** Frequency slides the whole curve along without changing
    its shape. Resonance is how loud the corner itself stands: at 0.707 it
    is 3 dB down and the roll-off is as gentle as it gets, and turned up it
    stands above the passband and a click at the input rings where you put
    it. Slope is 12 or 24 dB an octave. Trim is a flat gain across the band.
    Mix at 0 is your dry signal. The Effect controls page lists what the
    knobs span.

    **Response.** Above the corner the roll-off is 12 or 24 dB an octave.
    The curve keeps one shape at every corner from 31.5 Hz up. From 40 Hz
    up at 48 kHz the corner stands as loud as Resonance says at either
    slope; at the bottom of the Frequency knob with Resonance high on the
    steep slope it stands a little low.

    **Timing.** Latency is zero at every setting. Silence in is silence out
    once the filter rings down, and the class reports a tail that covers its
    lowest corner and highest Resonance.

    **Levels.** Keep the input under -3 dBFS and the defaults and patches
    stay off the rails. Trim at its top can still push the output onto the
    rails.

    **On a board.** The class needs audiodsp's `audiotone`, and on a board
    without it construction raises `ImportError`.
    """

    NAME = 'LowPass'
    DISPLAY_NAME = 'Low Pass'
    CATEGORIES = ('Filter', 'EQ')
    VERSION = '0.0.2'

    TIER = _component.AUDIODSP
    REQUIRES = ("audiotone",)

    CAPABILITIES = ()
    LATENCY_SAMPLES = 0

    #: The design-rate worst case of the per-build bound `tail_samples`
    #: reports: 20 Hz at Resonance 16 and 24 dB/oct with the trim cutting,
    #: at 48 kHz. The instance's own figure is what a host should read:
    #: patch 0's is 45 samples. Before audiocomponents#114 this was a
    #: measured 204 800, which a move from a high corner to a low one as the
    #: input stopped outlived (279 149 at patch 4).
    TAIL_SAMPLES = 528261

    #: The defaults and every patch play the ceiling kit's materials
    #: clean at this level; at full scale, patch 5 rails on
    #: a 50 Hz sine.
    INPUT_CEILING_DBFS = -3
    #: Settings that clip by design: the rail check skips them.
    CLIPS_AT_TOP = (4,)

    MACRO_LABELS = ("Frequency", "Resonance", "Slope", "Mix", "Trim")
    MACRO_MODES = {0: "UNIPOLAR", 1: "UNIPOLAR", 2: "TOGGLE",
                   3: "UNIPOLAR", 4: "BIPOLAR"}
    _MACRO_RANGES = (
        (20.0, 20000.0, "log"),         # 0  Frequency, Hz
        (0.5, 16.0, "log"),             # 1  Resonance, Q
        (0.0, 1.0),                     # 2  Slope, 0 = 12 dB/oct, 1 = 24
        (0.0, 1.0),                     # 3  Mix, 0 is a wire
        (-12.0, 12.0),                  # 4  Trim, dB
    )
    _MACRO_UNITS = {0: "Hz", 4: "dB"}
    #: Named for settings, never for products, and every value is
    #: `macro_of()` of the setting in the comment beside it.
    PATCHES = {
        0: ("Open", (127, 13, 0, 127, 64)),        # 20000 Hz, Q 0.71, 12 dB
        1: ("Soft Roll", (105, 13, 0, 127, 64)),   # 6044 Hz, Q 0.71, 12 dB
        2: ("Steep Cut", (92, 13, 127, 127, 64)),  # 2980 Hz, Q 0.71, 24 dB
        3: ("Resonant Peak", (75, 91, 0, 127, 32)),   # 1182 Hz, Q 5.99,
                                                      # 12 dB, -5.95 dB
        4: ("Squelch", (59, 116, 127, 127, 16)),      # 495 Hz, Q 11.85,
                                                      # 24 dB, -8.98 dB
        5: ("Sub Only", (33, 13, 127, 127, 64)),   # 120 Hz, Q 0.71, 24 dB
    }

    # -- construction --------------------------------------------------

    def _build(self, frequency=20000.0, q=FLAT_Q, slope=12, mix=1.0,
               trim_db=0.0, patch=None):
        self._build_sections(audiotone.LOW_PASS, frequency, q, slope,
                             mix, trim_db, patch)

    @property
    def tail_samples(self):
        """The ring time of *this* build: the sections in circuit, each
        bounded from its coefficients in force (`_component.biquad_ring`),
        summed down the cascade. The bound holds from any state the
        sections can hold, including what the settings before a move left
        in them (audiocomponents#114). A section that Mix 0 or the Slope
        switch has taken out passes its input through and adds nothing."""
        self._check_live()
        return _component.cascade_ring(
            [node for node in (self._pole_one, self._pole_two, self._trim)
             if node.mix > 0.0])
