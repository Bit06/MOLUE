"""Wi-Fi link model: distance -> signal -> data rate -> bytes moved over time."""
from __future__ import annotations

from bisect import bisect_left

import numpy as np

from .config import RadioConfig

# 802.11n, 20 MHz, one spatial stream, long guard interval:
# (minimum SNR in dB, PHY rate in Mbps). Thresholds are typical receiver values.
MCS = ((5, 6.5), (8, 13.0), (11, 19.5), (14, 26.0),
       (18, 39.0), (22, 52.0), (24, 58.5), (26, 65.0))
_SNR = np.array([m[0] for m in MCS], float)
_RATE = np.array([0.0] + [m[1] for m in MCS])


def snr_db(distance_m, radio: RadioConfig):
    d = np.maximum(distance_m, 1.0)
    loss = radio.ref_loss_db + 10 * radio.path_loss_exp * np.log10(d)
    return radio.tx_dbm + radio.antenna_gain_db - loss - radio.noise_dbm


def goodput_bps(snr, radio: RadioConfig):
    """Application-level bits per second at a given SNR."""
    return _RATE[np.searchsorted(_SNR, snr, side="right")] * 1e6 * radio.mac_efficiency


class Link:
    """One contact window. `rate_bps[i]` holds from times[i] to times[i+1].

    The cumulative byte curve is the only way data can move, so no transfer can
    exceed what the radio could physically carry.
    """

    def __init__(self, times, rate_bps):
        times = np.asarray(times, float)
        rate = np.asarray(rate_bps, float)
        if len(times) != len(rate) + 1:
            raise ValueError("need one more time than rates")
        self.start, self.end = float(times[0]), float(times[-1])
        self.times = times.tolist()
        self.rate = rate.tolist()
        self.cum = np.concatenate([[0.0], np.cumsum(np.diff(times) * rate / 8)]).tolist()
        self.capacity = self.cum[-1]

    def bytes_by(self, t: float) -> float:
        return float(np.interp(t, self.times, self.cum))

    def time_for(self, total_bytes: float) -> float | None:
        """When `total_bytes` have gone through, or None if the window is too short."""
        if total_bytes > self.capacity:
            return None
        i = bisect_left(self.cum, total_bytes)
        if i == 0:
            return self.start
        before, after = self.cum[i - 1], self.cum[i]
        f = (total_bytes - before) / (after - before)
        return self.times[i - 1] + f * (self.times[i] - self.times[i - 1])


def constant_link(start: float, duration: float, mbps: float) -> Link:
    return Link([start, start + duration], [mbps * 1e6])
