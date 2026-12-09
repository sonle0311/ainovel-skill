# Writing prompts

## Scene prompts

`prompts.json` has a shared `style` prefix and one `scene` per shot. The prefix fixes what must not vary:

- the drawing style, described in words as well as by reference image (outline, shading, palette);
- "keep the exact face, hair and clothes of each referenced character";
- the framing rule: main subject in the upper two thirds, lower fifth calm and dark, because subtitles sit there;
- what must not appear: text, letters, logos, watermarks.

Each scene then says, in this order: place and time, weather and light, who is there (name the reference: "the old man from the reference (grey goatee, brown shirt, checked scarf)"), what each person is doing, and the one detail the narration depends on. Write prompts in English; describe non-English text content in words and ask for it to be illegible, because image models draw fake lettering.

Things that reliably go wrong, and the wording that prevents them:

| Problem | Wording |
|---|---|
| A referenced character appears in a scene they are not in | use a people-free image as the style reference; write "NO PEOPLE in the foreground" |
| A covered face is drawn as a cartoon ghost | "smooth cloth with NO holes, NO drawn eyes and NO mouth; it only dips slightly where the eyes are" |
| Gore | "not gory, no blood" or "a thin line and a few drops only"; show the tool, the reaction and the result, not the wound |
| Readable fake text on documents and signs | "all printed text is blurred and illegible" |
| A prop changes colour or material between shots | repeat the prop's description in every scene that shows it |

## Variant prompts

A variant is an edit of an existing shot, with that shot as its only reference:

> Edit the reference image. Keep EXACTLY the same composition, camera, characters, clothes, drawing style, background and lighting. Change ONLY this: the old man has turned his head to the other side, eyes closed, mid head-shake.

Change one thing per variant: a head turn, a mouth, an arm, a state (wound spreads, body swells, eyes open). The model keeps the rest close enough that a fade between the two reads as movement. Do not ask for a new camera angle; that is a new shot.

Good candidates: someone speaking a quoted line (mouth and eyes), a refusal or argument (loop between two poses), knocking or pounding (fast loop), a slow change the narration describes (one long fade), the film's key reveal (fast fade timed to the word).

## References — Production Reference Sheet Standard (Bắt buộc để khóa đồng nhất)

NEVER rely on pure text-to-image for shots featuring named characters or recurring locations. Before generating scene stills, build **Studio Reference Sheets** inside `02_cast/`:

### 1. Character Design Sheet (`02_cast/refs/<slug>.jpg` — Base Identity)

Use this exact production layout for every main character:

> **Format:** Professional character design sheet, clean five-panel layout on a pure white background.
> - **Left panel (approximately 35% width):** A large, highly detailed chest-up FRONT portrait. This is the primary identity portrait, showing the character looking directly at the camera.
> - **Second panel (approximately 35% width):** A highly detailed chest-up three-quarter portrait of the same character. Preserve identical facial identity.
> - **Remaining three panels (equal width):** Three full-body turnaround views: (1) Front, (2) Three-quarter, (3) Back. All full-body characters stand in a relaxed A-pose with arms slightly away from the body for clear visibility of the outfit.
>
> All five panels must depict the exact same character with perfectly consistent facial identity, body proportions, colors, materials, scratches, dirt, and weathering. Every full-body figure must be shown completely from the top of the head to the bottom of the outfit without cropping. Maintain identical scale, proportions, lighting, and presentation across every panel.
> **Lighting:** Neutral soft studio lighting with consistent illumination across all panels, optimized for character presentation rather than cinematic mood.
> **Presentation:** Professional film character turnaround sheet, clean concept art layout, evenly spaced panels, perfectly aligned, production-ready reference sheet. No text, labels, arrows, or watermarks.

### 2. Character Stage / Arc Variant Sheets (`02_cast/refs/<slug>__stageNN_<label>.jpg`)

Whenever a character changes stage across the story (e.g., `stage01_inner_disciple` → `stage02_abyss_wounded` → `stage03_masked_avenger`, outfit swap, new scars, hair change, new weapon/mask):

- Generate a **new 5-panel Character Design Sheet** using the exact same 5-panel pure-white-background format above.
- **ALWAYS pass the base `<slug>.jpg` (Stage 1) as the reference image (`ImagePaths` / `--ref`)** and instruct: *"Preserve the exact facial identity, age, eye shape, jawline, and body proportions from the reference sheet; change ONLY the outfit, hair state, injuries/weathering, and props for this story stage."*
- **Hard Intra-Chapter Stage-Switch Rule (NEVER mix stages):** Before writing `prompts.json`, mark the **exact line ID** where any character transitions stage *mid-chapter* (e.g., wounded / robes torn / bloodstained / puts on mask / changes outfit). Every shot BEFORE that line MUST reference Stage N (`<slug>.jpg`), and **every single shot AT OR AFTER that line MUST switch exclusively to Stage N+1 (`<slug>__stageNN_<label>.jpg`)** — NEVER pass the clean Stage 1 ref into a post-injury/post-fall scene, and NEVER leave two conflicting stage refs in the same shot!

### 3. Location Concept Design Sheet (`02_cast/locations/<loc_slug>.jpg`)

Build one location sheet for every recurring setting (sect plaza, abyss cave, apothecary shop, town street, throne hall) before generating shots set there:

> **Format:** Location concept design sheet, 16:9 landscape, multi-angle layout. At least 4 panels showing the same location from different camera angles or directions: wide establishing shot, reverse angle, overhead/bird-eye view, and low-angle or detail close-up. Panels may vary lighting or time of day if needed by the story. Focus entirely on full location views, with no written descriptions, detail labels, or floor plans.
> **Rules:** No characters or people — environment only. The location must look consistent and recognizable across all panels, with the same buildings, props, and layout. Do not include any text, letters, numbers, annotations, captions, dimension lines, arrows, labels, legends, zoning notes, or watermarks.

### 4. Hero Prop Design Sheet (`02_cast/props/<prop_slug>.jpg`)

Build one prop concept sheet for every recurring story-critical weapon, artifact, token, or heirloom (e.g., *Thanh Liên Kiếm Cốt*, *Táng Huyết Kiếm*, *Trâm Ngọc Sen Trắng*, *Huyết Khế Phù*, *Mặt Nạ Sắt Đen*) before generating shots featuring it:

> **Format:** Production hero prop concept design sheet, 16:9 landscape, clean multi-angle layout on a pure white background. Show 4 evenly spaced views of the exact same object: (1) Large hero front view, (2) Side/profile view, (3) Back/reverse view, and (4) High-detail close-up of carvings, material texture, cracks, or glowing runes (or intact vs. broken state if the story splits the prop).
> **Lighting:** Neutral soft studio lighting with consistent illumination across all views, accurately showing material shaders (jade translucency, rusted iron, glowing crystal, silk tassel).
> **Rules:** NO hands, NO characters, NO people — isolated object ONLY on pure white background. Maintain identical proportions, colors, carvings, and weathering across every view. Do NOT include any text, letters, numbers, labels, dimension lines, arrows, or watermarks.

### 5. Tri-Ref Locking & Consistency QA Gate (Scene Generation)

- **Pass ONLY the active references for each shot:** the matching **Character Stage Sheet(s)** (`refs/`) + the matching **Location Sheet** (`locations/`) + any featured **Hero Prop Sheet(s)** (`props/`). Extra unused references leak into the picture.
- **Hard Rule:** NEVER silently drop references and fall back to pure text-to-image for a shot with named characters, recurring locations, or hero props. If a backend rejects a reference path, fix the path/format or switch backend (`flow2api --ref` / `dreamina`) rather than generating an unanchored face or morphing artifact.
- **Visual QA Gate:** Before copying any generated still into `media/img/`, inspect it side-by-side against `02_cast/refs/`, `02_cast/locations/`, and `02_cast/props/`. Reject and regenerate if facial identity, stage outfit, hero prop shape, or architecture drifts.
- A character seen only as an object (a portrait on an altar, a photo on an ID card) gets its own reference in `02_cast/props/`.
