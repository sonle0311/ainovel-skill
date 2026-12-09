---
name: motion-comic-film
description: Turn an approved narration script into a finished vertical "motion comic" film - AI-generated key stills moved by code (slow camera, pose swaps, rain, lamp flicker, smoke, mist, dust), subtitles, title and end card, mixed sound, one MP4. Use when the user wants a narrated story video, a motion comic, an animated storytelling reel, a horror or mystery story film, or asks to "make the film", "turn this script into a video", "animate these stills", or to redo a film's pictures while keeping its narration. Works with the flow2api skill for images and the story-character-design skill for the cast.
---

# Motion comic film

One still per story beat, drawn by an image model in one consistent style, then animated in code. The stills carry the drawing; code carries the motion. It reads as a narrated comic that moves, costs about 60 image generations for a ten-minute film, and never shows a broken joint, because every pose is drawn whole.

Everything is built in a project folder. Scripts live in `${CLAUDE_SKILL_DIR}/scripts/` (use the skill folder's absolute path if that variable is not expanded).

## What you need

- A narration script the user has approved, split into lines — **or** a committed `ainovel` chapter (convert automatically with `chapter_to_motion_comic.py <novel_dir> --chapter N`).
- One voice recording per line (any text-to-speech such as `dreamina-canvas-cli` speech / ElevenLabs / Edge TTS, or a human reader).
- **Image & Video Generation Backend (choose what is available in your environment):**
  1. **Antigravity Built-in `image-generator` subagent (Recommended default on Antigravity — zero setup):** Invoke `image-generator` to create cast references (`refs/`), scene stills (`img/s01.png`...), and edited pose variants (`img/s02b.png`...) passing reference images for character & style consistency.
  2. **`flow2api` skill (Optional, paid server):** Best for large parallel batches (`flow2api.py batch`) and **image-to-video hero clips** (Veo 3.1 / Omni / Muse).
  3. **`dreamina-canvas-cli` skill (Optional):** Supports image generation, image-to-video clips, TTS narration speech, and background music.
- Python 3.9+, ffmpeg, Node 18+ and Google Chrome. Once: `cd <skill-dir>/scripts && npm install`. Pillow is optional (watermark patch, contact sheets).

## Starting from an `ainovel` Chapter (Novel → Motion Comic)

If the story was written with the `ainovel` skill, skip manual scaffolding and run:

```sh
python3 <skill-dir>/scripts/chapter_to_motion_comic.py <series_dir> --chapter <N> [--aspect 9:16|16:9]
```

This creates the clean **3-Tier Studio Layout**:
- `<series_dir>/01_novel/` — Novel source (`chapters/`, `characters.json`, `world.json`, `outline.json`, `reviews/`)
- `<series_dir>/02_cast/` — **Series-wide shared Cast & Location Bible** (`CHARACTER-DOSSIER.md`, `voices.json`, `refs/<slug>.jpg` + `refs/<slug>__stageNN_<label>.jpg` 5-panel character sheets, and `locations/<loc>.jpg` 16:9 4-angle location sheets reused across all episodes!)
- `<series_dir>/03_episodes/ep_NNN/` — Clean episode workspace:
  - `STUDIO_BOARD.html` (1-click visual dashboard) & `film.mp4` (single active deliverable)
  - `script/` (`project.json`, `lines.json`, `shots.json`, `prompts.json`, `sfx_prompts.json`)
  - `media/` (`img/`, `clips/`, `voice/`, `sfx/`)
  - `.build/` (hidden machine artifacts: `index.html`, `timing.json`, `cues.json`, `sfx.json`, `hi/`, `hyperframes/`, `out/`)

## Generating Images & Video Clips with Antigravity (Ref-Locked Consistency)

- **5-Panel Character Design Sheets (`02_cast/refs/<slug>.jpg`)**: Follow the exact **5-panel pure-white-background turnaround spec** in `references/prompts.md` (left 35% chest-up front portrait, second 35% chest-up 3/4 portrait, remaining 3 equal panels full-body front/3/4/back in relaxed A-pose, neutral studio lighting, uncropped head-to-toe).
- **Character Stage Variants (`02_cast/refs/<slug>__stageNN_<label>.jpg`)**: Whenever a character changes outfit, injuries, mask, or era across arcs, generate a new 5-panel sheet **passing `<slug>.jpg` as reference** so facial identity and proportions stay 100% locked while only attire/weathering/props change.
- **4-Panel 16:9 Location Concept Sheets (`02_cast/locations/<loc>.jpg`)**: Generate a people-free, text-free 16:9 multi-angle concept sheet (wide establishing, reverse angle, bird's-eye, low-angle/detail) for every recurring setting.
- **Dual-Ref Locked Scene Stills (`media/img/s01.jpg`...)**: For EVERY shot in `prompts.json`, pass BOTH the active **Character Stage Sheet(s)** and the matching **Location Sheet** (`ImagePaths` in `image-generator` or `--ref` in `flow2api`). **NEVER silently drop references to pure text-to-image** for shots with named characters or recurring locations.
- **Visual Consistency QA Gate**: Inspect each generated still side-by-side with `02_cast/refs/` & `02_cast/locations/`; reject and regenerate if face, hair, stage outfit, or architecture drifts.
- **Pose Variants (`media/img/s02b.jpg`...)**: Invoke `image-generator` in edit mode on `s02.jpg` with the `edit + change` instruction so composition stays locked while only the pose/expression shifts.
- **Hero Video Clips (`media/clips/sNN.mp4`, optional)**: For 1–3 climax or atmospheric shots marked `"motion_type": "i2v"`, use `flow2api` (Veo 3.1 / Omni / Muse) or `dreamina-canvas-cli` image-to-video from the approved still.

## When to stop and ask

The user approves: the script and every later change to its words; the cast reference images; the count of paid generations before each batch; the finished film before anything is published. Do the rest without asking.

## Steps

### 1. Start the project

```sh
python3 ${CLAUDE_SKILL_DIR}/scripts/new_project.py <project> "FILM TITLE"
```

It creates `index.html` (the stage), `project.json`, and example `lines.json`, `shots.json`, `prompts.json`.

### 2. Check the script before spending anything

Read it as a hostile viewer and list what does not hold up: wrong numbers and dates, a character who knows what they could not know, people who vanish between scenes, a custom or rule the story leans on that is invented or that sources contradict, a twist that is never stated plainly enough to follow. Read `references/lessons.md` (section "Script") for the checks that have caught real problems. Show the user each proposed change as old line and new line, and wait.

### 3. Lines, voice, timing

- Write `lines.json`: one entry per spoken line, `id` in order, `text`, optional `gap` (pause before it), `brk: 2` for a new section.
- Record `voice/<id>.wav` for every line. Check each take with speech recognition against its text and re-record clear misreads.
- A sound word the narrator would otherwise read aloud ("knock, knock", "crack") is a sound effect, not speech: keep it in the text for the subtitle, set `mute_from` (seconds into that line's recording) and add the effect in `sfx.json`.
- Run `python3 ${CLAUDE_SKILL_DIR}/scripts/timeline.py <project>`. It writes `timing.json`, `cues.json` and `out/voice.wav`. The first line starts at 0.3 s so the film opens with sound.

### 4. Cast reference images

Use the `story-character-design` skill to write the character dossier (who each person is, and which visible details carry story meaning). Then generate one full-body reference per main character with `flow2api`, in the film's style, on a plain background. Use the first approved image as the style reference for the others so the whole cast matches. Save them in `refs/`. Show the line-up and wait for approval.

### 5. Shot list and prompts

Read `references/prompts.md`, then fill `prompts.json`:

- One shot per story beat, about one every 10 to 15 seconds; hold a shot longer only when something inside it changes.
- Each scene description says in words who is present, what they do, the light and the weather, and repeats the story-critical details from the dossier. Pass each present character's reference image in `refs`.
- For a scene with no people, use a people-free image as the style reference and write "NO PEOPLE".

```sh
python3 ${CLAUDE_SKILL_DIR}/scripts/make_jobs.py <project>           # prints the number of paid generations
python3 <flow2api>/scripts/flow2api.py batch <project>/out/jobs.jsonl --parallel 4
```

### 6. Review every image, regenerate the bad ones

```sh
python3 ${CLAUDE_SKILL_DIR}/scripts/prep_images.py <project> --sheet
```

Open the contact sheets and check each image against its line: right people and only those people, story-critical details present, nothing that contradicts the narration, no stray text. Regenerate single shots with `make_jobs.py <project> --only s07,s19`. A few leftovers that do not contradict the story are cheaper to accept than to chase; list them for the user.

### 7. Variants for movement

For the shots where something should visibly happen (a head shake, a hand tightening, eyes opening, a wound spreading), add an entry under `variants` in `prompts.json`: the same image edited with one change. Generate them with `make_jobs.py <project> --variants`. The stage fades between base and variant, once or in a loop, which reads as the character moving. Aim for a variant on a quarter to a third of the shots.

### 8. Build the timeline

Write `shots.json`: for each shot the image name, the `line` it starts on, the camera move `kb` and effects. Field reference and effect list: `references/stage.md`. Run `prep_images.py` again so every image has its 2x sharpened copy in `img/hi/`.

### 9. Render stills, look, then render the film

```sh
node ${CLAUDE_SKILL_DIR}/scripts/render.mjs <project> --stills 2,30,120,300
node ${CLAUDE_SKILL_DIR}/scripts/render.mjs <project> --workers 2
python3 ${CLAUDE_SKILL_DIR}/scripts/mix.py <project> --amb <rain or room tone> --music <bed>
```

`mix.py` masters to -14 LUFS and writes `film.mp4`.

### 10. Check the film yourself before sending it

- Frames every 10 seconds across the whole film, viewed at a size where faces are readable.
- One frame cropped at full resolution: ink lines must be crisp. A thumbnail hides blur.
- The first 3 seconds have sound and the first words; no silent opening.
- Loudness near -14 LUFS, peak below -1 dBFS.
- Subtitles match the final script.

Report what you checked, what is imperfect, and what nobody has listened to yet.

## What this approach does not do

Characters do not walk or act continuously; movement is the fade between two drawn poses plus camera and atmosphere. For one or two shots that need real motion, generate a short image-to-video clip with `flow2api` from the approved still. Cut-out rigging of AI-drawn body parts was tried and dropped: see `references/lessons.md`.

## V2 Pipeline Upgrades (Local TTS, Local SFX, Omni 1.2 Flash Video & HyperFrames)

1. **Multi-Speaker Local TTS (`scripts/tts_generate.py`)**:
   - Supports **VieNeu-TTS** (`--provider vieneu`, 48kHz Vietnamese voice cloning), **Qwen3-TTS Apple Silicon MLX** (`--provider qwen3-mlx`, multilingual + Voice Design), `edge-tts`, and offline `macos` fallback with per-speaker pitch/reverb shaping via `voices.json`.
   - Command: `python3 <skill-dir>/scripts/tts_generate.py <project> --provider auto`
2. **Local Open-Weight SFX (`scripts/sfx_generate.py`)**:
   - Reads `sfx_prompts.json`, generates `sfx/<name>.wav`, and writes `sfx.json` for `mix.py`.
   - Supports **Stable Audio 3.0 Small SFX** (`--provider stable-audio`, MPS), **MMAudio V2** (`--provider mmaudio`), **AudioLDM 2**, and zero-deps `procedural` Foley presets (`thunder`, `jade_snap`, `sword_ring`, `bone_rip`, `palm_boom`).
   - Command: `python3 <skill-dir>/scripts/sfx_generate.py <project> --provider auto`
3. **Hybrid Stills + Omni 1.2 Flash Hero Video Clips**:
   - Aim for **1 shot every 6–8 seconds** plus 25–30% pose variants for dynamic pacing.
   - For 2–4 climax shots, generate **image-to-video clips** (`clips/sNN.mp4`) using **`flow2api`** (`omni-1.2-flash` default, `--mode i2v`, includes native synced audio) or `dreamina-canvas-cli`, and reference them via `"video": "clips/sNN.mp4"` in `shots.json`.
4. **HyperFrames Studio Export (`scripts/build_hyperframes.py`)**:
   - Exports `<project>/hyperframes/` (HTML/CSS/GSAP timeline supporting hybrid images + `.mp4` clips, `shake`, `flash`, and animated subtitles) for live browser timeline preview (`npx hyperframes preview`) or render (`npx hyperframes render`).
   - Command: `python3 <skill-dir>/scripts/build_hyperframes.py <project>`

5. **Visual Studio Board & Clean Workspace Hygiene (`scripts/studio_board.py`)**:
   - **Cast-First Gate:** Always generate Cast Reference portraits (`refs/<slug>.jpg`) FIRST, run `python3 <skill-dir>/scripts/studio_board.py <project>`, and show `STUDIO_BOARD.html` to the user so they can visually see every character, their voice preset, and Vietnamese *xưng hô* before generating scene stills.
   - **High Shot Density:** Target **1 unique drawing every 5–7 seconds** (~12–16 unique drawings for a 90s episode); never stretch 1 image across 15–20 seconds.
   - **Zero Clutter:** Keep only **one** active `film.mp4` at the project root (move older drafts into `out/archive/`), and refresh `STUDIO_BOARD.html` after generating storyboard images and after rendering `film.mp4`.

## Files in this skill

| File | Read when |
|---|---|
| `references/prompts.md` | writing scene and variant prompts |
| `references/stage.md` | writing `shots.json`, `project.json`, `sfx.json` |
| `references/lessons.md` | before checking a script, before reviewing images, when something looks wrong |
| `scripts/` | `new_project.py`, `timeline.py`, `make_jobs.py`, `prep_images.py`, `render.mjs`, `mix.py` |
| `stage/index.html` | the page that draws every frame; copied into each project and safe to edit there |
