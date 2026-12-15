# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT

"""Wire the two filter sections and output trim for LowPass and HighPass."""

try:
    import audiotone
except ImportError:                     # pragma: no cover - a stock board
    audiotone = None                  # `_require_modules` raises for us

from . import _component


# At 24 dB/oct the two section Qs multiply to the requested resonance.
# Only the second Q moves so the corner gain stays the same at both slopes.
BUTTERWORTH_LOW = 0.5411961001461969
BUTTERWORTH_HIGH = 1.3065629648763766
FLAT_Q = 0.7071067811865476
MIN_Q = 0.05
MAX_Q = 60.0
TRIM_CORNER_HZ = 5.0
TRIM_Q = 0.7071067811865476
FLAT_DB = 0.2


class _PassFilter(_component.Component):
    """Keep both sections wired so Slope can change while audio plays."""

    def _build_sections(self, mode, frequency, q, slope, mix, trim_db, patch):
        # Each section clips to int16. Trim must follow both poles so it
        # acts on the same peaks at either slope.
        rate = self._sample_rate
        channels = self._channel_count

        def section(kind):
            node = audiotone.Biquad(mode=kind, frequency=1000.0, Q=FLAT_Q,
                                      gain_db=0.0, mix=0.0,
                                      sample_rate=rate,
                                      channel_count=channels)
            return self._own(node, reset=True, deinit=True)

        self._pole_one = section(mode)
        self._pole_two = section(mode)
        self._trim = section(audiotone.HIGH_SHELF)

        upstream = self._source
        for node in self._nodes:
            node.play(upstream)
            upstream = node
        self._output = upstream

        self._init_macros(
            (frequency, q, 0.0 if int(slope) <= 12 else 1.0, mix, trim_db),
            patch)

    # -- the control laws ----------------------------------------------

    def _value(self, index):
        return _component.macro_value(self._MACRO_RANGES[index],
                                      self._macros[index])

    @property
    def _steep(self):
        return self._macros[2] >= 0.5

    def _refresh(self):
        """Apply slope and resonance together so the two Qs track each other."""
        corner = self._hz(self._value(0))
        resonance = self._value(1)
        blend = self._value(3)
        trim_db = self._value(4)
        steep = self._steep

        if steep:
            q_one = BUTTERWORTH_LOW
            q_two = BUTTERWORTH_HIGH * resonance / FLAT_Q
        else:
            q_one = resonance
            q_two = FLAT_Q

        self._pole_one.frequency = corner
        self._pole_one.Q = min(MAX_Q, max(MIN_Q, q_one))
        self._pole_one.mix = blend

        self._pole_two.frequency = corner
        self._pole_two.Q = min(MAX_Q, max(MIN_Q, q_two))
        self._pole_two.mix = blend if steep else 0.0

        self._trim.frequency = self._hz(TRIM_CORNER_HZ)
        self._trim.Q = TRIM_Q
        self._trim.gain_db = trim_db
        # Mix 0 bypasses the trim as well as both filter sections.
        self._trim.mix = 1.0 if (blend > 0.0 and abs(trim_db) >= FLAT_DB) \
            else 0.0

    def _apply_macro(self, index, position):
        del index, position
        self._refresh()
