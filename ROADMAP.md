# Roadmap

audioeffects is heading toward a complete effects library, measured the same
way on every interpreter and board.

## Next

- Control moves that ramp where they still step: the filter corners that
  still jump, then crossfaded patch changes.
  [The policy](docs/how-it-works/control-smoothing.md).
- Effects on stock MicroPython through audiodsp's native effects module, with
  each effect's page saying whether it needs OmniPython firmware.
- One component contract, what an effect or an instrument implements, in a
  small module shared with audioinstruments, with a typed stub to write against.
- The drive family (bitcrusher, distortion, saturation, fuzz and overdrive) on
  one shared core, for less flash and the same sound.
- `panel_view` moves to the apps' libraries, so audioeffects no longer depends
  on the app layer. Code that imports it from audioeffects changes its import.

## Later

- Every effect compared with its counterpart in hexefx_audiolib, adopting that
  algorithm where it does measurably better on the tests here. Licences are
  respected file by file: GPL-3.0 code informs a design and is never ported.
- CabinetSim with real cabinet impulse responses, if their licence allows
  shipping them. Until then they serve as a reference for the synthetic one.
- An auto-wah (an envelope filter that opens as you play harder) and its
  pedal-swept sibling, Wah. They share one resonant filter that has to move
  fast enough to sound smooth.
- SpringReverb, the dispersive "boing" of a spring tank, which a plate or hall
  reverb cannot give you.
- Ensemble, a multi-voice chorus where the number of voices is the effect, and
  FrequencyShifter, which moves every partial by the same number of hertz
  instead of keeping their ratios (RingMod multiplies; this shifts).
- AmpSim, an amp and DI model after the Tech 21 SansAmp GT2, built from
  measurements of a hardware unit rather than a component trace alone.

Bugs, and things you need that don't work yet, go to
[issues](https://github.com/PyDevices/audioeffects/issues).
