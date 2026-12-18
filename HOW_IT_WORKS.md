# How MOLUE works, in plain words

This is the one document that explains the whole project: what it does, how each part works and
why, how it is kept safe, and what the results show. It is kept up to date with the code. Other
documents go deeper on one part:

| Document | What it covers |
|---|---|
| `README.md` | How to run everything, and every result with its full table |
| `DOCKER_GUIDE.md` | The network version step by step, and how to run it again |
| `results/summary.md` | Every number from every experiment, with confidence intervals |

---

## 1. The problem

Many rural schools in Nigeria have no internet. Teachers still need exam papers, notices from
the ministry, lesson notes and recorded lectures, and they need them on time.

Buses already drive past these villages every day. MOLUE uses one of them as a carrier. Files
are loaded onto the bus in Lagos in the morning. As it drives past a village, a small receiver
on a pole by the road picks up files over Wi-Fi, and a fixed wireless link carries them on to
schools a few kilometres away. Nothing needs the internet beyond the depot.

The hard part: the bus is in Wi-Fi range for **about a minute** at each receiver. It cannot
send everything, so it must choose what goes first.

This is a simulation study. Nothing has been tested on real hardware. The road is real (Oshodi
to Ogbomoso through Ibadan and Oyo); the receivers and schools are invented.

---

## 2. The parts

```
 Ministry --> Oshodi depot --> bus --> roadside receiver --> school --> next school
                (Lagos)                 (on a pole)          (fixed link)
```

| Part | What it is | What it does |
|---|---|---|
| **Oshodi depot** | A computer at the bus terminal, with internet | Holds every file the ministry publishes; loads the bus each morning over fast Wi-Fi |
| **Bus** | A storage box with Wi-Fi on one interstate coach | Carries files and passes them to each receiver it drives past, going and coming back |
| **Receiver** | A Wi-Fi box on a 6 m pole by the road, 8 of them | Collects files from the bus and passes them on to its schools |
| **School** | A small computer in the school office | Receives the files meant for it, and reports what arrived |

---

## 3. The journey of one file

Take an exam paper for one class level.

1. **The ministry publishes it** during office hours. It is signed (section 7) and, because it is
   an exam, sealed (section 8). It goes to the Oshodi depot.
2. **The depot loads the bus** at 05:30 the next morning. The bus is parked next to the depot's
   Wi-Fi for an hour, which is plenty: loading is never the bottleneck.
3. **The bus drives north.** At each receiver it has about a minute of Wi-Fi. The two first
   exchange lists of what they hold, then the bus sends what that receiver's schools still need,
   most valuable first (section 5).
4. **If the bus leaves mid-file**, the pieces that got through are kept. The bus passes the same
   receiver again on its way back that afternoon, and sends only the missing pieces. This is
   called **resume**.
5. **The receiver passes it on** to the schools that need it, over a fixed wireless link that
   works while the school has power (08:00 to 16:00).
6. **The school checks it** and writes a signed **receipt**. The exam stays sealed: the school
   can only open it on exam morning, when Oshodi sends a short release code (section 8).
7. **The receipt travels back**: school to receiver at once, receiver to the bus on its next pass,
   bus to Oshodi when it is back in the evening. Oshodi typically hears about a delivery
   6.6 hours after it happened.

### Files are sent in pieces

Every file is cut into pieces of 512 KB. Pieces matter in three ways:

- **Resume** works piece by piece.
- **Only changes travel.** When a lesson is updated, most pieces stay the same. A receiver that
  holds the old version already has those pieces, so only the changed ones are sent.
- **Damage is caught per piece.** A damaged piece is thrown away and only that piece is sent
  again.

### Who gets what

Each file is either for every school or for one class level (for example, only schools with
that level's classes). This is written inside the file's signed description, so nobody can
change who it is for. A school asks only for files for its own levels. A receiver collects only
what its own schools need. No school is sent another school's files, and no school is sent
everything.

---

## 4. Getting files into Oshodi

Not simulated, on purpose. Oshodi is in Lagos and has ordinary internet. The ministry publishes
about 0.5 GB of new content a day in the main scenario; even at six times that, a normal 10 Mbps
office connection uploads a day's content in under an hour. The simulator assumes a file is at
the depot the moment it is published. The bottleneck is the minute of Wi-Fi beside the road,
which is what MOLUE studies.

---

## 5. Choosing what goes first

When the bus has a minute and too much to send, it ranks every file the receiver lacks and sends
the best first. This ranking is the **scheduler**. Four were compared:

| Scheduler | Rule |
|---|---|
| Oldest first | Whatever was published first, whole files only, starting again if cut off |
| Smallest first | The smallest file first |
| Strict priority | Exams and notices first, then lessons, then videos |
| **MOLUE** | Value per byte, raised as a deadline nears and as the number of passes left before it shrinks |

MOLUE's rule comes from scheduling research (a rule called ATC). It was tuned on separate worlds
from the ones used to report results, so the results are not flattered by the tuning.

---

## 6. How the Wi-Fi is modelled

The Wi-Fi speed is not a fixed number. For each pass, second by second (`molue/radio.py`):

1. The distance from the bus to the pole is worked out from the bus's speed and whether it stops.
2. The signal weakens with distance, using a standard path-loss model for open highways.
3. Random fading is added: some passes are worse than others, and the signal flickers within a
   pass.
4. The signal strength sets the Wi-Fi data rate (802.11n rate steps), and about 55% of that is
   usable after Wi-Fi and TCP overheads.

The results were rerun with shorter radio range, lower efficiency, and Wi-Fi at a half and a
quarter of the assumed speed (README, "If the Wi-Fi is slower than assumed").

---

## 7. Signatures: proving a file is genuine

### Who signs

The ministry's exam office, at Oshodi, before a file is published. In this project the planner
(`molue/net/plan.py`) plays that role.

### How it works

Signing uses a key pair (Ed25519, a standard method used in SSH and secure messaging):

- The **private key** stays with the ministry. Only it can produce a signature.
- The **public key** is installed on every bus, receiver and school when the device is set up.
  It can check a signature but cannot make one.

For each file, the ministry writes a short description, the **manifest**: its name, version,
class level, deadline, and a fingerprint (a SHA-256 hash) of every piece. It then signs the
manifest. A signature is a 64-byte number that only the private key could have produced for
exactly that manifest.

When a device receives a manifest, it checks the signature with the public key. If anyone has
changed anything (the deadline, the class level, one piece's fingerprint), the check fails and
the device refuses the file. When pieces arrive, each piece's fingerprint is checked against the
signed list, so a changed or damaged piece is caught.

In short: the signature protects the manifest, and the manifest protects every piece.

### Receipts are signed too

Each school has its own key pair and signs every receipt. Devices check the signature before
passing a receipt on, so nobody, not even someone holding a stolen receiver, can make Oshodi
believe a school received an exam it never got.

---

## 8. Keeping exams secret until the exam

Signatures stop changes, but not reading. Without sealing, anyone who stole a receiver could read
the exam papers on it, and a school could open them days before the exam. Exams are now sealed
with a key made of **two halves**, and both are needed to open them (`molue/net/seal.py`):

1. **The arrival half** travels with the exam. Oshodi makes a random value for each exam and
   locks a copy of it for every school that needs the exam, using that school's public key
   (X25519). The locked copies go in the exam's signed manifest.
2. **The release code** does not travel with the exam. It is 16 letters and digits, such as
   `K7QD-3MXA-PL2W-9RTB`. Oshodi sends it to each school on exam morning, two hours before the
   exam. In a real rollout it would go by SMS, which reaches most villages; a code this short can
   be typed in by hand. In the demo it is a direct message from Oshodi, not carried by the bus.

Every piece of the exam is scrambled with the key made from both halves (ChaCha20-Poly1305).

| Who has what | Arrival half | Release code | Can read the exam? |
|---|---|---|---|
| A thief with a receiver or the bus | locked copies only | no | No |
| Someone who reads the SMS | no | yes | No |
| The school, before exam morning | yes (its own copy) | no | No |
| The school, on exam morning | yes | yes | **Yes** |

The release code is signed by Oshodi, so a fake code is refused. The release time is written in
the signed manifest, so the school office screen can show when each exam will open.

Pieces are scrambled the same way every time, so a piece shared by two versions of an exam is
still sent only once. The cost is about 28 bytes per piece and 92 bytes per school per exam:
nothing next to a 3 MB exam. The SMS is not carried by the bus, so it costs no Wi-Fi time.

The tests check that no receiver or bus ever holds a readable exam piece, that a school cannot
open an exam before its code arrives, that it opens every exam once the code comes, that a forged
code is refused, and that one school's key does not open another school's copy.

### Only registered devices are let in

Every bus, receiver, school and the depot has its own key pair, registered with Oshodi. Each
time two devices connect, both sign a short greeting: who they are, who they are talking to, and
the time. A device answers only if:

- the greeting is signed by a registered device,
- it was made for this device (it cannot be passed on to another),
- it is less than two minutes old (it cannot be recorded and played back later), and
- that device is one that is supposed to send to it.

Anything else is turned away after one small message, before any work is done.

### Flooding: junk connections

Someone near a receiver could open many connections at once to keep it busy. Now:

- a connection that does not greet within 5 seconds, or sends junk, is closed;
- at most 16 connections can wait at the door at once; the rest are closed at once;
- an address that fails three times within a minute is blocked for a minute;
- a session that goes quiet for a minute is closed.

The intruder in the demo floods a receiver with 30 junk connections every minute or so. None are
served, and genuine deliveries carry on. (When every device runs on one computer, they share one
address, so address blocking is switched off there; in Docker each device has its own.)

### Shutting out a stolen school device

If a school's device is stolen, Oshodi withdraws its keys. A signed list of withdrawn schools
travels with every greeting, so it spreads along the same path as the files, and by SMS with the
next exam code. Once a device has the list:

- it stops sending files to that school, even partway through an open link;
- it refuses any new receipt signed with that school's key;
- if the school tries to connect, it is turned away at the door;
- Oshodi never sends it another exam code, so exams already on the stolen device stay sealed
  forever.

The list is signed by Oshodi, so nobody can add or remove a school. The tests check that the list
reaches every device, that nothing more reaches the school once the device that feeds it knows,
and that no code is sent to it afterwards.

### Keys in a real rollout

In this project all keys are made by the planner, on one computer, for convenience. In practice:

- **The ministry's signing key** would be made and kept on a computer that is never connected to
  the internet. Files and lists are signed there, then copied to the depot.
- **Each device makes its own key pair** when it is installed, and only its public half is sent to
  Oshodi and registered. The private half never leaves the device.
- **A replacement device** gets new keys; the old device's keys are withdrawn.

### What is still not protected

- **Lessons and videos are not sealed.** They are not secret, so sealing them would add work for no
  gain.
- **A school can share an exam after it opens.** Once the code arrives two hours before the exam,
  a dishonest teacher could leak it. No technology fixes that; it shortens the window to two hours.
- **Radio jamming.** Someone could drown the Wi-Fi with noise. That needs a stronger radio or a
  different channel, not software.
- **Nothing here has been checked by a security expert.** The methods are standard (Ed25519,
  X25519, ChaCha20-Poly1305, SHA-256, from the `cryptography` library), but the design has not been
  reviewed.

---

## 9. File sizes: what is real and what is scaled

The **simulator** uses full, real sizes: a typical exam is 3 MB, a lesson 40 MB, a video 60 MB.

The **network version** runs on one laptop, so it makes every file and every link **50 times
smaller**, and runs time 10 to 600 times faster. Bytes and time are scaled together, so what fits
in a minute of Wi-Fi stays the same. This is scaling for the demonstration, not compression:
the files are simply generated smaller. MOLUE does not compress files. Most teaching material is
already compressed (video, audio, PDF), so compressing again would save little.

The daily amount published was tested from 0.25 to 3.2 GB a day (README, "How much one bus can
carry").

---

## 10. Two versions, and why both

| | Simulator (`molue/`) | Network version (`molue/net/`) |
|---|---|---|
| What it is | A model that counts bytes over three weeks | Real programs, one per device, sending real bytes |
| Used for | All the results: 30 worlds per experiment | Checking that real software behaves like the model |
| Scale | Real sizes, 8 receivers, about 16 schools | 50 times smaller, 3 receivers, 6 schools |
| Security | Counts the cost of signatures | Real signatures, sealed exams with exam-morning codes, signed greetings and receipts, withdrawn keys, an attacker who also floods |

The network version takes its trips, Wi-Fi speeds and files from the simulator, then moves real
bytes. In Docker, over three simulated days, it made all 143 deliveries the simulator expected,
no others, typically within 16 seconds of the simulator's times. A ten-day run checked that it does
not drift: 347 of 349 deliveries, none extra, every day from 2 to 10 at 100%, no device errors.
One file missed its window and came on the next pass, 3.7 hours late; the 2 missing were due on
the last day.

### The website

Both can be seen online at **https://bit06.github.io/MOLUE/**, with no installation:

- **The 3D map** is a static page, so it runs in the browser exactly as it does on a laptop.
- **The network version** cannot run on a free website: it needs a dozen programs running at once,
  and free hosts that run programs now either sleep, run very slowly or need a card. So the
  website shows a **recording** of one real run instead. `record_replay.py` starts the devices on a
  laptop, saves what the dashboard receives once a second, and the dashboard plays it back with
  pause, speed and a time slider. Nothing in the recording is edited. The page says plainly that
  it is a recording, and the run can be repeated live from the code.

The site is published by GitHub Pages, which is free, never sleeps, and is tied to the code. Each
push to GitHub rebuilds it (`build_site.py` copies the files; `.github/workflows/pages.yml` publishes
them).

The site also has the paper at `paper/`: the six pages as images, which show on any phone, and the
PDF to download. After the paper changes, `python paper/make_pages.py` remakes the images.

### The video

`video/SCRIPT.md` is the script and shot list for a short video (about 2 minutes 45 seconds).
`python video/record_clips.py` serves the built site, opens Edge with Playwright, plays each shot
(clicking the same buttons a person would) and saves it as a silent 1080p clip in `video/clips/`.
The narration is recorded by hand and the two are put together in Clipchamp. The script was
checked against the recorded clips, so every line describes what is on screen. The clips are
large and are not stored on GitHub; run the script again to remake them.

---

## 11. What the results say

All from 30 simulated three-week runs (full tables in `README.md`).

| Finding | Numbers |
|---|---|
| Sending important files first is the biggest win | 73% of value on time with oldest-first, 98.5% with strict priority |
| MOLUE is slightly better in normal conditions | 98.8% against 98.5%; the worst-served school 90.4% against 85.8% |
| Exams always arrive | 100% on time in the main design |
| MOLUE pulls ahead under heavy load | At 1.6 GB a day: videos 58.5% on time against 30.8% |
| It holds up when Wi-Fi is poor | At a quarter of the Wi-Fi speed: 89.1% of value, every exam on time |
| Losing a receiver hurts most | 3 of 8 stolen: 89.3% of value; the worst school 64.4% |
| Everything going wrong at once | 81.9% of value, 89.7% of exams |
| Receipts tell Oshodi who is missing an exam | The evening list is right 92 to 100% of the time, but only 66% when the bus breaks down halfway and comes home late |
| Using receipts to plan loading barely helps | At most +0.02 points: the roadside minute is the bottleneck |

---

## 12. Limits to admit first

- **No hardware.** Everything is simulated or runs on one laptop.
- **Many numbers are estimates** (file sizes, publishing rates, how often things break). Each was
  varied from low to high, and the conclusions held.
- **Problems strike independently.** In reality, rain or a power cut would hit several receivers
  at once.
- **The network version imitates the Wi-Fi speed**; it does not model the radio itself.
- **Keys are made centrally** in this project, and the design has not had a security review
  (section 8).

---

## 13. Where things are in the code

| File | What it does |
|---|---|
| `molue/config.py` | Every number the simulator uses, in one place |
| `molue/world.py` | Builds the road, receivers, schools, bus trips and files |
| `molue/radio.py` | The Wi-Fi model |
| `molue/engine.py` | Moves pieces over each window; resume, changes only, damage, receipts |
| `molue/policies.py` | The schedulers |
| `molue/metrics.py` | The scores, and what Oshodi learns from receipts |
| `experiments.py`, `plots.py` | Runs every experiment and draws the figures |
| `molue/net/plan.py` | Plans the network version, signs and seals files, makes keys |
| `molue/net/node.py` | One device: greetings and door limits, receiving, checking, choosing, sending, receipts, exam codes, withdrawn keys |
| `molue/net/seal.py` | Sealing exams with two halves, release codes, opening |
| `molue/net/dashboard.py`, `molue/net/web/` | The live dashboard, which can also play back a recording |
| `record_replay.py` | Records one run of the network version for the website |
| `long_run.py` | Runs the network version for ten days and compares it with the simulator |
| `site/`, `build_site.py`, `.github/workflows/pages.yml` | The website: front page, recording, how it is built and published |
| `web/` | The 3D map of the route |
| `tests/` | 83 automatic checks |
| `LICENSE`, `CITATION.cff` | MIT licence; how to cite the work |
| `paper/molue.tex`, `paper/molue.pdf` | The research paper (IEEE format), built with Tectonic; figures from `results/` |
| `paper/make_pages.py`, `site/paper/` | The paper's page on the website, as page images |
| `video/SCRIPT.md`, `video/record_clips.py` | The video's script, and the program that records its screen clips |
