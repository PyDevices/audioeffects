# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT

"""Give a native MicroPython or CircuitPython run the MICROPYPATH that finds
`audiocomponent`.

audioeffects imports `audiocomponent`, which lives in the audiodsp
checkout's `lib`. MICROPYPATH replaces the binary's whole default path,
``.frozen`` included, so even a binary with audiodsp frozen in can't see its
own copy: without that `lib` on the path, every native run stops with
``ImportError: no module named 'audiocomponent'``. The checkout is found the
way the paperwork check finds it: `KIT_AUDIODSP`, or an `audiodsp` directory
beside this repository.

CPython only: it runs in the test that starts the native binary.
"""

import os

import kit_paperwork


def native_path(*dirs):
    """The MICROPYPATH for a native run.

    Args:
        *dirs: the directories to search first, relative to the directory the
            binary runs in, such as ``"lib"`` and ``"tests/support"``.

    Returns:
        `dirs`, then the audiodsp checkout's `lib` when there is one, joined
        with ``:``.
    """
    path = list(dirs)
    checkout = kit_paperwork.find_checkout()
    if checkout and os.path.isdir(os.path.join(checkout, "lib")):
        path.append(os.path.join(checkout, "lib"))
    return ":".join(path)
