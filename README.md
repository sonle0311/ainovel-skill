# ainovel-skill — Cross-Agent Long-Form Novel Engine (VI / EN)

> **Upstream Credit / Ghi nguồn:** Kiến trúc cốt lõi của dự án này được port và chuyển hóa sang định dạng **Agent Skill + Antigravity Plugin** từ dự án mã nguồn mở gốc [**`voocel/ainovel-cli`**](https://github.com/voocel/ainovel-cli) (tác giả: [@voocel](https://github.com/voocel)).
>
> *This project is a cross-agent Skill & Antigravity Plugin port inspired by the deterministic multi-agent architecture of [`voocel/ainovel-cli`](https://github.com/voocel/ainovel-cli), optimized for **Vietnamese** and **English** long-form fiction with zero external dependencies.*

---

## Tổng quan / Overview

**`ainovel-skill`** mang triết lý thiết kế ***"Tầng sự kiện xác định, tầng ngữ nghĩa tự chủ" (Deterministic fact layer, autonomous semantic layer)*** của `voocel/ainovel-cli` lên **mọi AI Coding/Writing Agent** (**Antigravity, Claude Code, Cursor, Codex, Gemini CLI...**) mà không cần cài binary Go hay cấu hình API key riêng.

### Điểm nổi bật (Key Features)

- **Filesystem Fact Layer + Step-level Checkpoint**: Toàn bộ trạng thái truyện (`novel.json`, `world.json`, `characters.json`, `outline.json`, `foreshadow.json`, `chapters/`, `summaries/`, `reviews/`, `meta/progress.json`, `meta/checkpoints.jsonl`) được ghi nguyên tử (`temp + fsync + os.replace`) giúp dừng/tiếp tục không mất ngữ cảnh.
- **Rolling Arc Planning (Quy hoạch cuộn 2 tầng)**: Chỉ lập khung cho các Tập (Volume) tương lai và chi tiết hóa **Arc đang viết**, tránh loãng cốt truyện khi kéo dài 50–500+ chương.
- **3-Tier Adaptive Context + 4D Historical Recommender**: Tự động nén ngữ cảnh 3 tầng (*Chương gần nhất → Tóm tắt Arc → Tóm tắt Tập*) và gợi ý chương cũ liên quan theo 4 chiều (*Phục bút đang mở, Nhân vật xuất hiện, Thay đổi trạng thái, Biến chuyển quan hệ*).
- **4 Vai trò chuyên biệt (Multi-Agent & Single-Agent)**:
  - `novel-architect`: Thiết kế thế giới, hồ sơ nhân vật, **ma trận xưng hô tiếng Việt**, Compass & mở rộng Rolling Arc.
  - `novel-writer`: Viết chương theo chu trình `PLAN → DRAFT → CHECK → COMMIT` và chỉnh sửa theo góp ý Editor.
  - `novel-editor`: Đánh giá **7 chiều bắt buộc trích dẫn nguyên văn (Evidence-Based Review)** kèm 5 tiểu mục thẩm mỹ & tóm tắt Arc/Volume.
  - `novel-arbiter`: Trọng tài ngữ nghĩa gọi theo nhu cầu khi người dùng can thiệp (`steer`) hoặc gặp vòng lặp sửa bài bế tắc.
- **Tối ưu song ngữ Việt – Anh**:
  - **Tiếng Việt**: Ma trận xưng hô `address_matrix` tự động bơm vào ngữ cảnh mỗi chương, chống văn dịch máy Anh-Việt, chống convert Hán-Việt cứng nhắc & AI-slop.
  - **Tiếng Anh**: Kỷ luật POV (Close 3rd / 1st), Show-don't-tell, subtext & bộ lọc chống AI-isms.
- **Zero Dependencies**: Script điều phối `scripts/novel_engine.py` viết bằng thuần Python 3 stdlib.

---

## Cấu trúc thư mục / Repository Layout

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
│       ├── SKILL.md                   # Cross-Agent Skill chính (dùng cho mọi agent)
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

---

## Cài đặt / Installation

### 1. Cài cho Claude Code (Plugin đầy đủ — có sẵn Skill + 4 Subagent)

Trong phiên **Claude Code**, chạy 2 lệnh:

```bash
/plugin marketplace add sonle0311/ainovel-skill
/plugin install ainovel@ainovel-skill
```

Hoặc chạy thử trực tiếp từ thư mục local sau khi clone:

```bash
git clone https://github.com/sonle0311/ainovel-skill.git
claude --plugin-dir ./ainovel-skill
```

### 2. Cài cho Antigravity (Plugin đầy đủ — kèm 4 Subagent & Icon)

```bash
git clone https://github.com/sonle0311/ainovel-skill.git
mkdir -p ~/.gemini/config/plugins
ln -sfn "$(pwd)/ainovel-skill" ~/.gemini/config/plugins/ainovel
```

Sau đó mở trang **Customizations** trong Antigravity để kiểm tra plugin **AI Novel Studio (`ainovel`)**.

### 3. Cài dạng Cross-Agent Skill cho mọi Agent khác (Cursor, Codex, Gemini CLI...)

Clone repo và symlink thư mục skill vào `~/.agents/skills/` (hoặc `.claude/skills/`, `.cursor/skills/`):

```bash
git clone https://github.com/sonle0311/ainovel-skill.git
mkdir -p ~/.agents/skills
ln -sfn "$(pwd)/ainovel-skill/skills/ainovel" ~/.agents/skills/ainovel
```

---

## Cách sử dụng / Usage

### Gọi trực tiếp qua Agent

- **Tiếng Việt:**
  > *"Dùng skill `ainovel` khởi tạo một bộ tiểu thuyết trinh thám tiếng Việt dài 60 chương tại `./dem-mua-pho-co` với ý tưởng: Một thám tử mất trí nhớ lần theo chiếc đồng hồ đồng dừng ở 2:15. Lập thế giới, bảng xưng hô và dàn ý Arc 1."*
- **English:**
  > *"Use the `ainovel` skill to initialize a 50-chapter English dark fantasy novel in `./ash-and-tide` about a cartographer mapping a disappearing ocean, plan Arc 1, and draft Chapter 1."*
- **Tiếp tục / Can thiệp / Xuất truyện:**
  > *"Kiểm tra trạng thái `./dem-mua-pho-co`, viết tiếp chương kế tiếp và chạy Editor review 7 chiều."*
  > *"Can thiệp cốt truyện (`steer`): cho nhân vật Lan giữ một bí mật về chiếc đồng hồ từ chương 3."*
  > *"Export toàn bộ `./dem-mua-pho-co` ra file Markdown."*

### CLI của Deterministic Engine (`novel_engine.py`)

```bash
ENGINE=~/.agents/skills/ainovel/scripts/novel_engine.py

# Khởi tạo dự án truyện
python3 "$ENGINE" init ./my-novel --title "Đêm Mưa Phố Cổ" --premise "..." --lang vi --genre "Trinh thám" --target-chapters 60

# Xem trạng thái & bước tiếp theo (Deterministic Router)
python3 "$ENGINE" status ./my-novel

# Tạo gói ngữ cảnh 3 tầng + gợi ý 4 chiều + bảng xưng hô cho chương N
python3 "$ENGINE" context ./my-novel --chapter 1 --out ./my-novel/drafts/ch_001_context.json

# Commit chương & tóm tắt chương nguyên tử
python3 "$ENGINE" commit-chapter ./my-novel --chapter 1 --file ./my-novel/drafts/ch_001_draft.md --summary-json ./my-novel/drafts/ch_001_summary.json

# Lưu đánh giá 7 chiều của Editor (tự kiểm tra trích dẫn nguyên văn)
python3 "$ENGINE" save-review ./my-novel --chapter 1 --review-json ./my-novel/drafts/ch_001_review.json

# Ghi nhận can thiệp của người dùng (Arbiter sẽ xử lý)
python3 "$ENGINE" steer ./my-novel --instruction "..." --scope arc

# Xuất toàn bộ truyện ra Markdown hoặc TXT
python3 "$ENGINE" export ./my-novel --format md
```

---

## Ghi nguồn & Cảm ơn / Credits & Attribution

- **Original Architecture & Inspiration**: [**`voocel/ainovel-cli`**](https://github.com/voocel/ainovel-cli) by [**@voocel**](https://github.com/voocel) — nguồn cảm hứng trực tiếp cho mô hình Deterministic Fact Layer, Rolling Arc Planning, Step-level Checkpoints, 3-tier Adaptive Context, 4-dimension Historical Chapter Recommendation, 4 vai trò Architect/Writer/Editor/Arbiter, và khung đánh giá 7 chiều bắt buộc dẫn chứng.
- **License**: MIT — xem chi tiết trong [LICENSE](./LICENSE).
