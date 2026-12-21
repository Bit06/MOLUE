# MOLUE

*Mobile Offline Learning for Underserved Education*

**A bus passes a village with no internet. It is in Wi-Fi range for about a minute. What should it send?**

MOLUE simulates one interstate coach that leaves Oshodi terminal in Lagos each morning,
drives to Ogbomoso in Oyo State, and returns the same day. It never leaves the highway.
Receivers on roadside poles collect files as it goes by, and fixed wireless links carry
them on to schools a few kilometres away.

    Oshodi --> bus --> roadside receiver --> school --> next school

The protocol has three parts:

1. **Resume**: a file cut off when the bus leaves continues on the next pass.
2. **Changed chunks only**: when a file is updated, only the parts that changed are sent.
3. **Window-aware scheduling**: files are ranked by value per byte, adjusted for how many
   passes remain before each deadline.

**See it online, nothing to install: https://bit06.github.io/MOLUE/** (the 3D map, and a
recorded run of the network version).

**New here? Read [HOW_IT_WORKS.md](HOW_IT_WORKS.md) first:** the whole project in plain words.

This is a simulation study. Nothing here has been tested on hardware. The road is real.
The receivers and schools are invented, and no real school is named or located.

## Run it

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python view_map.py          # watch it in 3D, opens your browser
.venv\Scripts\python try_it.py            # compare methods yourself
.venv\Scripts\python -m pytest            # 93 checks, about three minutes
.venv\Scripts\python experiments.py       # 30 seeds, about an hour on 8 cores
.venv\Scripts\python plots.py             # figures and results/summary.md
```

`python try_it.py --diary receiver-2` follows one receiver and its schools through a day.

## The 3D map

`python view_map.py` opens a replay of one simulated three-week run. The bus drives the real
road, files cross to each receiver and on to the schools, and a panel compares MOLUE on the
same trip with either the simplest method or "important files first". Both designs can be shown.

| Control | What it does |
|---|---|
| Arrow keys, or a number on the road strip | Jump to a receiver |
| Space | Pause or play |
| 1, 2, 3 | Follow the bus, see the schools, see the whole road |
| Drag, scroll | Turn the camera, zoom |
| Click a method's name | Show that method's files in the air |
| Report | Results by day, by stop, by school and when things go wrong, with CSV and PDF |
| ? | What everything on screen means |

A link can open on a moment: `?design=improved&day=3&at=10:05&view=above`.

- **From the simulator:** where the bus is, when each receiver is in range, the signal speed,
  every file transfer, and the scores. The map draws these and calculates no results.
- **Real places:** the road, side roads, building footprints, land height, and land colours from
  2016 satellite images, which were taken in the dry season.
- **Invented or decorative:** receivers, schools, trees, clouds, power lines, other traffic, building heights where the map data
  has none, and the look of the bus. Files in flight are drawn as a stream of cubes to show
  which way and how fast data moves. Hills are exaggerated when zoomed out.
- **Which run is shown:** seed 6, picked by a fixed rule as the run closest to the 30-run
  averages. The averages are printed in the panel beside this run's own scores. It has no
  breakdown days.

The site in `web/` is static and needs no build step. `export_replay.py` rebuilds the replay
from the simulator, `build_geo.py` rebuilds the land, roads and buildings, and `build_photo.py`
rebuilds the satellite colours.

## The network version

The simulator counts bytes. The network version moves real ones: each device is its own
program with its own storage, and files cross real connections between them.

```
docker compose up --build                  # then open http://localhost:8080
docker compose --profile attack up --build # also start an intruder: fake files and junk connections
docker compose down
```

Without Docker, the same devices run as one Python process:
`.venv\Scripts\python -m molue.net.local`, then open http://localhost:8080.

The website shows a recording of one run, since a free website cannot run a dozen programs at
once. `python record_replay.py` makes a new recording (about 15 minutes), and
`python build_site.py` puts the website together in `_site/`. GitHub publishes it on every push.

- **Same world as the simulator.** `molue/net/plan.py` asks the simulator for one small world:
  3 receivers, 6 schools and 3 days of files. The devices follow its trips exactly.
- **Real cut-offs.** Each connection is slowed to the simulated Wi-Fi speed at that second and
  closed when the bus leaves. Pieces already through are kept, and the rest follows on the next pass.
- **Signed files.** Every file's manifest is signed before the network starts. Devices refuse a
  manifest with a bad signature and a piece whose SHA-256 does not match.
- **Signed greetings.** Every device has its own key. Each time it connects it answers a fresh
  random challenge with a signed greeting. Unknown devices, played-back greetings and junk
  connections are turned away at the door.
- **Exams sealed until exam morning.** A school cannot open an exam until Oshodi sends it its own
  short release code, two hours before the exam (an SMS in a real rollout). A school whose device is
  stolen can have its keys withdrawn; it then gets nothing more, not even exam codes, and another
  school's code does not open its copy.
- **Only changes travel.** Pieces are stored by their hash, so a piece shared by two versions of a
  file is never sent twice.
- **Receipts.** Each school writes and signs a receipt for every file it finishes. Receipts ride back on
  the same links, school to receiver to bus to Oshodi, so the ministry knows which schools have
  what. In the demo, news of a delivery typically reaches Oshodi about 7 hours after it happened.
- **School office.** The dashboard shows each school what arrived, what is updated, what is still
  coming and when the next bus passes.

It runs at a smaller scale than the simulator: files and links are 50 times smaller, and time
runs 10 times faster while the bus is in range and 600 times faster in between. One
simulated day takes about 5 minutes. The demo skips the first day, when nothing has been
published yet.

**Does it agree with the simulator?** Yes, closely. In Docker, 13 containers on a laptop made
all 143 deliveries the simulator expected over three simulated days, and no others. The
typical arrival time was 16 seconds from the simulator's, and the largest gap was 4.5 minutes.
All 47 fake files from the intruder were refused, and all 37 damaged pieces were caught and sent
again. 141 of the 143 signed receipts reached Oshodi (the last two were waiting for the next bus),
typically 6.6 hours after the delivery, as the simulator predicts.

A second Docker run tested the newer protections, with school 3B's keys withdrawn halfway: 90 of
90 expected deliveries made and none extra; the intruder was turned away 29 times out of 29, and
none of its 270 junk connections was served; 7 exams opened after their codes arrived and none
before; the withdrawal reached every device, 2 exam codes were held back from school 3B, and no
file reached it afterwards. Without Docker, a two-day run made all 44 expected deliveries.

A ten-day run (`python long_run.py`, 53 minutes, one program on a laptop) checked that nothing
drifts over time: 347 of 349 expected deliveries made and none extra, typically 14 seconds from
the simulator's times, with every day from day 2 to day 10 at 100%. At least one file narrowly
missed its window and came on the bus's next pass, 3.7 hours late; the 2 missing deliveries were
due on the last day and had not arrived when the run ended. There were no device errors, the
intruder was turned away 189 times and none of its 1,890 junk connections was served, 106 damaged
pieces were caught, and all 15 exams whose codes came during the run opened. At much faster test
speeds Python cannot keep up, and a few deliveries are missed.

The containers are small: 26 to 46 MB of memory each, about 400 MB in all, from one 332 MB
image. Each is limited to 96 MB and half a processor core.

If the build cannot download packages because antivirus software re-signs HTTPS (Avast does),
download them on Windows first; the build then installs from that folder:

```
.venv\Scripts\python -m pip download --dest wheels --only-binary=:all: --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --python-version 3.12 "numpy>=2,<3" "cryptography>=44,<52"
```

What it still simplifies: the Wi-Fi is imitated by slowing a connection, not by a radio model,
so there is no packet loss beyond the damaged pieces it injects. Every device trusts the
plan's clock instead of keeping its own. The key that signs files is made on the same
machine. A real rollout would keep it offline.

## What the results say

Average of 30 simulated three-week runs, with 8 receivers and about 16 schools. Full tables,
with confidence intervals, are in [results/summary.md](results/summary.md).

| Method | Value on time | Exams | Notices | Lessons | Lecture videos | Worst-served school |
|---|---|---|---|---|---|---|
| Whole files, oldest first | 73.0% | 75.8% | 68.2% | 73.8% | 85.2% | 22.2% |
| Smallest file first* | 97.8% | 100% | 99.5% | 95.6% | **97.2%** | 87.4% |
| Strict priority* | 98.5% | 100% | 99.5% | **98.2%** | 79.7% | 85.8% |
| **MOLUE** | **98.8%** | **100%** | **99.5%** | **98.2%** | 90.6% | **90.4%** |

\* with resume and changed chunks, like MOLUE.

### The design was improved once

The first design did badly on videos and depended heavily on the bus running every day.
Four changes were chosen on separate tuning seeds, then measured on the evaluation seeds.

| MOLUE | First design | Improved design |
|---|---|---|
| Receivers at bus stops | about 1 in 3 | 2 in 3 |
| Typical video | 200 MB | 60 MB |
| Exams released | 2 days ahead | 4 days ahead |
| Spare bus at the depot | none | covers 3 in 4 breakdowns |
| **Lecture videos on time** | 55.7% | **90.6%** |
| **Exams on time if 1 day in 4 has a breakdown** | 89.3% | **100%** |
| **Simplest method, value on time** | 33.2% | 73.0% |

The last row matters: the improved design also helps the simplest method, so the gap
between it and MOLUE shrinks. Run `python try_it.py --first-design` to see the old one.

### What to conclude

- **Send important files first.** This is the largest single effect: from 73% to 97% of
  value on time. In the first design, strict priority scored 96.5% where oldest-first scored
  46.6%, both with resume and changed chunks.
- **After that, design beats a cleverer scheduler.** In the first design, moving more
  receivers to bus stops raised strict priority's videos from 51% to 75% on time. Replacing
  strict priority with MOLUE raised them to 56%.
- **MOLUE's gain over strict priority is small overall** (+0.3 points) but larger on videos
  (+10.9) and for the worst-served school, without delaying exams or lessons.
- **Smallest-first delivers more videos than MOLUE** (97.2% against 90.6%), but fewer
  lessons (95.6% against 98.2%).
- **When capacity is plentiful, the scheduler makes no difference.** If the bus stops at
  every receiver, strict priority and MOLUE are equal.

### If the estimates are wrong

Seventeen estimates were each set to a low and a high value
([figure](results/3_if_my_estimates_are_wrong.png)). In every case MOLUE delivered at least
90% of value on time and was never worse than strict priority.

- **These matter most:** whether the bus returns the same day, radio range, file sizes, how
  much is published, and whether receivers are at bus stops.
- **These barely matter:** stop length (45 to 180 s), skipped stops, update size, and the
  speed of the school links.
- **Last-minute notices remain exposed.** If the bus returns only the next day, 82% arrive
  in time.

### When things go wrong

Each problem was added to the improved design, on top of the weak signal, skipped stops, link
failures and breakdowns it already has. The rates are guesses, set harsh on purpose. These are
stress tests, not forecasts ([figure](results/5_when_things_go_wrong.png)).

| Value on time | How bad | Simplest | Strict priority | MOLUE | MOLUE, exams | MOLUE, worst school |
|---|---|---|---|---|---|---|
| Nothing extra | | 73.0% | 98.5% | 98.8% | 100% | 90.4% |
| Long traffic hold-ups, 1 to 5 hours | 4 trips in 10 | 72.6% | 98.4% | 98.8% | 100% | 90.3% |
| Pieces arriving damaged | 1 in 100 | 12.2% | 98.4% | 98.8% | 100% | 90.0% |
| Bus dies halfway | 1 day in 5 | 70.2% | 96.9% | 97.4% | 99.9% | 86.8% |
| Receiver without power all day | 1 day in 5 | 65.4% | 93.7% | 94.3% | 99.5% | 78.3% |
| Receivers stolen, replaced empty after a week | 3 of 8 | 62.0% | 88.1% | 89.3% | 91.7% | 64.4% |
| All five at once, milder rates | | 60.9% | 93.4% | 94.1% | 97.0% | 67.6% |
| **All five at once, the rates above** | | 8.1% | 80.5% | **81.9%** | 89.7% | 53.3% |

- **Losing a receiver hurts most.** Its schools have no other way to get files. Faster
  replacement, or a second receiver in reach of each school, is the next thing to test.
- **Long hold-ups barely matter**, because most deadlines are days away.
- **Resume is what survives damage.** It sends only the bad piece again. The simplest method
  checks whole files and starts again, so large files almost never get through.
- **MOLUE's lead over strict priority grows as conditions worsen**, from +0.3 to +1.5 points
  (±0.2). It is still a small lead.
- **Signing costs almost nothing.** A 64-byte signature on every manifest line changed no average
  by more than about 0.1 points. This tests the cost only: the simulator does not model someone
  sending fake files.

### How much one bus can carry

The daily amount published was raised from half to six times the assumed amount, which is about
0.5 GB of new content a day ([figure](results/6_how_much_one_bus_carries.png)).

| New content per day | Simplest | Strict priority | MOLUE | MOLUE, exams | Videos: priority / MOLUE | MOLUE, worst school |
|---|---|---|---|---|---|---|
| 0.25 GB | 81.5% | 99.7% | 99.8% | 100% | 98.6% / 100% | 98.6% |
| **0.5 GB (assumed)** | 73.0% | 98.5% | 98.8% | 100% | 79.7% / 90.6% | 90.4% |
| 1.0 GB | 59.4% | 95.3% | 95.8% | 100% | 66.8% / 73.7% | 72.6% |
| 1.6 GB | 29.8% | 91.8% | 93.0% | 100% | 30.8% / 58.5% | 63.3% |
| 2.1 GB | 16.5% | 87.8% | 89.3% | 100% | 7.6% / 35.5% | 56.1% |
| 3.2 GB | 8.1% | 83.1% | 84.6% | 100% | 1.7% / 13.7% | 49.7% |

- **Exams always arrive.** Even at six times the load, every exam is on time with either ordering.
- **One bus copes up to about double the assumed load.** Beyond about 1 GB a day, lessons and
  videos start to miss deadlines and the worst-served school falls below 75%. The windows beside
  the road are then more than 75% full; a second bus or more receivers would be needed.
- **This is where MOLUE earns its keep.** Strict priority sends nothing but urgent files and lets
  videos starve. MOLUE weighs the deadline too, and gets 2 to 8 times more videos through under
  heavy load (1.6 GB a day or more), without losing an exam. The simplest method gets more videos through than either,
  only because it lets exams miss.

### If the Wi-Fi is slower than assumed

The radio model already varies range and Wi-Fi efficiency (above). As a harsher test, the usable
Wi-Fi speed was cut to a half and a quarter of the assumed value at every distance.

| Usable Wi-Fi speed | Simplest | Strict priority | MOLUE | MOLUE, exams | MOLUE, worst school |
|---|---|---|---|---|---|
| As assumed | 73.0% | 98.5% | 98.8% | 100% | 90.4% |
| Half | 45.8% | 95.2% | 95.6% | 100% | 71.3% |
| A quarter | 12.1% | 88.0% | 89.1% | 100% | 55.5% |

Sending order matters more as the Wi-Fi gets worse: at a quarter of the speed, every exam still
arrives on time with MOLUE, while the simplest method delivers 12% of the value.

### Receipts: what Oshodi knows

With receipts on, each school reports every delivery. The report waits at the receiver for the
next pass of the bus and reaches Oshodi when the bus is back. Measured over the same 30 worlds,
for exams and notices (`receipts_news.py`, results in `results/receipts_news.json`):

| | Nothing extra | Receivers stolen, 3 of 8 | All five at once |
|---|---|---|---|
| Typical delay before Oshodi hears of a delivery | 6.6 h | 6.6 h | 8.2 h |
| Deliveries Oshodi knows of by the file's deadline | 96.7% | 95.8% | 87.5% |
| Schools on the evening-after-the-deadline list that really missed it | 100% | 100% | 92.2% |
| Schools that missed the deadline that are on that list | 74.5% | 95.5% | 82.2% |

The rest of the schools that missed were sent the file late, before the evening check, and had
already reported it. So the evening list is a reliable to-do list: when a receiver is stolen, it
names the schools that need an exam paper delivered another way. The network version measured a
typical delay of 6 h 44 min, close to the simulator's 6.6 h.

Receipts were also used to plan what the bus loads, so it skips files every school behind a
receiver has already reported. This made almost no difference: at most +0.02 points of value, and
1.4% fewer bytes sent when receivers are stolen. The short windows beside the road are the
bottleneck, not what is loaded at Oshodi. The option stays in the code (`receipts=True`), off by
default.

## How the simulator works

| File | What it does |
|---|---|
| `molue/config.py` | Every parameter, in one place |
| `molue/radio.py` | Distance to signal to data rate to bytes moved |
| `molue/world.py` | The road, the bus, receivers, schools, files and updates |
| `molue/engine.py` | Transfers on every hop, resume, changed chunks, manifests |
| `molue/policies.py` | The schedulers |
| `molue/metrics.py` | Scoring |
| `tune.py` | How the scheduler's three settings were chosen |
| `data/road.json` | The road, as longitude and latitude |
| `export_replay.py` | Writes the run the map plays |
| `build_geo.py` | Downloads and packs real buildings, roads and hills for the map |
| `build_photo.py` | Downloads and packs the satellite colours |
| `view_map.py`, `web/` | The 3D map and its report |
| `molue/net/` | The network version: devices, signed files, dashboard |
| `Dockerfile`, `compose.yaml` | One container per device |

Bytes can only move along each link's capacity curve, so nothing can arrive faster than
the link allows. The world is generated before any protocol runs, so all methods face the
same trips, signal and files. Schedulers remember past passes but never see how long the
current one will last. Over the bus link, the manifest exchange and chunk hashes use up
real window time.

The scheduler was tuned, and the improved design chosen, on seeds 1000-1009. All reported results
use seeds 0-29.

## Assumptions to defend or replace

These are estimates, not measurements. The low and high tests above show how much each matters:

- File sizes, publishing rates, deadlines, and how much an update changes.
- Class weights of 10 for exams and notices, 3 for lessons and 1 for videos. The "value" score depends on them, so per-class results are
  always reported beside it.
- Eight receivers between km 140 and Ogbomoso, two thirds of them at bus stops. The bus
  passes the others at about 60 km/h. Stops average 90 s, and 15% are skipped.
- A 3% chance of a breakdown each day. A spare bus covers three in four and leaves two hours late.
- A lesson video of about 60 MB: 25 minutes at 320 kbps, which is low resolution.
- Bus radio: 2.4 GHz 802.11n, one stream, 12 dB of antenna gain in total, path-loss exponent
  2.9, 55% efficiency after overhead.
- School links: 6 to 25 Mbps, shared between the schools a sender feeds, powered from 08:00
  to 16:00, down 5% of days. Receivers on the road have power all the time, except in the stress tests.

## Security: who can tamper with what

Explained step by step in [HOW_IT_WORKS.md](HOW_IT_WORKS.md), section 8.

| Threat | What stops it | Shown by |
|---|---|---|
| Someone plants a fake exam or notice on a receiver | Every file's manifest is signed at Oshodi with Ed25519. Devices hold only the public key and refuse a manifest whose signature fails. | `test_a_tampered_manifest_fails_the_signature_check` |
| Someone changes a file in transit, or a piece arrives damaged | The signed manifest lists the SHA-256 hash of every piece. A piece that does not match is thrown away and sent again. | `test_net.py`; damaged pieces counted on the dashboard |
| An unknown device connects, or pretends to be the bus | Every device has its own key. The device being called sends a random challenge, and the caller must answer it with a greeting signed in full. Anything not signed by a registered device that is meant to send there, or not answering this challenge, is turned away. | The intruder container: every attempt turned away |
| Someone records a greeting and plays it back, or a fake receiver says it already has everything | The challenge is new every time, and the whole greeting and reply are signed, so a recording or a changed reply is refused. No clock is needed. | `test_a_recorded_greeting_played_back_is_refused`, `test_an_impostor_receiver_is_refused_by_the_bus` |
| Someone floods a receiver with junk connections | Junk or silence is cut off within 5 seconds; at most 16 connections may wait at once; an address that fails three times in a minute is blocked for a minute; a quiet session is closed after a minute. | The intruder's floods: none served |
| Someone steals a receiver or the bus and reads the exam papers on it | Exams are scrambled (ChaCha20-Poly1305) with an exam key. Each school's copy of that key is locked with the school's private key (X25519) and its own release code. Receivers and the bus hold neither. | `test_exams_are_sealed_on_the_road_and_opened_only_at_their_school` |
| A school opens an exam days early | Its copy of the key opens only with its own code, sent two hours before the exam. Codes are signed by Oshodi for one school, so a fake code, or another school's, is refused. | `test_an_exam_waits_for_its_code_and_a_forged_code_is_refused`, `test_a_stolen_school_device_cannot_use_another_schools_code` |
| A stolen receiver invents deliveries so Oshodi thinks a school has its exam | Each school signs its own receipts. Receipts that are altered, signed with another key or name an unknown school are refused. | `test_receipts_must_carry_the_schools_own_signature` |
| A school's device is stolen | Oshodi withdraws its keys. The signed list travels with every greeting. Devices then stop sending to it, refuse its new receipts, and Oshodi sends it no more exam codes, so exams on it stay sealed. | `test_withdrawn_keys_spread_and_shut_the_school_out` |
| A school receives files meant for another level | Each file names its class level inside the signed manifest; schools ask only for their own levels. | The demand rules in `engine.py` and `node.py` |

What is **not** protected:

- **Lessons and videos are not sealed.** They are not secret.
- **An exam can leak once it opens**, two hours before the exam. No technology prevents a
  dishonest teacher from sharing it then.
- **Radio jamming.** Drowning the Wi-Fi in noise needs a radio answer, not software.
- **Keys are made on one computer** in this project, for convenience. In a rollout the ministry's
  signing key would be kept offline, and each device would make its own keys at installation.
- **Messages after the greeting are not signed one by one.** Someone in the middle of the Wi-Fi
  link could cut a session short, but not plant anything: files, receipts, codes and lists are each
  signed. A real rollout should add WPA3 or TLS 1.3.
- **The security review was not independent.** It was done with an AI assistant and found and fixed
  four real problems (HOW_IT_WORKS.md, section 8). A specialist's review would still be worth having
  before any real use.

## Known limits

- The "whole files, oldest first" baseline is deliberately simple. It can keep retrying one
  large file that never fits. It does not represent any particular deployed system.
- Travel speed varies by leg. Long hold-ups exist only in the stress tests, strike anywhere on the
  road with equal chance, and never close the road.
- A bus that dies halfway is towed home overnight with its files. There is no rescue the same day.
- Problems strike independently. In reality, rain or a power cut would hit several receivers at once.
- The problems were tested together, but the seventeen estimates above were each varied alone.
- The simulator checks files for damage but does not model signatures. The network version
  signs and checks every file, greeting and receipt, and seals exams until exam morning.

## Related work

- Abdeljabar and Alouini, *Bridging the Educational Divide*, [arXiv:2511.20334](https://arxiv.org/abs/2511.20334).
  A campus prototype that observed some stops are too short to move all pending data.
- Abdeljabar, Zennaro and Alouini, *Delay Tolerant Networking to Extend Connectivity in Rural
  Areas Using Public Transport Systems*, [arXiv:2512.01829](https://arxiv.org/abs/2512.01829).
- Vepsalainen and Morton (1987), the Apparent Tardiness Cost rule the scheduler adapts.

## Credits

Road geometry © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0,
routed with [OSRM](https://project-osrm.org). Buildings and side roads come from the same
OpenStreetMap data through [OpenFreeMap](https://openfreemap.org) and
[OpenMapTiles](https://openmaptiles.org). Land height is from
[Terrain Tiles on AWS](https://registry.opendata.aws/terrain-tiles/). Land colours:
[Sentinel-2 cloudless 2016](https://cloudless.eox.at) by EOX IT Services GmbH (contains modified
Copernicus Sentinel data 2016), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
with colours adjusted and open sea repainted. The map uses
[three.js](https://threejs.org) (MIT) and the Overpass font (SIL Open Font License).

This engine was written from scratch. An earlier prototype in this project was based on
[arasydafa/dtn-crypto](https://github.com/arasydafa/dtn-crypto) (MIT); none of its code is used here.

## The paper

[paper/molue.pdf](paper/molue.pdf) is a six-page write-up in the IEEE conference format:
introduction, related work, design and method, results, and conclusion with limits. Every number
in it comes from `results/` or the network runs above. To rebuild it, run `tectonic molue.tex` in
`paper/`, or upload that folder to Overleaf. The figures are read from `results/`. It can also be
read on the website, at [bit06.github.io/MOLUE/paper/](https://bit06.github.io/MOLUE/paper/).

## The video

[video/SCRIPT.md](video/SCRIPT.md) is the script and shot list for a short video.
`python video/record_clips.py` records its screen clips from the website (it needs
`pip install playwright` and `python -m playwright install ffmpeg`, and uses Microsoft Edge).
[video/EDITING_GUIDE.md](video/EDITING_GUIDE.md) explains, step by step, how to record the voice-over,
cut the clips in Clipchamp (with the exact trim points for each clip) and upload the result.

## The network in Packet Tracer

![The network in Cisco Packet Tracer](packet-tracer/screenshots/1_topology.png)

[packet-tracer/molue.pkt](packet-tracer/molue.pkt) is the network MOLUE would run on, built in Cisco Packet
Tracer 8.2.2: the depot with VLANs, the bus, three receivers and six schools, with addressing, wireless,
routing, access lists and port security. Each receiver and its schools are an island with no route to
Oshodi. An exam notice was carried from the ministry's PC to school 2B by switching the bus's Wi-Fi from
site to site, and eight checks gave the expected result: for example, a school cannot reach Oshodi, the bus cannot
reach a school's PC, and a strange PC plugged into a school's port shuts the port.

Packet Tracer has no delay-tolerant networking, so in the model the bus's role is played by hand. It
is a design of the network, not a test of MOLUE. [packet-tracer/DESIGN.md](packet-tracer/DESIGN.md) has
every setting, the steps of the demonstration, the tests and the pictures.

[molue-physical.pkt](packet-tracer/molue-physical.pkt) is the same network placed on a map. There the
bus must be driven to a receiver before its Wi-Fi connects: with the right passphrase it failed from
277 m and joined at 180 m. Distances along the road are not to scale.

![The same network in Packet Tracer's Physical view](packet-tracer/screenshots/9_physical.png)

## Licence and citation

The code and documents are released under the [MIT licence](LICENSE): anyone may use, change and
share them, as long as the copyright notice stays. Map data and imagery keep their own licences,
listed under Credits. To cite this work, use [CITATION.cff](CITATION.cff); GitHub shows a "Cite this
repository" button from it.

By David ([Bit06](https://github.com/Bit06)).
