"""Every number the simulator depends on, in one place.

Values marked ASSUMPTION are engineering estimates, not measurements. They are
listed in README.md, and the experiments sweep the ones that matter most.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

MB = 1_000_000
HOUR = 3600.0
DAY = 24 * HOUR


@dataclass(frozen=True)
class ContentClass:
    name: str
    weight: float             # value of delivering one item on time
    per_day: float            # items published per day
    median_mb: float
    sigma: float              # log-normal spread of sizes
    deadline_h: float
    change: tuple[float, float]  # fraction of chunks an update rewrites


# ASSUMPTION: sizes, rates, weights, deadlines and change fractions. Deadlines allow for a
# bus that loads once a day: a notice issued at 10:00 cannot leave Oshodi before the next morning.
CLASSES = (
    ContentClass("exam", 10.0, 1, 3, 0.6, 96, (0.05, 0.40)),        # released 4 days ahead
    ContentClass("notice", 10.0, 1, 3, 0.6, 48, (0.05, 0.40)),      # cannot be planned ahead
    ContentClass("core", 3.0, 6, 40, 0.9, 96, (0.05, 0.40)),        # notes, slides, audio
    ContentClass("enrichment", 1.0, 1.5, 60, 0.5, 240, (1.0, 1.0)),  # 25 min at 320 kbps
)


@dataclass(frozen=True)
class RadioConfig:
    tx_dbm: float = 20.0
    antenna_gain_db: float = 12.0    # ASSUMPTION: sector antenna on a 6 m pole, plus the bus's own
    ref_loss_db: float = 40.0        # free-space loss at 1 m, 2.4 GHz
    path_loss_exp: float = 2.9       # ASSUMPTION: mostly clear line of sight along a highway
    noise_dbm: float = -94.0         # 20 MHz channel + 7 dB noise figure
    shadow_pass_db: float = 4.0      # differs from one pass to the next
    shadow_fast_db: float = 2.0      # varies second by second within a pass
    shadow_corr: float = 0.8
    mac_efficiency: float = 0.55     # 802.11 + TCP overhead
    connect_snr_db: float = 8.0
    associate_s: tuple[float, float] = (2.0, 5.0)  # scan, join, DHCP


@dataclass(frozen=True)
class Config:
    seed: int = 0
    days: int = 21

    # One bus, Oshodi to Ogbomoso and back, every day.
    leave_h: float = 6.5
    load_s: float = 3600.0           # parked at Oshodi before leaving
    load_mbps: float = 60.0          # parked, 5 GHz, next to the access point
    turnaround_s: float = 2700.0     # rest at Ogbomoso
    same_day_return: bool = True     # False: up one day, back the next
    travel_mps: float = 14.0         # average over a leg, including traffic (about 4.6 h each way)
    travel_sigma: float = 1.0
    breakdown_prob: float = 0.03     # ASSUMPTION: chance that the bus cannot run on a given day
    spare_cover: float = 0.75        # ASSUMPTION: share of breakdowns a spare bus can cover
    spare_delay_h: float = 2.0       # the storage box is moved across and leaves late
    bus_storage_mb: float = 64_000.0

    # Roadside receivers on the rural stretch.
    receivers: int = 8
    rural_from_km: float = 140.0     # the road is urban before this, up to Ibadan
    receiver_gap_km: float = 5.0
    pole_offset_m: tuple[float, float] = (8.0, 30.0)
    bus_stop_share: float = 0.67     # receivers placed at a stop; at the rest the bus drives past
    dwell_mean_s: float = 90.0       # ASSUMPTION: swept in the experiments
    dwell_sigma: float = 0.6
    skip_stop_prob: float = 0.15     # nobody boards
    pass_mps: float = 17.0           # ASSUMPTION: about 60 km/h through villages; swept
    pass_sigma: float = 3.0
    accel: float = 1.0

    # Fixed wireless links from receivers to schools.
    schools_per_receiver: tuple[int, int] = (1, 3)
    school_km: tuple[float, float] = (1.0, 6.0)
    second_hop_prob: float = 0.3     # reached through another school, not directly
    relay_mbps: tuple[float, float] = (6.0, 25.0)  # ASSUMPTION: low-cost 5 GHz link, usable rate
    power_h: tuple[float, float] = (8.0, 16.0)     # ASSUMPTION: schools have power only then
    relay_outage_prob: float = 0.05  # a link is down for a whole day

    # Things that can go wrong on top of the above. All off by default; experiments.py turns
    # them on one at a time and then together. None of these rates is measured.
    halfway_prob: float = 0.0        # chance each day that the bus dies somewhere on the trip
    jam_prob: float = 0.0            # chance of a long hold-up on each leg
    jam_h: tuple[float, float] = (1.0, 5.0)
    receiver_down_prob: float = 0.0  # chance each day that a receiver has no power all day
    receivers_stolen: int = 0        # over the whole run
    replace_days: int = 7            # the replacement arrives empty
    damaged_chunk_prob: float = 0.0  # a piece fails its hash check on arrival, on any hop
    signature_bytes: int = 0         # added to each file's manifest line

    chunk_bytes: int = 512 * 1024
    load: float = 1.0                # multiplies the publishing rate
    updates_per_day: float = 3.0
    classes: tuple[ContentClass, ...] = CLASSES
    radio: RadioConfig = field(default_factory=RadioConfig)
    # Protocol switches, so each idea can be turned off and measured.
    resume: bool = True
    delta: bool = True
    receipts: bool = False           # schools report deliveries back, and loading uses them
    policy: str = "molue"


# The design before improvement, kept so both can be reported side by side.
FIRST_DESIGN = dict(
    bus_stop_share=0.35,             # receivers placed without regard to bus stops
    spare_cover=0.0,                 # no spare bus
    classes=(replace(CLASSES[0], deadline_h=48), *CLASSES[1:3],   # exams 2 days ahead
             replace(CLASSES[3], median_mb=200)),                 # larger videos
)
