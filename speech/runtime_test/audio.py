"""Small audio helpers for the runtime test: resampling, padding with silence and quiet noise (story E09-011)."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

Samples = npt.NDArray[np.float32]


def resample(samples: npt.ArrayLike, from_rate: int, to_rate: int) -> Samples:
    """Linear resampling. Good enough for test input; the recognisers and Silero VAD need 16 kHz."""
    source = np.asarray(samples, dtype=np.float32)
    length = int(round(len(source) * to_rate / from_rate))
    positions = np.linspace(0, len(source) - 1, length)
    return np.interp(positions, np.arange(len(source)), source).astype(np.float32)


def centre(samples: npt.ArrayLike, rate: int, seconds: float) -> tuple[Samples, float]:
    """The samples in the middle of a clip of the given length, with silence around them, and the time they start at."""
    source = np.asarray(samples, dtype=np.float32)
    total = int(round(seconds * rate))
    if len(source) > total:
        raise ValueError(f"the audio is {len(source) / rate:.2f} s long, longer than the clip of {seconds} s")
    before = (total - len(source)) // 2
    clip = np.zeros(total, dtype=np.float32)
    clip[before : before + len(source)] = source
    return clip, before / rate


def quiet_noise(seconds: float, rate: int, level: float = 0.002, seed: int = 11) -> Samples:
    """Faint white noise, the same on each run, for a clip in which no speech should be found."""
    rng = np.random.default_rng(seed)
    return (rng.uniform(-level, level, int(round(seconds * rate)))).astype(np.float32)
