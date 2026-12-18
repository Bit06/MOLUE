# MOLUE video: script and shot list

About 2 minutes 45 seconds. For application portals, a YouTube link (unlisted is fine) or a file.

**How it is made.** `python video/record_clips.py` opens Edge, drives the website and records each
shot below as a silent clip in `video/clips/`. You record the voice-over yourself and put the two
together in Clipchamp (built into Windows 11). Your own voice matters: reviewers want to hear you
explain your work, not a computer voice.

**Recording your voice.** Use a quiet room and your phone's voice recorder, held about 20 cm from
your mouth. Read one shot at a time, so a mistake costs one line, not the whole take. Speak a little
slower than feels natural. Plain is better than polished.

**Rules the script keeps.** It is a simulation; never say it was tested on a real bus. The schools
and receivers are invented. Every number comes from the paper.

---

## Shot 1: the question (0:00–0:15)
**Clip:** `1_front_page.webm`, the website's front page.

> In rural Nigeria, fewer than one person in four has internet access. But buses pass these
> villages every day. If a bus is in Wi-Fi range of a village for about a minute, what should it
> send?

## Shot 2: the idea (0:15–0:40)
**Clip:** `2_bus_leaves.webm`, the 3D map: the bus pulls up at receiver 1, 158 km from Lagos, and
files fly across to the pole.

> I'm David Oloniyo, a computer engineering student at Covenant University. MOLUE is my answer.
> One coach runs from Oshodi in Lagos to Ogbomoso every day. Receivers on poles beside the road
> collect files as it passes, and pass them on to schools a few kilometres away: exams, notices,
> lessons and videos.

## Shot 3: the problem (0:40–1:05)
**Clip:** `3_at_a_receiver.webm`, the same stop: the two methods side by side in the panel, and
the bus leaving as the window closes.

> The window is short, so the order matters. The panel compares two ways of using it. The simplest
> method sends the oldest files first, and only whole files. MOLUE sends the most valuable files
> first, keeps whatever has arrived, and sends only the parts of a file that changed. Look at the
> bottom: by day nine, the simplest method has let 64 files miss their deadline. MOLUE, none.

## Shot 4: the whole road (1:05–1:25)
**Clip:** `4_whole_road.webm`, the whole road at high speed. At receiver 5 the simplest method spends
the whole pass on one 214 MB lesson and finishes nothing; MOLUE gets seven files through, exams
first.

> I built a simulator of the real 233-kilometre road, with weak signal, skipped stops, breakdowns
> and power cuts, and ran thirty three-week worlds. The simplest method delivers 73 percent of the
> value on time. MOLUE delivers 98.8 percent, and every exam arrives on time.

## Shot 5: breaking it on purpose (1:25–1:45)
**Clip:** `5_report.webm`, the map's report: the table of what happens when things go wrong.

> Then I broke it on purpose: buses dying halfway, receivers stolen, power cuts, damaged files,
> long traffic hold-ups. With all five at once, at harsh rates, the simplest method delivers 8
> percent of the value on time. MOLUE still delivers 82 percent.

## Shot 6: real software (1:45–2:15)
**Clip:** `6_network.webm`, the recorded network run.

> To check the simulator, I built the network itself: every device is its own program, talking
> over real network connections. Files are signed, so a fake one is refused. Exam papers are sealed
> until exam morning. Here, an intruder pretending to be the bus is turned away every time. Over
> ten simulated days, the software made 347 of the 349 deliveries the simulator predicted.

## Shot 7: what I learned, limits and close (2:15–2:45)
**Clip:** `7_paper.webm`, the paper, page by page, then the website's front page.

> Two findings surprised me. Sending important files first does most of the work. And after that,
> where you put the receivers matters more than a cleverer scheduler. It's all written up in a
> six-page paper. This is a simulation; the next step is to measure real contacts with real
> equipment on a bus. The code, the paper and this website are open at bit06.github.io/MOLUE.
> Thank you.

---

## Putting it together in Clipchamp

The full steps, with exact trim points for every clip, are in
[EDITING_GUIDE.md](EDITING_GUIDE.md). In short:

1. Open Clipchamp, start a new video, 16:9.
2. Drag in the seven clips in order, then your voice recordings.
3. Each clip opens with a few seconds of the page loading: trim that off the start (select the
   clip, drag its left edge). Then line each voice recording up with its clip. Trim a clip if it
   runs longer than its line, or
   slow it down (Speed, in the right-hand panel) if it runs shorter.
4. Add captions: Captions, then Turn on auto captions. Check the spelling of MOLUE, Oshodi,
   Ogbomoso and Covenant.
5. Export at 1080p.
