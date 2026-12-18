# Making the MOLUE video: the complete guide

Everything you need to turn the seven silent clips into a finished video of about 2 minutes 45
seconds, with your voice over it. Print this, or keep it open beside Clipchamp.

**Time needed:** about 1 hour to record your voice, 2 to 3 hours to edit the first time.

---

## 1. What you have and where it is

Everything is in `C:\Users\ADMIN\Network Project\molue\video\`.

| What | Where | Notes |
|---|---|---|
| The script (what to say) | `video\SCRIPT.md` | The same lines are copied into section 4 below |
| This guide | `video\EDITING_GUIDE.md` | |
| The seven silent clips | `video\clips\1_front_page.webm` … `7_paper.webm` | 1920 × 1080, no sound. **Only on this laptop**: they are not on GitHub, so do not delete them |
| Still pictures from each clip | `video\clips\stills\` | Handy as thumbnails or a title card |
| Your voice recordings | `video\voice\` (make this folder) | Not on GitHub either |
| The finished video | `video\export\` (make this folder) | |

If a clip is ever lost or looks wrong, it can be made again: `python video\record_clips.py 4` makes
clip 4 again (about a minute; an Edge window opens and closes by itself). Run
`python build_site.py` first if `_site\` is missing.

### The seven clips

| Clip | Length | What is on screen |
|---|---|---|
| `1_front_page.webm` | 0:20 | The website's front page, then a slow scroll down it |
| `2_bus_leaves.webm` | 0:36 | The 3D map loads, the camera follows the bus out of Oshodi, then the bus reaches receiver 1 and files fly to the pole |
| `3_at_a_receiver.webm` | 0:39 | The same stop at receiver 1 with the side panel comparing the two methods, then the bus drives away |
| `4_whole_road.webm` | 0:33 | The whole road from above at high speed; near the end the bus reaches receivers 4 and 5 and the panel fills |
| `5_report.webm` | 1:18 | The map's report opens, then scrolls slowly down to the "When things go wrong" table |
| `6_network.webm` | 0:37 | The recorded run of the network version: the road diagram, files moving to schools, the Protection counters rising |
| `7_paper.webm` | 0:44 | The paper's page on the website, scrolled page by page, then the front page again |

Every clip starts with a second or more of the page loading (white or light blue screen). You will cut
that off; section 5 gives the exact times.

---

## 2. What you need

- **Your phone**, with its voice recorder app (Voice Recorder, Recorder or Voice Memos). A phone
  records clearer speech than the laptop's microphone.
- **A quiet room.** Small rooms with soft things (bed, curtains, clothes) sound best. Turn off the
  fan for the few minutes you are recording. Avoid tiled rooms; they echo.
- **Clipchamp**, which is already on Windows 11: press Start and type *Clipchamp*. It asks you to
  sign in with a Microsoft account the first time. The free version exports in 1080p, which is all
  you need.
- **Headphones** for the edit, so you hear your voice the way the reviewers will.

---

## 3. Recording your voice

1. Hold the phone about 20 cm (a hand's span) from your mouth, a little below it, so your breath
   does not hit it.
2. Record **one file per shot**: seven files. A mistake then costs one line, not the whole take.
3. Before each line, wait two seconds; after it, wait two seconds. You will trim the silence.
4. Speak a little slower than feels natural, and plainly. You are explaining your work to a
   professor, not selling it. If you stumble, stop, wait, and say the whole sentence again in the
   same file; you will cut the bad one.
5. Listen to each file once. Record it again if a word is unclear.
6. Send the files to the laptop: WhatsApp to yourself, email, or a USB cable. Save them in
   `video\voice\` as `shot1.m4a`, `shot2.m4a` … `shot7.m4a` (the ending may be `.mp3` or `.wav`;
   Clipchamp opens all of them).

**Target lengths** (roughly; a few seconds either way is fine):

| Shot | Voice length |
|---|---|
| 1 | 15 s |
| 2 | 25 s |
| 3 | 25 s |
| 4 | 20 s |
| 5 | 20 s |
| 6 | 30 s |
| 7 | 30 s |
| **Total** | **about 2:45** |

---

## 4. The lines

The exact words from `SCRIPT.md`. Every number in them comes from the paper, so read them as written.

**Shot 1.** In rural Nigeria, fewer than one person in four has internet access. But buses pass
these villages every day. If a bus is in Wi-Fi range of a village for about a minute, what should
it send?

**Shot 2.** I'm David Oloniyo, a computer engineering student at Covenant University. MOLUE is my
answer. One coach runs from Oshodi in Lagos to Ogbomoso every day. Receivers on poles beside the
road collect files as it passes, and pass them on to schools a few kilometres away: exams, notices,
lessons and videos.

**Shot 3.** The window is short, so the order matters. The panel compares two ways of using it. The
simplest method sends the oldest files first, and only whole files. MOLUE sends the most valuable
files first, keeps whatever has arrived, and sends only the parts of a file that changed. Look at
the bottom: by day nine, the simplest method has let 64 files miss their deadline. MOLUE, none.

**Shot 4.** I built a simulator of the real 233-kilometre road, with weak signal, skipped stops,
breakdowns and power cuts, and ran thirty three-week worlds. The simplest method delivers 73
percent of the value on time. MOLUE delivers 98.8 percent, and every exam arrives on time.

**Shot 5.** Then I broke it on purpose: buses dying halfway, receivers stolen, power cuts, damaged
files, long traffic hold-ups. With all five at once, at harsh rates, the simplest method delivers 8
percent of the value on time. MOLUE still delivers 82 percent.

**Shot 6.** To check the simulator, I built the network itself: every device is its own program,
talking over real network connections. Files are signed, so a fake one is refused. Exam papers are
sealed until exam morning. Here, an intruder pretending to be the bus is turned away every time.
Over ten simulated days, the software made 347 of the 349 deliveries the simulator predicted.

**Shot 7.** Two findings surprised me. Sending important files first does most of the work. And
after that, where you put the receivers matters more than a cleverer scheduler. It's all written up
in a six-page paper. This is a simulation; the next step is to measure real contacts with real
equipment on a bus. The code, the paper and this website are open at bit06.github.io/MOLUE. Thank
you.

**Never change these to say** it was tested on a real bus, that the schools are real, or any number
that is not in the paper. If you want to change a line, change it in `SCRIPT.md` too.

---

## 5. Editing in Clipchamp, step by step

### 5.1 Set up

1. Open Clipchamp and click **Create a new video**.
2. Click **Import media** (top left) and choose all seven clips from `video\clips\` and all seven
   voice files from `video\voice\`. They appear in the *Your media* panel.
3. Click the video's name at the top (it says *Untitled video*) and call it *MOLUE*.
4. Make sure the shape is **16:9** (the button on the right of the preview window). It is the
   default.

### 5.2 Put the clips on the timeline

Drag the clips to the timeline at the bottom, **in order 1 to 7**, each one right after the last.

### 5.3 Trim each clip

How to cut in Clipchamp: click on the timeline to put the playhead (the white line) at a time,
click the clip to select it, then press **S** (or the scissors button) to split it there. Click the
piece you do not want and press **Delete**. Clipchamp closes the gap by itself. To check a time,
look at the counter under the preview window.

The times below are **inside each clip** (0:00 = the clip's first frame), measured from the clips
themselves. They may be a second off; trust what you see. To read a time inside a clip, drag it
alone onto an empty timeline first, or count from where the clip starts.

| Clip | Cut off the start up to | Cut off the end from | Speed | Ends up about | Why |
|---|---|---|---|---|---|
| 1 | 0:02 (white page) | 0:19 | 1× | 17 s | The front page appears at 0:02 |
| 2 | 0:08 (map loading) | keep to the end | 1× | 28 s | The map appears at 0:08; the files flying to the pole at the end are the point |
| 3 | 0:12 (loading and the fly-in) | keep to the end | 1× | 27 s | The bus is at receiver 1 from 0:12; it drives off near 0:30 |
| 4 | 0:06 (loading) | keep to the end | **1.5×** | 19 s | The middle is the bus driving; the receiver 4 and 5 panels at the end must stay |
| 5 | 0:09 (map loading) | keep to the end | see below | 21 s | Too long as it is; see the next steps |
| 6 | 0:03 (white page) | keep to the end | 1× | 33 s | The recording starts playing at 0:03 |
| 7 | 0:02 (white page) | keep to the end | see below | 33 s | |

**Clip 5 needs two cuts.** After trimming the start:
1. Keep the first 4 seconds, where the report opens (clip time 0:09 to 0:13).
2. Delete clip time **0:13 to 0:44** (the slow scroll past the daily chart and the list of stops).
3. Select the rest (0:44 to the end, which shows the "When things go wrong" table) and set
   **Speed** to **2×**.
4. Click the table piece and use the **Fade in** option (right-hand panel, *Fade*) of about half a
   second, so the jump does not look like a mistake.

**Clip 7:** select it, split it at clip time **0:29** (where the front page comes back), and set
the first part (the paper) to **1.5×**. The front page at the end stays at 1×, so people can read
the address.

**Speed** is in the right-hand panel when a clip is selected: click **Speed** and choose or type
the number.

### 5.4 Add your voice

1. Drag `shot1` onto the timeline **under** the video track, starting where clip 1 starts. Then
   `shot2` under clip 2, and so on.
2. Trim the silence at the start and end of each voice file, the same way as the clips (split with
   **S**, delete).
3. Line each voice file up with its clip. Start the voice about half a second after the clip
   starts.
4. **If the voice is longer than its clip**, either drag the clip's end out (if you trimmed some
   off), or slow the clip down a little with **Speed** (0.8× still looks natural). **If the voice
   is shorter**, trim the end of the clip. A second or two of picture with no voice is fine; it
   gives the viewer time to look.
5. Play the whole thing through once with headphones.

### 5.5 Clean up the sound

Select each voice file and, in the right-hand panel:
- **Audio** → **Volume**: make them all about equally loud. If one is quiet, raise it.
- **Noise suppression**, if your version of Clipchamp shows it: turn it on to remove fan and room
  noise.

### 5.6 Captions

Many reviewers watch without sound, so captions matter.

1. In the right-hand panel, click **Captions**, then **Turn on auto captions**, language
   **English**.
2. Wait a minute, then read the caption text Clipchamp makes and correct these words, which it will
   probably get wrong: **MOLUE**, **Oshodi**, **Ogbomoso**, **Oloniyo**, **Covenant**,
   **bit06.github.io/MOLUE**.

### 5.7 Optional: a title card

At the very start, 3 seconds: Clipchamp's **Text** tab (left panel), any plain title style, with:

> MOLUE: scheduling school content for a bus-based delay-tolerant network
> David Oloniyo, Covenant University

Keep it plain: white text, no animation. If you add it, the video becomes 3 seconds longer, which
is fine.

### 5.8 Export

1. Click **Export** (top right) and choose **1080p**.
2. Save the file to `video\export\MOLUE.mp4`.
3. Watch the exported file once from start to finish before uploading it.

---

## 6. Upload to YouTube

1. Go to youtube.com, click **Create** → **Upload video**, choose `MOLUE.mp4`.
2. **Title:** *MOLUE: delivering school content by bus to villages with no internet (simulation)*
3. **Description** (copy and paste):

   > A simulation study of a delay-tolerant network in which an interstate bus carries exams,
   > notices, lessons and videos past roadside receivers on the Lagos–Ogbomoso road, which pass
   > them on to schools with no internet. This is a simulation; nothing was tested on a real bus.
   > The schools are invented.
   >
   > Website: https://bit06.github.io/MOLUE/
   > Paper: https://bit06.github.io/MOLUE/paper/
   > Code: https://github.com/Bit06/MOLUE
   >
   > David Oloniyo, Department of Electrical and Information Engineering, Covenant University.

4. **Audience:** *No, it's not made for kids.*
5. **Visibility: Unlisted.** Anyone with the link can watch it, but it does not show up in search.
   That is the normal choice for applications.
6. For the thumbnail, `video\clips\stills\2b.png` or `3b.png` (the bus at a receiver) works well.
7. Copy the link and send it to me. I will add it to the website's front page and the README.

---

## 7. Final checklist

- [ ] All seven shots are there, in order, and nothing is left of the loading screens
- [ ] Every line matches `SCRIPT.md`; no claim of a real bus test
- [ ] The voice is clear and equally loud all the way through
- [ ] Captions are on and the names are spelt right
- [ ] It is between 2:30 and 3:00 long
- [ ] Exported at 1080p and watched once in full
- [ ] Uploaded as **Unlisted**; the link opens in a private browser window
- [ ] Link sent to me, for the website and README
