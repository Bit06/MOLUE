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
   can only open it on exam morning, when Oshodi sends it its own short release code (section 8).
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
the exam papers on it, and a school could open them days before the exam. Exams are sealed
(`molue/net/seal.py`):

- Every exam has one random **exam key**, and every piece is scrambled with it (ChaCha20-Poly1305).
- For each school that needs the exam, Oshodi locks a copy of the exam key that opens only with
  **two things together**: the school's **private key** (X25519), which never leaves its device,
  and the school's **own release code**. The locked copies travel in the exam's signed manifest.
- The **release code** is 16 letters and digits, such as `K7QD-3MXA-PL2W-9RTB`. Every school gets a
  different one. Oshodi sends it to that school alone on exam morning, two hours before the exam. In
  a real rollout it would go by SMS, which reaches most villages; a code this short can be typed in
  by hand. In the demo it is a direct message from Oshodi, not carried by the bus.

| Who has what | School's private key | That school's code | Can read the exam? |
|---|---|---|---|
| A thief with a receiver or the bus | no | no | No |
| Someone who reads the school's SMS | no | yes | No |
| The school, before exam morning | yes | no | No |
| The school, on exam morning | yes | yes | **Yes** |
| A thief with a stolen school device, after Oshodi withdraws it | yes | never sent; another school's code does not fit | No |

The release code is signed by Oshodi for one school and one exam, so a fake code, or a code meant
for another school, is refused. The release time is written in the signed manifest, so the school
office screen can show when each exam will open.

Pieces are scrambled the same way every time: the nonce (a number that must never be used twice
with the same key for different data) is made from the exam key and the piece's own content. So a
piece that two versions of an exam share is still sent only once, and two different pieces never
share a nonce. The cost is about 28 bytes per piece and 92 bytes per school per exam: nothing next
to a 3 MB exam. The SMS is not carried by the bus, so it costs no Wi-Fi time.

The tests check that no receiver or bus ever holds a readable exam piece, that a school cannot
open an exam before its code arrives, that it opens every exam once the code comes, that a forged
code or another school's code is refused, and that one school's key does not open another school's
copy.

### Only registered devices are let in

Every bus, receiver, school and the depot has its own key pair, registered with Oshodi. When one
device calls another:

1. The device being called sends a **challenge**: 16 random bytes, new every time.
2. The caller sends its greeting: who it is, who it is calling, the challenge it was given, a
   challenge of its own, and the list of withdrawn schools. **All of it** is signed with its key.
3. The called device checks the greeting and replies with what it holds and its receipts, signed
   over the caller's challenge.

A device answers only if the greeting is signed by a registered device that is supposed to send to
it, was made for this device, and answers the challenge it has just sent. A recorded greeting is
useless, because the next challenge is different. Nothing in a greeting or a reply can be changed on
the way, because the signature covers all of it. No clock is involved, so a device whose clock has
drifted still lets the right devices in. Anything else is turned away, before any work is done.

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

### The security review (December 2026)

The design above was attacked on purpose: replaying messages, reusing keys, wrong clocks, the time
a withdrawal takes to spread, and what a stolen bus, receiver or school device could do. Each attack
was first run against the code, then fixed, then turned into a test in `tests/test_attacks.py`.

| # | What was wrong | What an attacker could do | Now |
|---|---|---|---|
| 1 | Every school got the **same release code** for an exam | Open exams on a stolen school device with any other school's SMS, although Oshodi had stopped sending it codes | **Fixed.** Each school has its own code, and its copy of the exam key needs that code |
| 2 | A greeting's signature covered only who, to whom and when, and a greeting stayed valid for two minutes | Play a recorded greeting back within two minutes; or, as a fake receiver, tell the bus "I already have everything", so the bus sends nothing and its schools miss their files | **Fixed.** Challenge and reply; the whole greeting is signed |
| 3 | The greeting check used each device's own clock | Nothing on purpose, but a roadside pole with no internet time whose clock drifts by two minutes would turn everyone away | **Fixed.** No clock is used |
| 4 | A piece's nonce came from its number, not its content | Safe in the demo only because a changed piece gets a new number. In a real system, two versions of an exam would share nonces, and anyone holding both could learn how they differ | **Fixed.** The nonce comes from the content |
| 5 | Messages after the greeting are not signed one by one | Someone in the middle of the Wi-Fi link could cut or garble a session. They cannot plant files, receipts, codes or lists, which are all signed or hashed on their own | **Not fixed**; see below |
| 6 | A withdrawal reaches a receiver only when the bus brings it | For up to about a day, a stolen school device can still receive lessons and videos. Not exams: Oshodi stops its codes at once | **Accepted**: those files are not secret |
| 7 | A message could be up to 64 MB | Make a device hold 64 MB per connection | **Fixed.** 4 MB, more than any real piece or manifest |

What already held and is still tested: forged or changed files, receipts, codes and withdrawal lists
are refused; an old withdrawal list cannot replace a newer one; a code for one exam does not open
another; damaged pieces are caught.

**After the fixes,** the whole network was run for three simulated days at normal speed, with an
intruder, a flood, 0.2% damaged pieces and one school withdrawn halfway. Results: 135 of 136
expected deliveries made, none extra; the intruder was turned away 54 times and accepted 0; 0 of
540 flood connections were served; all 10 exams opened on time; 0 arrivals at the withdrawn school
after its withdrawal; 0 errors. The one missed delivery was traced: the bus ran out of time on its
last stop at receiver 1 while sending its last file (118 of 215 pieces arrived, and they are kept
for the next pass). The same run on the code before the review made all 136, so this is a window
cut close, made worse by random damaged pieces that must be sent again, not a security fault.

### What is still not protected

- **Messages after the greeting** (finding 5). A real rollout should run the links over WPA3 Wi-Fi
  or TLS 1.3 with each device's certificate, which signs every message. Building that was beyond
  this project; the end-to-end signatures already stop anyone planting content.
- **A withdrawn school that feeds another school** cuts that school off too, until a new device is
  installed. That is the safe choice, but the second school needs another route meanwhile.
- **The ministry's signing key** is a single point of failure: whoever holds it can sign anything.
  It must be kept offline (below).
- **Lessons and videos are not sealed.** They are not secret, so sealing them would add work for no
  gain.
- **A school can share an exam after it opens.** Once the code arrives two hours before the exam,
  a dishonest teacher could leak it. No technology fixes that; it shortens the window to two hours.
- **Radio jamming.** Someone could drown the Wi-Fi with noise. That needs a stronger radio or a
  different channel, not software.
- **The review was not independent.** It was done with an AI assistant, using standard methods
  (Ed25519, X25519, ChaCha20-Poly1305, HKDF, SHA-256, from the `cryptography` library). It found and
  fixed real problems, but a review by a security specialist would still be worth having before any
  real use.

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
  it is a recording, and the run can be repeated live from the code. The recording was made
  again after the security review (18 December 2026), so it shows the new greeting; at its end
  it matches the check above: 135 of 136 deliveries, 0 intruders accepted, 10 exams opened.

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
large and are not stored on GitHub; run the script again to remake them. `video/EDITING_GUIDE.md`
gives the full editing steps: where each file is, how to record the voice, the exact trim points and
speeds for each clip in Clipchamp, captions, export and upload.

### The network in Packet Tracer

![The network in Cisco Packet Tracer](packet-tracer/screenshots/1_topology.png)

`packet-tracer/molue.pkt` is the network MOLUE would run on, built in Cisco Packet Tracer 8.2.2, and
`packet-tracer/DESIGN.md` explains every setting in it. It has 31 devices. Each receiver and its schools form an island with no route to Oshodi or to each other,
since the villages have no internet. The depot uses VLANs (staff, servers, bus yard, management)
on a router-on-a-stick. Each site has its own Wi-Fi passphrase, the bus may reach only the store on
each pole (an access list), schools may only read from the store (FTP accounts), routers are managed
over SSH from one place, and each school's switch port accepts only its own device. A withdrawn
school is shown as an access list on its receiver. Packet Tracer cannot carry and forward files by
itself, so the demonstration carries one file from Oshodi to a school by hand, switching the bus's
Wi-Fi from site to site.

`packet-tracer/molue-physical.pkt` is the same network placed on a map in Packet Tracer's Physical
view: the depot, three receivers and six schools as separate sites. There the bus only gets a
receiver's Wi-Fi when it is near it: with the right name and passphrase it failed at 8.5 km, 674 m and
277 m, and connected at 180 m. The file was carried from Oshodi to school 2B on this map too. The road
is not to scale (Packet Tracer's map is 20 km wide), the range is Packet Tracer's default and not a
result, and the 2 to 3 km school links are cables standing in for radio links.

The demonstration and all eight tests were run in the model and gave the expected result. Building it
also changed the plan: a school PC that was switched off and on asked for an address before its switch
port was ready, and stayed offline, so the ports for end devices now use `portfast` (the port opens at
once) with `bpduguard` (it shuts if someone plugs a switch in). The model shows that the network can be
configured with standard equipment. It does not test MOLUE's scheduling or signing; the simulator and the
network version do that.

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
| `molue/net/node.py` | One device: challenge handshake and door limits, receiving, checking, choosing, sending, receipts, exam codes, withdrawn keys |
| `molue/net/seal.py` | Sealing exams: one exam key, locked for each school with its key and its own code |
| `molue/net/dashboard.py`, `molue/net/web/` | The live dashboard, which can also play back a recording |
| `record_replay.py` | Records one run of the network version for the website |
| `long_run.py` | Runs the network version for ten days and compares it with the simulator |
| `site/`, `build_site.py`, `.github/workflows/pages.yml` | The website: front page, recording, how it is built and published |
| `web/` | The 3D map of the route |
| `tests/` | 93 automatic checks; `test_attacks.py` holds the security review's attacks |
| `LICENSE`, `CITATION.cff` | MIT licence; how to cite the work |
| `paper/molue.tex`, `paper/molue.pdf` | The research paper (IEEE format), built with Tectonic; figures from `results/` |
| `paper/make_pages.py`, `site/paper/` | The paper's page on the website, as page images |
| `video/SCRIPT.md`, `video/record_clips.py` | The video's script, and the program that records its screen clips |
| `video/EDITING_GUIDE.md` | How to record the voice and edit the clips into the finished video |
| `packet-tracer/molue.pkt` | The network, built in Cisco Packet Tracer |
| `packet-tracer/molue-physical.pkt` | The same network placed on a map (Physical view) |
| `packet-tracer/DESIGN.md`, `packet-tracer/screenshots/` | Its design, every setting, the tests, and pictures from the running model |
