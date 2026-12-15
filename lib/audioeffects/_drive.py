# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT

"""Shape the drive effects with one or two table-driven clippers."""

from array import array

import audiocore
import audiomixer

from . import _component

try:
    import audiotone
except ImportError:                     # pragma: no cover - a stock board
    audiotone = None
try:
    import audioutility
except ImportError:
    audioutility = None

try:
    from audiodsp_util import float32 as _f32
except ImportError:                                  # pragma: no cover
    # Without audiodsp_util the rounding still has to happen: a desktop
    # MicroPython or CircuitPython float is a double, and the identity there
    # handed the nodes numbers CPython never sees (audiocomponents#152).
    import struct

    def _f32(value):
        return struct.unpack("<f", struct.pack("<f", value))[0]


def _rate_factor(sample_rate, floor_hz):
    """Use the higher factor only when x4 falls short of the clipper's floor."""
    return 8 if float(sample_rate) * 4 < floor_hz else 4


def _oversample_factor(value, shipped, key):
    factor = shipped(key) if value is None else int(value)
    if factor not in (1, 2, 4, 8):
        raise ValueError("oversample must be 1, 2, 4 or 8")
    return factor


def _patch_for(ranges, modes):
    """Bind the MIDI law once for all the patches in an effect."""
    def _patch(*engineering):
        return tuple(_component.macro_of(span, value, mode)
                     for span, mode, value in zip(ranges, modes, engineering))
    return _patch


# audiodsp CPython binding documents these; the native MP/CP modules do not
# export the dict. Same numbers as audiotone.GROUP_DELAY_SAMPLES.
_GROUP_DELAY_SAMPLES = {1: 0.0, 2: 2.2, 4: 3.3, 8: 3.9}


def _q15_array(blob):
    """int16 Q15 table. CPython has `array.frombytes`; MicroPython 1.29 does not."""
    out = array("h")
    frombytes = getattr(out, "frombytes", None)
    if frombytes is not None:
        frombytes(blob)
        return out
    for index in range(0, len(blob), 2):
        value = blob[index] | (blob[index + 1] << 8)
        if value >= 32768:
            value -= 65536
        out.append(value)
    return out


def _group_delay_samples(oversample, extra=0.0):
    """Rounded once, at the end. Rounding the two terms separately is how
    `console` came to declare 2 samples for 9.46."""
    return int(round(_GROUP_DELAY_SAMPLES[int(oversample)] + extra))


class _MixAsLevel:
    """A node's `mix` under the name a mixer voice gives its level, so the
    walk to the dry and back can hold it the way it holds a voice. A Biquad
    and a Waveshaper walk a `mix` move over 20 ms. The Waveshaper takes its
    `mix` through `set()` and doesn't hand it back, so the last value set is
    kept here. Which one a node is gets asked once: a plain attribute
    assignment would land on a Python-level node without reaching it."""

    def __init__(self, node, level=1.0):
        self._node = node
        self._level = level
        try:
            node.mix
            self._by_set = False
        except AttributeError:
            self._by_set = True

    @property
    def level(self):
        if self._by_set:
            return self._level
        return self._node.mix

    @level.setter
    def level(self, value):
        self._level = value
        if self._by_set:
            self._node.set(mix=value)
        else:
            self._node.mix = value


class _Drive(_component.Component):
    """Build at the source format and arm the mixer before it takes audio.

    The graph decides when to register each node with _own. Registration
    order determines the order in which reset and deinit visit the nodes.
    """

    WALKS_TO_BYPASS = True

    def _value(self, index):
        return _component.macro_value(self._MACRO_RANGES[index],
                                      self._macros[index])

    def _apply_macro(self, index, position):
        self._refresh()

    def _zeros(self, frames=2):
        # Two frames, not one: `audiocore.get_buffer` of a 1-channel Mixer
        # whose voices loop a one-frame all-zero RawSample never returns on
        # MicroPython or CircuitPython (audiodsp#85).
        return audiocore.RawSample(
            array("h", bytes(2 * frames * self._channel_count)),
            sample_rate=self._sample_rate, channel_count=self._channel_count)

    def _input_adapter(self):
        head = audioutility.MidSide(width=1.0, sample_rate=self._sample_rate,
                                    channel_count=self._channel_count)
        head.play(self._source)
        return head

    def _adapted_pair(self):
        head = self._input_adapter()
        split = audioutility.Splitter(head, taps=2)
        return head, split, split.tap(0), split.tap(1)

    def _split_pair(self, source):
        split = self._own(audioutility.Splitter(source, taps=2), reset=False)
        return (split, self._own(split.tap(0), reset=False),
                self._own(split.tap(1), reset=False))

    def _biquad(self, mode, frequency, q):
        return audiotone.Biquad(mode=mode, frequency=frequency, Q=q,
                                sample_rate=self._sample_rate,
                                channel_count=self._channel_count)

    def _new_shaper(self, curve, oversample=1, post_gain=1.0):
        return audiotone.Waveshaper(
            sample_rate=self._sample_rate, channel_count=self._channel_count,
            curve=curve, oversample=oversample, pre_gain=1.0,
            post_gain=post_gain, mix=1.0, bias=0.0, hysteresis=0.0)

    _lean = None
    _cascade = None
    _curve_key = None

    def _shape(self, key=None, **settings):
        """Shape the signal with a fixed or variable transfer curve.

        Fixed curves stay on the node. For a variable curve the effect
        supplies a key and builds its table only when that key changes.
        Leave unmentioned controls alone so a gain move preserves the
        play operator and any level ramp already in flight.
        """
        if key is not None and key != self._curve_key:
            settings["curve"] = self._curve_for(key)
        if not settings:
            return
        self._shaper.set(**settings)
        # A lean clipper replaces the first one, so both need every move.
        # A second clipper in series shares only its operating point.
        if self._lean is not None:
            self._lean.set(**settings)
        elif self._cascade is not None and "bias" in settings:
            self._cascade.set(bias=settings["bias"])
        if key is not None:
            self._curve_key = key

    def _curve_at(self, x, weighted=False):
        """Read the active table at a normalised input, including the rails."""
        table = self._table
        last = len(table) - 1
        if x <= -1.0:
            return float(table[0])
        position = (x + 1.0) * 0.5 * last
        index = int(position)
        if index >= last:
            return float(table[last])
        part = position - index
        low, high = table[index], table[index + 1]
        # Keep the order of rounding used to cancel the DC offset.
        if weighted:
            return low * (1.0 - part) + high * part
        return low + (high - low) * part

    def _new_mixer(self, voices, buffer_size=2048):
        return _component.ramp_levels(
            audiomixer.Mixer(voice_count=voices, **self._pcm(buffer_size)),
            self._sample_rate)

    def _open_mixers(self, *mixers):
        for mixer in mixers:
            _component.open_level_gates(mixer, mixer.voice, self._silence)

    def _walk_to_dry(self):
        for stage, level in self._at_dry():
            stage.level = level

    def _wet_ready(self, mix, output):
        """Let the levels reach dry before bypass, and prime only once built."""
        if mix <= 0.0:
            if self._ready:
                self._walk_to_dry()
            self._route_around(self._source)
            return False
        if not self._ready:
            self._output = output
            return False
        return True

    def _settle_pole(self, wiring, tap, blocks, whole=False):
        """Charge the output pole with the shaper's offset on silence."""
        for index in range(blocks):
            # A shaper cannot loop its input. Replay silence for each pull.
            for node, _source in wiring:
                node.play(self._quiet)
            got = self._pull_node(tap)
            if got is False:
                break
            if got is None:
                continue
            _state, data = got
            if not data:
                break
            # The first block can still hold the previous offset.
            if index and not whole and not any(array("h", bytes(data))):
                break


class _LeanDrive(_Drive):
    """Switch shapers when a patch changes the oversampling factor."""

    def _tone_section(self, mode, hz, q):
        return self._own(self._biquad(mode, self._hz(hz), q))

    def _prime_shapers(self, curve, post_gain=1.0):
        # Start both on silence. Playing the input here would take a
        # block before the output pole has settled.
        self._shaper.play(self._quiet)
        # `oversample` is a construction key the node will not take from
        # `set()`, so the only way a patch can change the factor is to own a
        # second node and re-route to it. Nothing pulls this one until the
        # lean patch does, and a node nobody pulls costs nothing per block.
        if self._lean_oversample < self._oversample:
            self._lean = self._own(self._new_shaper(
                curve, self._lean_oversample, post_gain))
            self._lean.play(self._quiet)
            return (self._shaper, self._lean)
        return (self._shaper,)

    def _apply_positions(self, positions, patch_index):
        _component.Component._apply_positions(self, positions, patch_index)
        self._route()
        self._refresh_output()

    def _route(self):
        """The lean patch is the only pull chain that shapes at a lower
        factor than the constructor's. Nothing else in the graph moves, and
        the factor it drops is the one number the S3's budget turns on."""
        lean = self._lean is not None and self._patch_index == self._LEAN_PATCH
        if lean != self._routed_lean:
            factor = self._lean_oversample if lean else self._oversample
            self._switch_shaper(lean, factor)

    def _refresh_output(self):
        """Mix 0 is the borrowed source itself, not a path through the graph.

        A mixer voice at level 1.0 scales by 32768/32767, so every sample at
        or above 32736 comes back one LSB bigger (audiodsp#95): a wire routed
        through a mixer is never bit-exact at full scale. Handing back the
        source makes the invariant exact by construction, which is what
        Fuzz's `MidSide` tail stopped being when the pin moved to audiodsp
        `3388df4`. It is also free, since nothing in the graph is pulled
        while Mix is 0.

        The way there and back walks. At Mix 0 the graph walks to the source
        over 20 ms, and the port switches to the source once the walk has
        landed; back off Mix 0 the graph comes back as it was built and walks
        in from the source.
        """
        if not self._ready:
            return
        if self._value(self._MIX) <= 0.0:
            if not self._constructing:
                self._walk_to_dry()
            self._route_around(self._source)
            self._latency = 0
        else:
            self._resume_wet()
            self._latency = self._wet_delay

    @property
    def latency_samples(self):
        self._check_live()
        return int(self._latency)
