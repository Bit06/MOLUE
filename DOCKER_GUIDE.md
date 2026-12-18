# The MOLUE network version: what was built, why, and how to run it

This guide explains the Docker version of MOLUE from the start. Read it top to bottom once; after
that, part 4 is the checklist for running it again on any computer.

---

## 1. Why build a network version at all?

The simulator (`molue/engine.py`) is a model. It counts bytes: "this window could carry 400 MB,
so these files fit". A reviewer can fairly ask whether a real program would behave the same, with
real connections, real files, real delays and connections that drop in the middle of a file.

The network version answers that. Every device is a separate program with its own storage, and
files cross real network connections between them. Then the results are compared with the
simulator's.

**Result:** they agree. In Docker, over three simulated days, the devices made all 143 deliveries
the simulator expected, and no others. Arrival times were typically 16 seconds from the
simulator's, and never more than 4.5 minutes apart.

That sentence is worth putting in the paper: the simulator's numbers still hold when real bytes
cross real connections.

---

## 2. What it is, in plain words

```
                Oshodi depot
                     |  (bus parked at the terminal, fast Wi-Fi)
                    bus
           /         |          \      (bus drives past, about a minute of Wi-Fi each)
   receiver-1   receiver-2   receiver-3
     |    \        |    \       |    \   (fixed links, only while schools have power)
  school-1a  ...  school-2a ... school-3a ...
     |
  school-1b   (some schools are reached through another school)

  dashboard: asks every device what it holds and shows it in the browser
  intruder (optional): keeps trying to plant fake files on receiver-1
```

| Container | What it does |
|---|---|
| `planner` | Runs once at the start. Asks the simulator for one small world: 3 receivers, 6 schools, 3 days of files. Makes every device's keys, signs every file, seals the exams. Then exits. |
| `depot` | Oshodi. Holds every file from the moment it is published, loads the bus each morning, and sends each exam's release code on exam morning. |
| `bus` | Receives from the depot, then passes files to each receiver while in range. |
| `receiver-1` to `-3` | Roadside poles. Receive from the bus, pass files on to their schools. |
| `school-1a` to `-3b` | Receive files and record when each one arrived. |
| `dashboard` | The web page at http://localhost:8080. |
| `intruder` | Only with `--profile attack`. Pretends to be the bus with the wrong key, and every few rounds floods a receiver with 30 junk connections. |

All of them run from **one image** (`molue-net`, 332 MB). Only the name passed in
(`MOLUE_NAME`) changes what each container does.

---

## 3. How it works, and why each choice was made

### 3.1 The simulator plans the world; the network moves real bytes

`molue/net/plan.py` builds a world with the same code the experiments use (`build_world`) and
writes `plan.json`: when the bus meets each receiver, how fast the Wi-Fi is **every second** of
each window, which files are published and when, and the deadlines.

**Why:** both versions then face exactly the same trips and files, so any difference comes from
the real network, not from luck. It also means the network version reuses the real MOLUE
scheduler (`molue/policies.py`), not a copy that could drift apart from it.

### 3.2 Each window is a real connection, slowed to the simulated speed

When a window opens, the sender connects to the receiver over TCP. Before writing each message, it
waits until the simulated link could have carried that many bytes by then
(`send()` → `put()` in `molue/net/node.py`). When the window ends, the connection is closed,
wherever it is.

**Why:** this is what makes a cut-off real. A piece that was half sent when the bus left is
genuinely lost, and the next pass genuinely has to carry it again.

### 3.3 The protocol, step by step

1. **Hello.** The receiver sends a random challenge. The sender answers with a greeting signed
   with its own key: who it is, who it is talking to, the challenge, a challenge of its own and the
   newest list of withdrawn schools. The receiver checks it (3.4c) and answers with its own signed
   greeting, which says what it already holds: each file's newest complete version and short names
   of the pieces it has.
2. **Choose.** The sender ranks what the receiver lacks with the MOLUE scheduler (value per byte,
   adjusted for deadlines and how many visits are left) and picks the best file.
3. **Manifest.** The sender sends the file's signed manifest: name, version, deadline and the SHA-256
   hash of every piece.
4. **Pieces.** The sender sends only the pieces the receiver lacks.
5. **Result.** The receiver checks every piece against its hash and replies with any that failed.
   The sender sends those again.
6. Back to step 2, until the window closes or nothing is left.

### 3.4 Files are signed, and every piece is checked

`plan.py` makes an Ed25519 key pair, signs every manifest, and gives devices only the public key.
A device keeps a manifest only if the signature is valid, and a piece only if its hash matches.

**Why:** schools must be able to trust an exam paper that arrived from a roadside pole. The
intruder container shows the check working: every fake file is refused.

**Why sign in advance:** it is how a ministry would do it. Files are signed once, before they
leave, and the signing key never needs to be on the bus or a pole.

### 3.4b Exams are sealed until exam morning

Each exam is scrambled with its own exam key (`molue/net/seal.py`). For every school that needs it,
a copy of that key travels with the exam, locked so that it opens only with **both** the school's
private key and the school's own release code. The bus and receivers carry only scrambled pieces
and locked copies.

- **The release code**, 16 letters and digits such as `K7QD-3MXA-PL2W-9RTB`, is different for every
  school and stays at Oshodi. The depot sends each school its own code `MOLUE_RELEASE_HOURS` before
  the exam (2 hours by default). In reality this would be an SMS; in the demo it is a direct message
  from the depot, not carried by the bus. The code is signed by Oshodi for that school, so a fake
  code, or another school's, is refused.

A school with the exam but not the code keeps it sealed, and the School office screen says when
the code is due. **Why:** a stolen receiver reveals nothing, and a school cannot open an exam days
early. With the default 2 hours, codes for the demo's exams fall after a 3-day run ends, so set
`MOLUE_RELEASE_HOURS=60` to watch exams open.

### 3.4c Only registered devices are let in

Every device has its own key pair; the planner writes them to `device_keys.json` and the public
halves into the plan. The device being called first sends a random challenge; the caller's
greeting names itself, the device it is meant for and that challenge, and all of it is signed. A
device answers only a greeting signed by a registered device that is allowed to send to it, made
for itself, and answering the challenge it has just sent, so a recorded greeting cannot be played
back. No clock is involved. Anything else is turned away.

**Flooding:** a connection must greet within 5 seconds and may not send more than 16 KB in its
greeting; at most 16 connections may wait at the door; an address that fails three times in a
minute is blocked for a minute; an idle session is closed after a minute. In Docker each container
has its own address, so blocking works per device. Without Docker all devices share one address,
so blocking is switched off there and only the other limits apply.

### 3.4d Withdrawing a stolen school's keys

`MOLUE_WITHDRAW=school-3b@1.5` tells the planner that school 3B's device is stolen at day 1, 12:00.
The planner signs a list of withdrawn schools for that time (kept in `oshodi.json`, which only the
depot reads). From then the depot attaches the list to every greeting, so it spreads along the
same path as the files. A device with the list stops sending to that school, even partway through
a link, refuses its new receipts and turns it away at the door. The depot holds back its exam
codes, so exams already on the stolen device stay sealed.

### 3.5 Only changes travel

Pieces are stored under their hash. If version 2 of a lesson shares 90% of its pieces with version
1, a school that has version 1 already holds those pieces, so only the new 10% is sent.

### 3.6 Resume

Pieces that arrived are kept even if the file is unfinished. The next pass sends only what is
still missing.

### 3.7 Receipts: Oshodi learns what arrived

When a school finishes a file, it writes a receipt: which school, which file, which version and
when it arrived. Receipts travel the opposite way to files, on links that already exist: school to
receiver, receiver to the bus as it drives past, and the bus to Oshodi when it is back in the
evening. They ride on replies the devices already send, so no extra connection is needed for
them, and a school two hops away reports through the school in between.

**Why:** without receipts, the ministry sends files and hopes. With them, Oshodi knows which
schools have the exam paper, and which do not, before the next morning's bus leaves.

**Signed by the school.** Each school has its own key and signs every receipt. Every device on
the way checks the signature before passing a receipt on, so a stolen receiver cannot invent a
delivery to make Oshodi think a school has its exam paper. The planner makes every device's keys
and writes them to `device_keys.json`; in reality each device would make its own keys at
installation and send only the public half to Oshodi.

**The cost:** news is slow. A delivery is typically known at Oshodi about 7 hours after it
happened, because it waits for the next bus. The dashboard shows this delay openly.

**The evening stop.** The bus stops at Oshodi for ten minutes each evening only to hand over
receipts. It loads no files then, so the trips match the simulator's and the comparison stays fair.

### 3.8 Time runs fast, and files are smaller

A real three-week run would take three weeks, so the demo is scaled:

| | Simulator | Network version |
|---|---|---|
| File and link sizes | real | 50 times smaller |
| Time while the bus is near a receiver | real | 10 times faster |
| Time while parked at Oshodi | real | 120 times faster |
| Time in between | real | 600 times faster |
| One simulated day | 24 hours | about 5 minutes |

Bytes and time are scaled the same way everywhere, so what fits in a window stays the same. The
first simulated day is skipped, because nothing has been published before the first bus leaves.

**Why the clock slows near receivers:** that is where the interesting part happens, and a slower
clock keeps the real network speed low enough for a laptop. Every device builds the same clock
from `plan.json`, so they agree without talking to each other.

### 3.9 The dashboard

`molue/net/dashboard.py` asks each device for its status (port 8001) once a second.
`molue/net/web/` draws two views:

- **Network:** the road, the bus, every device's files, transfers happening now, a protection count
  (fake files refused, damaged pieces resent, cut-offs), a live check against the simulator, and
  what Oshodi knows: how many deliveries each school has reported, and how late that news arrives.
- **School office:** for one school, what has arrived, whether it was on time and whether Oshodi knows yet, what was updated,
  what is still coming with its deadline, and when the next bus passes.

---

## 4. How to run it again

### 4.1 What you need

- Windows 10 or 11 with **Docker Desktop**, which also installs WSL 2. (Mac and Linux work too;
  skip the Windows-only steps.)
- About 2 GB of free disk space and 1 to 2 GB of free memory.
- The project folder. The commands below assume PowerShell is open in it.

### 4.2 One-time setup (Windows)

**a) Cap Docker's memory**, so it cannot take memory other programs need. Create the file
`.wslconfig` in your user folder (`%USERPROFILE%`) containing:

```
[wsl2]
memory=3GB
processors=2
swap=2GB

[experimental]
autoMemoryReclaim=gradual
```

To check it took effect, start Docker Desktop, then run this. It should print about 3 GB and 2 CPUs:

```powershell
docker info --format "memory: {{.MemTotal}}  cpus: {{.NCPU}}"
```

To undo the cap, delete the file and run `wsl --shutdown`.

**b) Only if your antivirus scans HTTPS (Avast does).** Avast re-signs every secure website with its own
certificate. Windows trusts that certificate; the Linux containers do not, so `pip` inside the build
fails with `CERTIFICATE_VERIFY_FAILED`. Instead of turning Avast off or skipping security checks,
download the two packages with Windows Python into a `wheels` folder. The build installs from
there when the folder exists:

```powershell
.venv\Scripts\python -m pip download --dest wheels --only-binary=:all: --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --python-version 3.12 "numpy>=2,<3" "cryptography>=44,<52"
```

On a computer without Avast or similar software, skip this step: the build downloads normally.
`wheels/` is listed in `.gitignore`, so it never goes to GitHub.

### 4.3 Every time

1. Start **Docker Desktop** and wait until it says it is running.
2. Build and start everything, including the intruder:

   ```powershell
   docker compose --profile attack up --build -d
   ```

   Leave out `--profile attack` to run without the intruder.
3. Open **http://localhost:8080**. Within a minute the bus starts loading at Oshodi. Three
   simulated days take about 15 minutes.
4. Useful while it runs:

   ```powershell
   docker compose ps                   # is every device up?
   docker stats --no-stream            # memory and processor use of each container
   docker compose logs bus             # what one device printed
   ```

5. Stop and remove everything, including the plan:

   ```powershell
   docker compose --profile attack down -v
   ```

6. Quit Docker Desktop to give its memory back:

   ```powershell
   docker desktop stop
   ```

### 4.4 Settings

Put these before the command in PowerShell, for example `$env:MOLUE_DAYS=2`, then
`docker compose up -d`. Run `Remove-Item Env:MOLUE_DAYS` afterwards to go back to the default.

| Setting | Default | Meaning |
|---|---|---|
| `MOLUE_DAYS` | 3 | Simulated days with files to carry |
| `MOLUE_SEED` | 2 | Which simulated world |
| `MOLUE_POLICY` | molue | `molue`, `priority`, `smallest`, `density`, `edf` or `fifo`: lets you compare schedulers on the real network |
| `MOLUE_DAMAGE` | 0.002 | Share of pieces damaged on the way, to show they are caught |
| `MOLUE_RELEASE_HOURS` | 2 | Hours before each exam that the depot sends its release code. Use 60 to see exams open during a short run |
| `MOLUE_WITHDRAW` | none | Withdraw a school's keys at a given day, for example `school-3b@1.5` |

### 4.5 Without Docker

The same devices can run as one Python program, each with its own port and folder. This is how
the automatic tests run, and it is a fallback if Docker is unavailable:

```powershell
.venv\Scripts\python -m molue.net.local
```

Then open http://localhost:8080. Stop it with Ctrl+C.

### 4.5b The recording on the website

Free websites cannot run a dozen programs at once, so https://bit06.github.io/MOLUE/network/ plays
back a recording of one run instead. To make a new one:

```powershell
.venv\Scripts\python record_replay.py
.venv\Scripts\python build_site.py
.venv\Scripts\python -m http.server -d _site 8000
```

The first command runs the devices for three simulated days (about 15 minutes), with exam codes
sent 60 hours early and school 3B's keys withdrawn on day 3, and saves what the dashboard sees once
a second. The second puts the website together, and the third shows it at http://localhost:8000.
Pushing to GitHub publishes it.

### 4.6 The tests

```powershell
.venv\Scripts\python -m pytest
```

93 checks, about three minutes. The 16 in `tests/test_net.py` cover the network version: files reach
schools as the simulator predicts, every stored piece matches its signed hash, damaged pieces are
resent, a changed manifest fails its signature check, a cut connection keeps the pieces that
arrived, and the clock runs at the right speeds. For security they check that the intruder is
turned away at the door and none of its flood is served; that greetings with the wrong key, for
the wrong device or answering an old challenge are refused, and a failing address is blocked; that receipts reach
Oshodi, are true, and are refused if changed or signed by anyone else; that no receiver or bus ever
holds a readable exam piece; that an exam stays sealed until its code arrives and a forged code is
refused; that one school's key does not open another's copy; and that a withdrawn school's list
spreads to every device, after which the school gets no files, receipts or codes. The 10 in
`tests/test_attacks.py` run the attacks from the security review (HOW_IT_WORKS.md, section 8):
another school's code, a played-back greeting, a changed reply, a fake receiver, clocks that
disagree, shared nonces, oversized messages and an old withdrawal list.

---

## 5. The files

| File | What it does |
|---|---|
| `molue/net/plan.py` | Builds the world with the simulator, signs every file, writes `plan.json` and `manifests.json` |
| `molue/net/seal.py` | Seals each exam with its own key, locked for each school with that school's key and its own exam-morning code |
| `molue/net/common.py` | The shared clock, link speed curve, message format and a tiny web server |
| `molue/net/node.py` | One device: storing, checking, choosing and sending files, plus the intruder |
| `molue/net/dashboard.py` | Serves the web page and gathers every device's status |
| `molue/net/web/` | The dashboard page: `index.html`, `style.css`, `app.js` |
| `molue/net/local.py` | Runs every device in one Python program, without Docker |
| `Dockerfile` | The one image every container uses |
| `compose.yaml` | Lists the containers and their limits: 96 MB of memory and half a processor core each |
| `.dockerignore` | Sends Docker only `molue/`, `data/road.json` and `wheels/` |
| `tests/test_net.py` | The network tests |
| `tests/test_attacks.py` | The attacks from the security review |

---

## 6. Problems found along the way, and how they were fixed

| Problem | Cause | Fix |
|---|---|---|
| No file reached any school | A school's link opened at 08:00, before the receiver had anything, and the session ended at once | Links to schools stay open and send as soon as new pieces arrive, as in the simulator |
| A cut connection lost pieces that had already arrived | Windows throws away unread data when a connection is reset abruptly | Connections are closed normally; whatever was mid-air is still lost, as it should be |
| The first five minutes showed nothing happening | Nothing is published before the first day's bus | The demo starts on the second morning |
| The Docker build could not download packages | Avast re-signs HTTPS; the containers do not trust Avast | Download the packages on Windows into `wheels/`; the build uses them |
| Docker held 2.6 GB of memory after building | The Linux system kept the build's files in its cache | Clearing the cache (`wsl -d docker-desktop -u root sh -c "sync; echo 1 > /proc/sys/vm/drop_caches"`) brought it to 1.9 GB; quitting Docker frees it all |
| Docker Desktop crashed on start: "listening on ... dockerInference: The file cannot be accessed by the system" | A leftover connection file from an earlier run that Docker could not delete | Quit Docker, delete `%LOCALAPPDATA%\Docker\run\dockerInference`, start Docker again. Do not reset to factory defaults: that deletes your images and settings |
| A few deliveries were missed in quick tests | At very fast test speeds, Python cannot keep up | The tests allow for this. At the normal demo speed, nothing was missed |

---

## 7. Results

| Check | Result |
|---|---|
| Docker, three days: deliveries the simulator expected | 143 of 143 made, none extra |
| Docker: difference in arrival time | typically 16 seconds, at most 4.5 minutes |
| Docker: receipts that reached Oshodi | 141 of 143; the last 2 were waiting for the next bus when the run ended |
| Docker: typical delay before Oshodi hears of a delivery | 6.6 hours, the same as the simulator |
| Without Docker, two days | 44 of 44 made, none extra; typically under a minute, at most 6 minutes |
| Fake files | 47 of 47 refused in Docker, 153 of 153 without Docker |
| Damaged pieces | all caught and sent again |
| Memory | 26 to 46 MB per container, about 400 MB in all |
| Build time | about 30 seconds once the base image is downloaded |

A second Docker run, two days, tested the newer protections, with exam codes sent 60 hours early
(`MOLUE_RELEASE_HOURS=60`) and school 3B's keys withdrawn at day 1, 12:00
(`MOLUE_WITHDRAW=school-3b@1.5`):

| Check | Result |
|---|---|
| Deliveries the simulator expected (leaving out school 3B after its withdrawal) | 90 of 90 made, none extra; typically 9 seconds apart, at most 4.1 minutes |
| Intruder pretending to be the bus | 29 of 29 turned away at the door; 0 files accepted |
| Junk connections | 270 sent, 0 served; 160 blocked |
| Exams | 7 opened after their code arrived; 6 still sealed, waiting for codes due after the run; 0 failed to open |
| Withdrawn school 3B | the list reached the bus and all three receivers; 2 exam codes held back; 27 receipts refused; no file reached it after the withdrawal |
| Receipts that reached Oshodi | 78 of 90. The rest were school 3B receipts refused after the withdrawal, and the last day's, still waiting for the bus |
| Damaged pieces | 19, all caught and sent again; 0 device errors |

Without Docker, a ten-day run (`python long_run.py`, 53 minutes, one program on a laptop) checked that nothing
drifts over time: 347 of 349 expected deliveries made and none extra, typically 14 seconds from
the simulator's times, with every day from day 2 to day 10 at 100%. At least one file narrowly
missed its window and came on the bus's next pass, 3.7 hours late; the 2 missing deliveries were
due on the last day and had not arrived when the run ended. There were no device errors, the
intruder was turned away 189 times and none of its 1,890 junk connections was served, 106 damaged
pieces were caught, and all 15 exams whose codes came during the run opened.

---

## 8. What it does not show, so you can say so first

- **The Wi-Fi is imitated, not modelled.** Each connection is slowed to the simulator's speed for
  that second. There is no radio, no interference and no packet loss beyond the damaged pieces it
  adds on purpose.
- **It is smaller and faster than reality.** Files are 50 times smaller, and time runs 10 to 600
  times faster.
- **One world, one seed.** The 30-run averages come from the simulator. The network version is a
  check that the simulator behaves like real software, not a second set of results.
- **All keys are made on the same computer.** In a real rollout the ministry's signing key would be
  kept offline, and each device would make its own keys.
- **Only exams are sealed.** Lessons and videos can be read on a stolen receiver; they are not
  secret. An exam can still leak after its code arrives, two hours before it starts.
- **The SMS is imitated** by a direct message from the depot.
- **No real hardware.** Everything runs on one laptop. Nothing here was tested on a bus or a pole.
