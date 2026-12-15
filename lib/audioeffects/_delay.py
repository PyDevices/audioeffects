# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT

"""Set delay times from a patch or the host tempo."""

from . import _component


class _Delay(_component.Component):
    """Apply all controls before reading a patch's time and division."""

    def _value(self, index):
        return _component.macro_value(self._MACRO_RANGES[index],
                                      self._macros[index])

    def _apply_positions(self, positions, patch_index):
        # Time comes before Sync in a patch. Refreshing after each knob
        # would read the new Time against the outgoing patch's Sync.
        self._deferred = True
        try:
            _component.Component._apply_positions(self, positions,
                                                  patch_index)
        finally:
            self._deferred = False
        self._refresh()

    def _division_ms(self, bpm, division, beats):
        # Invalid tempos leave Time on the knob. Multiplying infinity
        # by zero gives NaN, which fails the comparison with zero.
        if not bpm > 0.0 or bpm * 0.0 != 0.0:
            return None
        index = int(round(self._value(division)))
        index = min(len(beats) - 1, max(0, index))
        return beats[index] * 60000.0 / bpm


class _SingleDelay(_Delay):
    """Keep one feedback line and start it at the new time after a clear."""

    def _clear(self):
        self._delay.clear()
        self._fresh = True

    def reset(self):
        _component.Component.reset(self)
        self._fresh = False

    def _node_time_ms(self, frames):
        return frames * 1000.0 / self._sample_rate

    def _transport_state(self):
        transport = self._transport
        state = transport() if callable(transport) else transport
        return transport, state

    def _sync_from_transport(self, division, beats):
        transport, state = self._transport_state()
        if transport is _component.static_transport:
            return None
        return self._division_ms(float(state[2] or 0.0), division, beats)
