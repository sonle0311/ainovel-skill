<div align="center">

<img src="./assets/logo.svg" alt="ainovel-skill logo" width="112" height="112" />

# ainovel-skill

**Cross-Agent Autonomous Long-Form Novel Engine (Vietnamese & English)**
*Động cơ sáng tác tiểu thuyết dài kỳ đa Agent — chuẩn Cross-Agent Skill, Antigravity Plugin & Claude Code Plugin*

[![License: MIT](https://img.shields.io/badge/License-MIT-6366F1.svg?style=flat-square)](./LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B%20(Zero%20Deps)-3776AB?style=flat-square&logo=python&logoColor=white)](#cli-của-deterministic-engine)
[![Languages: VI & EN](https://img.shields.io/badge/Craft-Tiếng%20Việt%20%7C%20English-8B5CF6?style=flat-square)](#tối-ưu-song-ngữ-việt--anh)
[![Upstream: voocel/ainovel-cli](https://img.shields.io/badge/Ported%20from-voocel%2Fainovel--cli-D946EF?style=flat-square&logo=github)](https://github.com/voocel/ainovel-cli)

<p>
  <a href="#kiến-trúc-hệ-thống">Kiến trúc</a> •
  <a href="#4-vai-trò-chuyên-biệt">4 Agents</a> •
  <a href="#tối-ưu-song-ngữ-việt--anh">Việt & Anh</a> •
  <a href="#cài-đặt--installation">Cài đặt</a> •
  <a href="#cách-sử-dụng--usage">Sử dụng</a> •
  <a href="#ghi-nguồn--credits">Ghi nguồn</a>
</p>

</div>

---

> [!NOTE]
> **Ghi nguồn / Upstream Credit:** Kiến trúc cốt lõi của **`ainovel-skill`** được port và chuyển hóa sang định dạng **Agent Skill + Antigravity Plugin + Claude Code Plugin** từ dự án mã nguồn mở gốc [**`voocel/ainovel-cli`**](https://github.com/voocel/ainovel-cli) của tác giả [@voocel](https://github.com/voocel).

**`ainovel-skill`** mang triết lý ***"Tầng sự kiện xác định, tầng ngữ nghĩa tự chủ" (Deterministic fact layer, autonomous semantic layer)*** lên mọi AI Coding/Writing Agent (**Antigravity, Claude Code, Cursor, Codex, Gemini CLI...**) — không cần cài Go, không cần cấu hình API key riêng, chạy trực tiếp bằng chính LLM của agent bạn đang dùng.

---

## Kiến trúc hệ thống

Toàn bộ trạng thái truyện được lưu trên đĩa dạng JSON/Markdown có ghi nguyên tử (`temp + fsync + replace`) và checkpoint từng bước (`meta/checkpoints.jsonl`). Máy trạng thái xác định (`novel_engine.py`) điều phối chính xác từng bước mà không để LLM tự đoán luồng:

```mermaid
flowchart LR
    U["Ý tưởng / Premise"] --> A["Architect<br/>World + Characters + Arc 1"]
    A --> E["Deterministic Engine<br/>novel_engine.py"]
    E -->|3-Tier Context + 4D History| W["Writer<br/>Plan → Draft → Check → Commit"]
    W --> ED["Editor<br/>7-Dimension Evidence Review"]
    ED -->|PASS ≥ 7.5| NXT["Advance Chapter"]
    ED -->|REVISE| W
    NXT -->|Hết Arc| ARC["Arc Summary → Roll Next Arc"]
    ARC --> A
    NXT -->|Còn chương| E
    ST["User Steer / Stuck"] -.->|On-demand| ARB["Arbiter<br/>Triage & Audit Log"]
    ARB -.-> E
```

### Điểm nổi bật

| Trụ cột | Cơ chế hoạt động | Giá trị mang lại |
| :--- | :--- | :--- |
| **Filesystem Fact Layer** | `novel.json`, `world.json`, `characters.json`, `outline.json`, `foreshadow.json`, `meta/checkpoints.jsonl` | Dừng/tiếp tục bất cứ lúc nào mà không mất trí nhớ hay lỗi file |
| **Rolling Arc Planning** | Chỉ lập khung Tập (Volume) tương lai, chi tiết hóa **Arc đang viết** | Tránh loãng cốt truyện và lệch nhịp khi truyện dài 50–500+ chương |
| **3-Tier Adaptive Context** | Nén ngữ cảnh 3 tầng (*Chương gần nhất → Tóm tắt Arc → Tóm tắt Tập*) | Giữ trọn mạch truyện dài trong giới hạn context window |
| **4D Historical Recommender** | Tự chấm điểm chương cũ theo *Phục bút · Nhân vật · Đổi trạng thái · Đổi quan hệ* | Không bao giờ quên chi tiết hay phục bút đã gieo từ 30 chương trước |
| **7D Evidence-Based Review** | Mọi nhận xét của Editor **bắt buộc trích dẫn nguyên văn** từ chương truyện | Loại bỏ kiểu khen chung chung hoặc góp ý mơ hồ của AI |
| **Zero Dependencies** | Thuần **Python 3.9+ stdlib** (`scripts/novel_engine.py`) | Chạy tức thì trên macOS, Linux, Windows ở mọi agent |

---

## 4 Vai trò chuyên biệt

Hoạt động ở cả **Multi-Agent Mode** (subagent tách biệt trên Antigravity & Claude Code) lẫn **Single-Agent Mode** (Cursor, Codex, Gemini CLI):

| Agent | File | Nhiệm vụ chính |
| :--- | :--- | :--- |
| **Architect** | `agents/novel-architect.md` | Thiết kế thế giới có ràng buộc/cái giá, hồ sơ nhân vật, **ma trận xưng hô tiếng Việt**, Compass và mở rộng Rolling Arc. |
| **Writer** | `agents/novel-writer.md` | Chấp bút theo vòng 4 bước `PLAN → DRAFT → CHECK → COMMIT` và chỉnh sửa có mục tiêu theo review của Editor. |
| **Editor** | `agents/novel-editor.md` | Đánh giá **7 chiều** (*Nhất quán · Hành vi/OOC · Nhịp điệu · Liên kết · Phục bút · Hook · Thẩm mỹ 5 tiểu mục*) kèm trích dẫn nguyên văn; nén tóm tắt Arc/Volume. |
| **Arbiter** | `agents/novel-arbiter.md` | Trọng tài gọi theo nhu cầu khi người dùng can thiệp (`steer`) hoặc gặp vòng lặp sửa bài bế tắc; ghi log kiểm toán vào `meta/decisions.jsonl`. |

---

## Tối ưu song ngữ Việt – Anh

| Tiêu chí | Tiếng Việt (`--lang vi`) | English (`--lang en`) |
| :--- | :--- | :--- |
| **Xưng hô & Ngôi kể** | Tự động quản lý & bơm **`address_matrix`** (ta/ngươi, anh/em, tôi/cô, thần/bệ hạ...) vào ngữ cảnh từng chương | Kỷ luật **Close 3rd / 1st Person**, loại bỏ filter words (*he saw, she noticed*) & head-hopping |
| **Chống văn AI / Dịch máy** | Loại bỏ văn dịch Anh-Việt (*"cảm giác lạnh chạy dọc sống lưng"*), chống convert Hán-Việt nửa mùa | Bộ lọc chống AI-isms (*"palpable tension"*, *"a testament to"*, *"let out a breath..."*) |
| **Giọng thoại & Nhịp câu** | Vân tay ngôn ngữ riêng từng nhân vật, biến hóa câu ngắn/dài theo nhịp cảnh | Show-don't-tell, subtext, hành động thay trạng từ hội thoại thừa |

---

## Cài đặt / Installation

### 1. Claude Code (Plugin + 4 Subagents)

Chạy 2 lệnh trực tiếp trong **Claude Code**:

```bash
/plugin marketplace add sonle0311/ainovel-skill
/plugin install ainovel@ainovel-skill
```

Hoặc chạy thử local sau khi clone:

```bash
git clone https://github.com/sonle0311/ainovel-skill.git
claude --plugin-dir ./ainovel-skill
```

### 2. Antigravity (Plugin + 4 Subagents + Icon)

```bash
git clone https://github.com/sonle0311/ainovel-skill.git
mkdir -p ~/.gemini/config/plugins
ln -sfn "$(pwd)/ainovel-skill" ~/.gemini/config/plugins/ainovel
```

> [!TIP]
> Sau khi symlink, mở trang **Customizations** trong Antigravity để xem plugin **AI Novel Studio (`ainovel`)** cùng 4 subagent chuyên biệt.

### 3. Mọi Agent khác (Cursor, Codex, Gemini CLI...)

Cài dạng **Cross-Agent Skill** chuẩn vào `~/.agents/skills/` (hoặc `.claude/skills/`, `.cursor/skills/`):

```bash
git clone https://github.com/sonle0311/ainovel-skill.git
mkdir -p ~/.agents/skills
ln -sfn "$(pwd)/ainovel-skill/skills/ainovel" ~/.agents/skills/ainovel
```

---

## Cách sử dụng / Usage

### Prompt mẫu gọi trực tiếp qua Agent

- **Khởi tạo truyện Tiếng Việt:**
  > *"Dùng skill `ainovel` khởi tạo tiểu thuyết trinh thám tiếng Việt dài 60 chương tại `./dem-mua-pho-co` với ý tưởng: Một thám tử mất trí nhớ lần theo chiếc đồng hồ đồng dừng ở 2:15. Lập thế giới, bảng xưng hô và dàn ý Arc 1."*
- **Khởi tạo truyện Tiếng Anh:**
  > *"Use the `ainovel` skill to initialize a 50-chapter English dark fantasy novel in `./ash-and-tide` about a cartographer mapping a disappearing ocean, plan Arc 1, and draft Chapter 1."*
- **Viết tiếp / Can thiệp / Xuất bản thảo:**
  > *"Kiểm tra trạng thái `./dem-mua-pho-co`, viết tiếp chương kế tiếp và chạy Editor review 7 chiều."*
  > *"Can thiệp cốt truyện (`steer`): cho nhân vật Lan giữ một bí mật về chiếc đồng hồ từ chương 3."*
  > *"Export toàn bộ `./dem-mua-pho-co` ra file Markdown."*

### CLI của Deterministic Engine

<details>
<summary><b>Xem danh sách lệnh <code>novel_engine.py</code> (bấm để mở rộng)</b></summary>

```bash
ENGINE=~/.agents/skills/ainovel/scripts/novel_engine.py

# 1. Khởi tạo dự án truyện mới
python3 "$ENGINE" init ./my-novel --title "Đêm Mưa Phố Cổ" --premise "..." --lang vi --genre "Trinh thám" --target-chapters 60

# 2. Xem trạng thái & bước tiếp theo (Deterministic Router)
python3 "$ENGINE" status ./my-novel

# 3. Tạo gói ngữ cảnh 3 tầng + gợi ý 4 chiều + bảng xưng hô cho chương N
python3 "$ENGINE" context ./my-novel --chapter 1 --out ./my-novel/drafts/ch_001_context.json

# 4. Commit chương & tóm tắt chương nguyên tử
python3 "$ENGINE" commit-chapter ./my-novel --chapter 1 --file ./my-novel/drafts/ch_001_draft.md --summary-json ./my-novel/drafts/ch_001_summary.json

# 5. Lưu đánh giá 7 chiều của Editor (tự kiểm chứng trích dẫn nguyên văn)
python3 "$ENGINE" save-review ./my-novel --chapter 1 --review-json ./my-novel/drafts/ch_001_review.json

# 6. Quản lý sổ phục bút (Foreshadowing Ledger)
python3 "$ENGINE" foreshadow ./my-novel add --title "Đồng hồ dừng 2:15" --planted-chapter 1 --payoff-by 10 --characters "Minh"

# 7. Ghi nhận can thiệp của người dùng (Arbiter sẽ phân loại & cập nhật)
python3 "$ENGINE" steer ./my-novel --instruction "..." --scope arc

# 8. Xuất toàn bộ bản thảo ra Markdown hoặc TXT
python3 "$ENGINE" export ./my-novel --format md
```

</details>

<details>
<summary><b>Xem cấu trúc thư mục Repository (bấm để mở rộng)</b></summary>

```text
ainovel-skill/
├── plugin.json                        # Antigravity Plugin manifest
├── .claude-plugin/
│   ├── plugin.json                    # Claude Code Plugin manifest
│   └── marketplace.json               # Claude Code Marketplace registry
├── assets/
│   └── logo.svg                       # Plugin icon (256x256 SVG)
├── README.md                          # Tài liệu hướng dẫn & ghi nguồn
├── LICENSE                            # MIT License
├── skills/
│   └── ainovel/
│       ├── SKILL.md                   # Cross-Agent Skill chính
│       ├── scripts/
│       │   └── novel_engine.py        # Deterministic Engine & Context Builder (Python 3)
│       └── references/
│           ├── roles.md               # Hợp đồng 4 vai trò Architect / Writer / Editor / Arbiter
│           ├── review-rubric.md       # Thang chấm 7 chiều bắt buộc trích dẫn nguyên văn
│           ├── style-vietnamese.md    # Hướng dẫn văn phong & xưng hô Tiếng Việt
│           ├── style-english.md       # Hướng dẫn văn phong & POV Tiếng Anh
│           └── schemas.md             # Chuẩn JSON của Filesystem Fact Layer
└── agents/
    ├── novel-architect.md             # Subagent: Architect
    ├── novel-writer.md                # Subagent: Writer
    ├── novel-editor.md                # Subagent: Editor
    └── novel-arbiter.md               # Subagent: Arbiter
```

</details>

---

## Ghi nguồn & Credits

- **Original Project & Architecture:** [**`voocel/ainovel-cli`**](https://github.com/voocel/ainovel-cli) by [**@voocel**](https://github.com/voocel) — nguồn gốc kiến trúc *Deterministic Fact Layer*, *Rolling Arc Planning*, *Step-level Checkpoints*, *3-Tier Adaptive Context*, *4D Historical Chapter Recommendation*, *4 Roles (Architect / Writer / Editor / Arbiter)* và *7-Dimension Evidence-Based Review*.
- **License:** [MIT License](./LICENSE).
