<div align="center">

<img src="./assets/logo.svg" alt="ainovel-skill logo" width="112" height="112" />

# ainovel-skill

**Cross-Agent Autonomous Novel & Motion Comic Studio (Vietnamese & English)**
*Vừa viết tiểu thuyết dài kỳ đa Agent, vừa chuyển hóa trực tiếp thành video Motion Comic (`film.mp4`) — chuẩn Cross-Agent Skill, Antigravity Plugin & Claude Code Plugin*

[![License: MIT](https://img.shields.io/badge/License-MIT-6366F1.svg?style=flat-square)](./LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#cli-của-deterministic-engine)
[![Languages: VI & EN](https://img.shields.io/badge/Craft-Tiếng%20Việt%20%7C%20English-8B5CF6?style=flat-square)](#tối-ưu-song-ngữ-việt--anh)
[![Novel Core: voocel/ainovel-cli](https://img.shields.io/badge/Novel%20Engine-voocel%2Fainovel--cli-D946EF?style=flat-square&logo=github)](https://github.com/voocel/ainovel-cli)
[![Video Core: motion-comic-studio](https://img.shields.io/badge/Motion%20Comic-sonle0311%2Fmotion--comic--studio-F59E0B?style=flat-square&logo=github)](https://github.com/sonle0311/motion-comic-studio)

<p>
  <a href="#kiến-trúc-hệ-thống">Kiến trúc</a> •
  <a href="#3-skills--5-agents">Skills & Agents</a> •
  <a href="#tối-ưu-song-ngữ-việt--anh">Việt & Anh</a> •
  <a href="#cài-đặt--installation">Cài đặt</a> •
  <a href="#cách-sử-dụng--usage">Sử dụng</a> •
  <a href="#ghi-nguồn--credits">Ghi nguồn</a>
</p>

</div>

---

> [!NOTE]
> **Ghi nguồn / Upstream Credits:**
> - Phần **động cơ viết tiểu thuyết dài kỳ** (`skills/ainovel`) được port từ kiến trúc mã nguồn mở [**`voocel/ainovel-cli`**](https://github.com/voocel/ainovel-cli) ([@voocel](https://github.com/voocel)).
> - Phần **thiết kế nhân vật & dựng phim Motion Comic** (`skills/motion-comic-film`, `skills/story-character-design`) được port & tích hợp từ [**`sonle0311/motion-comic-studio`**](https://github.com/sonle0311/motion-comic-studio), mở rộng để dùng trực tiếp **`image-generator` có sẵn của Antigravity** (không bắt buộc chạy server ngoài) cùng tùy chọn `flow2api` / `dreamina-canvas-cli` cho video clip & TTS.

---

## Kiến trúc hệ thống

Toàn bộ luồng từ **1 câu ý tưởng → Tiểu thuyết dài kỳ 50–500+ chương → Video Motion Comic hoàn chỉnh (`film.mp4`)**:

```mermaid
flowchart LR
    U["Ý tưởng / Premise"] --> A["Architect<br/>World + Cast + Arc 1"]
    A --> E["Deterministic Engine<br/>novel_engine.py"]
    E -->|3-Tier Context + 4D History| W["Writer<br/>Plan → Draft → Check → Commit"]
    W --> ED["Editor<br/>7D Evidence Review"]
    ED -->|REVISE| W
    ED -->|PASS ≥ 7.5| CH["chapters/ch_NNN.md"]
    CH -->|Hết Arc| ARC["Arc Summary → Roll Next Arc"]
    ARC --> A
    CH -->|chapter_to_motion_comic.py| DIR["Director<br/>Motion Comic Pipeline"]
    DIR --> IMG["Antigravity image-generator<br/>(+ Flow2API / Dreamina Video)"]
    IMG --> RND["Stage Render + Mix (-14 LUFS)<br/>→ film.mp4"]
    ST["User Steer / Stuck"] -.-> ARB["Arbiter<br/>Triage & Audit"]
    ARB -.-> E
```

### Điểm nổi bật

| Trụ cột | Cơ chế hoạt động | Giá trị mang lại |
| :--- | :--- | :--- |
| **Filesystem Fact Layer** | `novel.json`, `world.json`, `characters.json`, `outline.json`, `foreshadow.json`, `meta/checkpoints.jsonl` | Dừng/tiếp tục bất cứ lúc nào mà không mất trí nhớ hay hỏng dữ liệu |
| **Rolling Arc Planning** | Chỉ lập khung Tập (Volume) tương lai, chi tiết hóa **Arc đang viết** | Tránh loãng cốt truyện khi kéo dài 50–500+ chương |
| **3-Tier Context + 4D History** | Nén ngữ cảnh 3 tầng + tự gợi ý chương cũ theo *Phục bút · Nhân vật · Trạng thái · Quan hệ* | Không quên chi tiết hay phục bút từ hàng chục chương trước |
| **7D Evidence-Based Review** | Mọi nhận xét của Editor **bắt buộc trích dẫn nguyên văn** từ chương truyện | Loại bỏ nhận xét mơ hồ, đảm bảo chất lượng văn học thật sự |
| **Novel → Motion Comic Bridge** | `chapter_to_motion_comic.py` tự động chuyển chương truyện + nhân vật + xưng hô thành dự án dựng phim | Viết xong chương nào là có thể sản xuất ngay video dọc `9:16` / ngang `16:9` |
| **Antigravity Native Gen Media** | Mặc định gọi `image-generator` của Antigravity (0 cần server ngoài); hỗ trợ thêm `flow2api` (`omni-1.2-flash` / Veo 3.1 / Muse) & `dreamina-canvas-cli` | Dễ chạy ngay lập tức, vẫn mở rộng được batch lớn & clip image-to-video có âm thanh đồng bộ |
| **Multi-Speaker Local TTS (V2)** | `tts_generate.py` hỗ trợ **VieNeu-TTS** (48kHz Tiếng Việt), **Qwen3-TTS MLX** (Voice Design trên Mac), `edge-tts` và fallback offline | Đọc đa giọng nhân vật hoàn toàn local, không phụ thuộc API đắt đỏ |
| **Local SFX & HyperFrames (V2)** | `sfx_generate.py` (**Stable Audio 3.0 Small SFX** / **MMAudio** / `procedural`) + `build_hyperframes.py` (HTML/CSS/GSAP + trộn ảnh & clip `.mp4`) | Thêm SFX kịch tính, camera shake, flash sét, tàn lửa & preview studio bằng `npx hyperframes preview` |

---

## 3 Skills & 5 Agents

### Bộ 3 Skills tích hợp

| Skill | Đường dẫn | Vai trò |
| :--- | :--- | :--- |
| **`ainovel`** | `skills/ainovel/` | Động cơ viết tiểu thuyết dài kỳ (Deterministic Engine, Rolling Arc, 4D Context, 7D Review, tối ưu Việt – Anh). |
| **`motion-comic-film`** | `skills/motion-comic-film/` | Pipeline từ chương truyện / kịch bản thoại → cast refs → storyboard stills & pose variants → render stage + phụ đề + âm thanh `-14 LUFS` → `film.mp4`. |
| **`story-character-design`** | `skills/story-character-design/` | Biến hồ sơ nhân vật thành Character Dossier & bản vẽ cast sheet chuẩn tỉ lệ bằng Python SVG/PNG. |

### 5 Subagent chuyên biệt (Antigravity & Claude Code)

| Agent | File | Nhiệm vụ chính |
| :--- | :--- | :--- |
| **Architect** | `agents/novel-architect.md` | Thiết kế thế giới có ràng buộc, hồ sơ nhân vật, **ma trận xưng hô tiếng Việt**, Compass và mở rộng Rolling Arc. |
| **Writer** | `agents/novel-writer.md` | Chấp bút theo vòng 4 bước `PLAN → DRAFT → CHECK → COMMIT` và chỉnh sửa theo góp ý của Editor. |
| **Editor** | `agents/novel-editor.md` | Đánh giá **7 chiều** bắt buộc trích dẫn nguyên văn + nén tóm tắt Arc/Volume. |
| **Arbiter** | `agents/novel-arbiter.md` | Trọng tài gọi theo nhu cầu khi người dùng can thiệp (`steer`) hoặc vòng lặp sửa bài bị bế tắc. |
| **Director** | `agents/novel-director.md` | Chuyển chương truyện thành video **Motion Comic (`film.mp4`)** bằng Antigravity `image-generator` + `flow2api`/`dreamina` + `render.mjs` + `mix.py`. |

---

## Tối ưu song ngữ Việt – Anh

| Tiêu chí | Tiếng Việt (`--lang vi`) | English (`--lang en`) |
| :--- | :--- | :--- |
| **Xưng hô & Ngôi kể** | Tự động quản lý & bơm **`address_matrix`** (ta/ngươi, anh/em, tôi/cô, thần/bệ hạ...) vào ngữ cảnh từng chương & Character Dossier | Kỷ luật **Close 3rd / 1st Person**, loại bỏ filter words (*he saw, she noticed*) & head-hopping |
| **Chống văn AI / Dịch máy** | Loại bỏ văn dịch Anh-Việt (*"cảm giác lạnh chạy dọc sống lưng"*), chống convert Hán-Việt cứng nhắc | Bộ lọc chống AI-isms (*"palpable tension"*, *"a testament to"*, *"let out a breath..."*) |
| **Giọng thoại & Dựng phim** | Ngắt câu thoại `lines.json` theo nhịp đọc tự nhiên tiếng Việt, chừa 1/5 dưới khung hình sạch cho phụ đề | Subtext, nhịp thoại sắc nét, đồng bộ phụ đề & hiệu ứng chuyển động camera |

---

## Cấu trúc thư mục Dự án Chuẩn Studio (3 Tầng)

Mỗi bộ truyện + phim motion comic được tổ chức gọn gàng thành **3 tầng rõ ràng** (dùng chung 1 kho nhân vật cho toàn bộ 60 tập, ẩn toàn bộ file kỹ thuật vào `.build/`):

```text
<ten-bo-truyen>/
├── 01_novel/                     # Toàn bộ dữ liệu tiểu thuyết (chapters/, world.json, characters.json, outline.json, reviews/...)
├── 02_cast/                      # DÙNG CHUNG CẢ BỘ (tập 1 → tập 60)
│   ├── CHARACTER-DOSSIER.md      # Hồ sơ tạo hình & bảng xưng hô tiếng Việt
│   ├── voices.json               # Bảng giọng đọc (mặc định ưu tiên VieNeu-TTS 'Ngọc Huyền')
│   └── refs/                     # Ảnh tham chiếu nhân vật (tham_tich.jpg, to_van_ngung.jpg...)
└── 03_episodes/
    └── ep_001/
        ├── STUDIO_BOARD.html     # Mở 1 file xem Video + Bảng Nhân Vật + Storyboard 12+ cảnh
        ├── film.mp4              # Đúng 1 file video thành phẩm mới nhất
        ├── script/               # project.json, lines.json, shots.json, prompts.json, sfx_prompts.json
        ├── media/                # img/, clips/, voice/, sfx/
        └── .build/               # File máy tự sinh (index.html, timing, cues, hi/, hyperframes/, out/)
```

---

## Cài đặt / Installation

### 1. Claude Code (Plugin đầy đủ — 3 Skills + 5 Subagents)

```bash
/plugin marketplace add sonle0311/ainovel-skill
/plugin install ainovel@ainovel-skill
```

Hoặc chạy thử local sau khi clone:

```bash
git clone https://github.com/sonle0311/ainovel-skill.git
claude --plugin-dir ./ainovel-skill
```

### 2. Antigravity (Plugin đầy đủ — 3 Skills + 5 Subagents + Icon)

```bash
git clone https://github.com/sonle0311/ainovel-skill.git
mkdir -p ~/.gemini/config/plugins
ln -sfn "$(pwd)/ainovel-skill" ~/.gemini/config/plugins/ainovel
```

> [!TIP]
> Để render video `film.mp4` (cần Python 3.9+, `ffmpeg`, Node 18+, Google Chrome), chạy 1 lần duy nhất:
> ```bash
> cd ainovel-skill/skills/motion-comic-film/scripts && npm install
> ```

### 3. Mọi Agent khác (Cursor, Codex, Gemini CLI...)

```bash
git clone https://github.com/sonle0311/ainovel-skill.git
mkdir -p ~/.agents/skills
ln -sfn "$(pwd)/ainovel-skill/skills/ainovel" ~/.agents/skills/ainovel
ln -sfn "$(pwd)/ainovel-skill/skills/motion-comic-film" ~/.agents/skills/motion-comic-film
ln -sfn "$(pwd)/ainovel-skill/skills/story-character-design" ~/.agents/skills/story-character-design
```

---

## Cách sử dụng / Usage

### Prompt mẫu gọi trực tiếp qua Agent

- **Viết truyện Tiếng Việt:**
  > *"Dùng skill `ainovel` khởi tạo tiểu thuyết trinh thám tiếng Việt dài 60 chương tại `./dem-mua-pho-co` với ý tưởng: Một thám tử mất trí nhớ lần theo chiếc đồng hồ đồng dừng ở 2:15. Lập thế giới, bảng xưng hô, dàn ý Arc 1 và viết Chương 1."*
- **Chuyển chương truyện thành Video Motion Comic ngay lập tức:**
  > *"Dùng `novel-director` chuyển Chương 1 của `./dem-mua-pho-co` thành video motion comic dọc 9:16. Dùng `image-generator` của Antigravity để tạo cast reference và ảnh storyboard, rồi chuẩn bị stage render `film.mp4`."*
- **Viết truyện Tiếng Anh:**
  > *"Use the `ainovel` skill to initialize a 50-chapter English dark fantasy novel in `./ash-and-tide`, plan Arc 1, draft Chapter 1, and adapt it into a 9:16 motion comic."*

### CLI của Deterministic Engine

<details>
<summary><b>Xem danh sách lệnh <code>novel_engine.py</code> & <code>chapter_to_motion_comic.py</code> (bấm để mở rộng)</b></summary>

```bash
ENGINE=~/.agents/skills/ainovel/scripts/novel_engine.py
BRIDGE=~/.agents/skills/motion-comic-film/scripts/chapter_to_motion_comic.py

# --- PHẦN 1: VIẾT TIỂU THUYẾT ---
python3 "$ENGINE" init ./my-novel --title "Đêm Mưa Phố Cổ" --premise "..." --lang vi --genre "Trinh thám" --target-chapters 60
python3 "$ENGINE" status ./my-novel
python3 "$ENGINE" context ./my-novel --chapter 1 --out ./my-novel/drafts/ch_001_context.json
python3 "$ENGINE" commit-chapter ./my-novel --chapter 1 --file ./my-novel/drafts/ch_001_draft.md --summary-json ./my-novel/drafts/ch_001_summary.json
python3 "$ENGINE" save-review ./my-novel --chapter 1 --review-json ./my-novel/drafts/ch_001_review.json
python3 "$ENGINE" steer ./my-novel --instruction "..." --scope arc
python3 "$ENGINE" export ./my-novel --format md

# --- PHẦN 2: CHUYỂN CHƯƠNG THÀNH MOTION COMIC ---
python3 "$BRIDGE" ./my-novel --chapter 1 --aspect 9:16
# Sau khi tạo voice/<id>.wav + ảnh refs/ & img/ (bằng Antigravity image-generator hoặc flow2api):
python3 ~/.agents/skills/motion-comic-film/scripts/timeline.py ./my-novel/motion_comics/ch_001
python3 ~/.agents/skills/motion-comic-film/scripts/prep_images.py ./my-novel/motion_comics/ch_001 --sheet
node ~/.agents/skills/motion-comic-film/scripts/render.mjs ./my-novel/motion_comics/ch_001 --workers 2
python3 ~/.agents/skills/motion-comic-film/scripts/mix.py ./my-novel/motion_comics/ch_001 --amb rain.wav --music bed.mp3
```

</details>

<details>
<summary><b>Xem cấu trúc thư mục Repository (bấm để mở rộng)</b></summary>

```text
ainovel-skill/
├── plugin.json                              # Antigravity Plugin manifest
├── .claude-plugin/
│   ├── plugin.json                          # Claude Code Plugin manifest
│   └── marketplace.json                     # Claude Code Marketplace registry
├── assets/
│   └── logo.svg                             # Plugin icon (256x256 SVG)
├── README.md                                # Tài liệu hướng dẫn & ghi nguồn
├── LICENSE                                  # MIT License
├── skills/
│   ├── ainovel/                             # Động cơ viết tiểu thuyết dài kỳ (VI/EN)
│   │   ├── SKILL.md
│   │   ├── scripts/novel_engine.py
│   │   └── references/{roles,review-rubric,style-vietnamese,style-english,schemas}.md
│   ├── motion-comic-film/                   # Pipeline dựng phim Motion Comic -> film.mp4
│   │   ├── SKILL.md
│   │   ├── scripts/{chapter_to_motion_comic.py,new_project.py,timeline.py,make_jobs.py,prep_images.py,render.mjs,mix.py}
│   │   ├── stage/index.html
│   │   ├── templates/
│   │   └── references/{prompts,stage,lessons}.md
│   └── story-character-design/              # Thiết kế nhân vật & cast sheet (Python SVG/PNG)
│       ├── SKILL.md
│       ├── scripts/{init_project.py,drawkit/}
│       ├── assets/ & examples/ & references/
└── agents/
    ├── novel-architect.md                   # Subagent: Architect
    ├── novel-writer.md                      # Subagent: Writer
    ├── novel-editor.md                      # Subagent: Editor
    ├── novel-arbiter.md                     # Subagent: Arbiter
    └── novel-director.md                    # Subagent: Motion Comic Director
```

</details>

---

## Ghi nguồn & Credits

- **Novel Engine Architecture:** [**`voocel/ainovel-cli`**](https://github.com/voocel/ainovel-cli) by [**@voocel**](https://github.com/voocel) — nguồn gốc kiến trúc *Deterministic Fact Layer*, *Rolling Arc Planning*, *Step-level Checkpoints*, *3-Tier Adaptive Context*, *4D Historical Chapter Recommendation*, *4 Roles* và *7-Dimension Evidence-Based Review*.
- **Motion Comic & Character Design Pipeline:** [**`sonle0311/motion-comic-studio`**](https://github.com/sonle0311/motion-comic-studio) by [**@sonle0311**](https://github.com/sonle0311) — nguồn gốc bộ skill `motion-comic-film` & `story-character-design`.
- **License:** [MIT License](./LICENSE).
