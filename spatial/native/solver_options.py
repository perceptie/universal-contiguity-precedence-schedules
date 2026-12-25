"""Scoped component switches for the USN-Opt C++ engine used by this Python module."""
from contextlib import contextmanager
from threading import local

_SWITCHES = {"gated_nt": 1, "pure_kernel": 2, "odd_cycle_bound": 4, "unconfined_2nb": 8,
             "deg2_fold": 16, "dep_dom_twin": 32, "conflict_horn_fp": 64}
_state = local()

@contextmanager
def reductions(**enabled):
    """Override boolean component defaults on the calling thread for the duration of a with block."""
    from usn_opt import lib, I, IP
    if set(enabled) - _SWITCHES.keys() or any(type(value) is not bool for value in enabled.values()):
        raise ValueError("expected boolean reduction switches: " + ", ".join(_SWITCHES))
    previous = getattr(_state, "disabled", _SWITCHES["unconfined_2nb"])
    mask = previous
    for name, on in enabled.items():
        bit = _SWITCHES[name]
        mask = (mask & ~bit) if on else (mask | bit)
    lib.usn_options.argtypes = [I, I, I, IP]
    lib.usn_options.restype = None
    _state.disabled = mask
    lib.usn_options(mask, 0, 0, None)
    try:
        yield
    finally:
        lib.usn_options(previous, 0, 0, None)
        _state.disabled = previous
