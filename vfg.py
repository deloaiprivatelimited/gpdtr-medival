"""
generate_videos.py
==================
Generates:
  1. Per-module MP4  → videos/<session>/<module>.mp4  (with intro + end)
  2. Full session MP4 → videos/<session>/FULL_SESSION.mp4 (intro + all modules + end)

Requires:
  - Playwright  (pip install playwright && playwright install chromium)
  - ffmpeg      (in PATH)

Directory assumptions (mirrors your existing pipeline):
  CHUNKS_DIR  = medival_history_merged/processed_modules/**/*.json
  AUDIO_DIR   = audio_output/<session>/<module_title>/
                    timeline.json
                    seg_0000.wav, seg_0001.wav ...
  OUTPUT_DIR  = videos/
"""

import json
import asyncio
import re
import subprocess
from pathlib import Path

from playwright.async_api import async_playwright

# ==============================
# CONFIG
# ==============================

CHUNKS_DIR  = Path("medival_history_merged/processed_modules")
AUDIO_DIR   = Path("audio_output")
OUTPUT_DIR  = Path("videos")

INTRO_VIDEO = "intro_v0.mp4"   # set "" to skip
END_VIDEO   = "end_v0.mp4"     # set "" to skip

WIDTH, HEIGHT = 1920, 1080
FPS           = 30
DEBUG         = False   # True -> first module only


# ==============================
# DESIGN TOKENS
# ==============================

BRAND   = "#00c6ff"
BG      = "#020202"
TEXT    = "#ffffff"
SUBTEXT = "#cfcfcf"
ACCENT  = "#00c6ff"
WARN    = "#ffc800"
DANGER  = "#ff6b6b"


# ==============================
# HELPERS
# ==============================

def slugify(text: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', '', text).strip().replace(" ", "_")


# ==============================
# BASE HTML WRAPPER
# ==============================

def base_html(body: str) -> str:
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&family=Noto+Sans+Kannada:wght@400;600;700&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {WIDTH}px; height: {HEIGHT}px;
    background: {BG};
    background-image: radial-gradient(circle at 75% 50%, #001a25 0%, {BG} 65%);
    font-family: 'Inter', 'Noto Sans Kannada', sans-serif;
    color: {TEXT};
    display: flex;
    overflow: hidden;
  }}
  .sidebar {{
    width: 380px; height: 100%;
    display: flex; flex-direction: column;
    padding: 70px 0 70px 60px;
    border-right: 1px solid rgba(255,255,255,0.06);
    flex-shrink: 0;
  }}
  .brand {{
    font-size: 18px; font-weight: 700;
    letter-spacing: 4px; color: {BRAND};
    text-transform: uppercase;
    border-left: 3px solid {BRAND};
    padding-left: 16px; line-height: 1.4;
  }}
  .sidebar-chapter {{
    margin-top: 40px;
    font-size: 20px; color: rgba(255,255,255,0.35);
    line-height: 1.8; padding-right: 30px;
  }}
  .sidebar-chunk-type {{
    margin-top: auto;
    font-size: 16px; font-weight: 600;
    letter-spacing: 3px; text-transform: uppercase;
    color: rgba(0,198,255,0.5);
  }}
  .content {{
    flex-grow: 1;
    padding: 60px 80px 60px 70px;
    display: flex; flex-direction: column;
    justify-content: center; overflow: hidden;
  }}
  .slide-title {{
    font-size: 50px; font-weight: 800;
    line-height: 1.25; margin-bottom: 16px;
    color: {TEXT};
  }}
  .accent-line {{
    width: 90px; height: 4px;
    background: {BRAND};
    margin-bottom: 40px; border-radius: 2px;
    box-shadow: 0 0 16px rgba(0,198,255,0.45);
  }}
  .two-col {{
    display: flex; gap: 56px;
    align-items: flex-start; flex-grow: 1;
  }}
  .col-text {{ flex: 1; }}
  .col-visual {{ flex: 0 0 500px; }}
  .bullet-list {{ list-style: none; }}
  .bullet-list li {{
    font-size: 34px; line-height: 1.6;
    margin-bottom: 24px; display: flex;
    align-items: flex-start; color: {SUBTEXT};
  }}
  .bullet-node {{
    width: 6px; height: 24px; min-height: 24px;
    background: {BRAND}; margin-top: 12px;
    margin-right: 22px; flex-shrink: 0;
    border-radius: 1px;
  }}
  .type-badge {{
    display: inline-block;
    font-size: 18px; font-weight: 700;
    letter-spacing: 3px; text-transform: uppercase;
    color: {BRAND}; border: 1px solid rgba(0,198,255,0.3);
    padding: 5px 18px; border-radius: 20px;
    margin-bottom: 20px;
  }}
  .exam-tip {{
    background: rgba(255,200,0,0.07);
    border: 1px solid rgba(255,200,0,0.25);
    border-radius: 10px; padding: 18px 24px;
    font-size: 28px; margin-top: 24px;
    color: {SUBTEXT};
  }}
  .exam-tip-label {{
    font-size: 18px; font-weight: 700;
    color: {WARN}; letter-spacing: 2px;
    text-transform: uppercase; margin-bottom: 8px;
  }}
  .cause-box {{
    background: rgba(255,100,100,0.07);
    border: 1px solid rgba(255,100,100,0.2);
    border-radius: 12px; padding: 24px 30px;
    flex: 1;
  }}
  .effect-box {{
    background: rgba(0,198,255,0.07);
    border: 1px solid rgba(0,198,255,0.2);
    border-radius: 12px; padding: 24px 30px;
    flex: 1;
  }}
  .box-label {{
    font-size: 18px; font-weight: 700;
    letter-spacing: 3px; text-transform: uppercase;
    margin-bottom: 14px;
  }}
  .visual-placeholder {{
    border: 1px dashed rgba(0,198,255,0.3);
    border-radius: 10px; padding: 36px;
    text-align: center;
    color: rgba(255,255,255,0.3);
    font-size: 24px; line-height: 1.8;
  }}
  .timeline-bar {{ display: flex; flex-direction: column; gap: 0; }}
  .timeline-item {{ display: flex; align-items: flex-start; gap: 20px; padding-bottom: 24px; }}
  .tl-dot-col {{ display: flex; flex-direction: column; align-items: center; flex-shrink: 0; width: 28px; }}
  .tl-dot {{ width: 14px; height: 14px; border-radius: 50%; background: {BRAND}; flex-shrink: 0; }}
  .tl-line {{ width: 2px; flex-grow: 1; min-height: 24px; background: rgba(0,198,255,0.25); margin-top: 4px; }}
  .tl-content {{ flex: 1; }}
  .tl-year {{ font-size: 20px; font-weight: 700; color: {BRAND}; margin-bottom: 4px; }}
  .tl-text {{ font-size: 28px; color: {SUBTEXT}; line-height: 1.5; }}
  .intro-domain {{ font-size: 24px; color: {BRAND}; letter-spacing: 3px; text-transform: uppercase; margin-bottom: 20px; }}
  .intro-title {{ font-size: 72px; font-weight: 800; line-height: 1.15; margin-bottom: 20px; }}
  .intro-script {{ font-size: 36px; color: {SUBTEXT}; max-width: 1100px; line-height: 1.65; }}
</style>
</head>
<body>
{body}
</body>
</html>"""


# ==============================
# SIDEBAR
# ==============================

def sidebar(module: dict, chunk_type: str) -> str:
    chapter      = module.get("chapter_title", "")
    module_title = module.get("module_title", "")
    type_labels  = {
        "intro":                "ಪರಿಚಯ",
        "definition":           "ವ್ಯಾಖ್ಯಾನ",
        "concept_explanation":  "ಪರಿಕಲ್ಪನೆ",
        "event_analysis":       "ಘಟನೆ ವಿಶ್ಲೇಷಣೆ",
        "structure_explanation":"ರಚನೆ ವಿವರಣೆ",
        "map_analysis":         "ನಕ್ಷೆ ವಿಶ್ಲೇಷಣೆ",
        "timeline_analysis":    "ಕಾಲಕ್ರಮ",
        "cause_effect":         "ಕಾರಣ ಪರಿಣಾಮ",
        "recap":                "ಪುನರಾವರ್ತನೆ",
        "pedagogy":             "ಗಮನಿಸಿ",
        "exam_tip":             "ಪರೀಕ್ಷಾ ಸೂಚನೆ",
    }
    label = type_labels.get(chunk_type, chunk_type)
    return f"""<div class="sidebar">
  <div class="brand">GPSTR<br>ACADEMY</div>
  <div class="sidebar-chapter">
    <div style="margin-bottom:8px;font-size:16px;color:rgba(255,255,255,0.25);
                letter-spacing:2px;text-transform:uppercase">ಅಧ್ಯಾಯ</div>
    <div style="font-size:22px;color:rgba(255,255,255,0.55);line-height:1.5">{chapter}</div>
    <div style="margin-top:16px;font-size:18px;color:rgba(255,255,255,0.3);
                line-height:1.6">{module_title}</div>
  </div>
  <div class="sidebar-chunk-type">{label}</div>
</div>"""


# ==============================
# VISUAL + TIP BUILDERS
# ==============================

def build_visual(visual: dict) -> str:
    if not visual or visual.get("type") == "none":
        return ""
    vtype = visual.get("type", "")
    desc  = visual.get("description", "")
    icon_map = {
        "flow":       ("→", "ಹರಿವಿನ ರೇಖಾಚಿತ್ರ"),
        "hierarchy":  ("⊤", "ಶ್ರೇಣಿ ರಚನೆ"),
        "comparison": ("⇔", "ತುಲನಾತ್ಮಕ ನಕ್ಷೆ"),
    }
    icon, label = icon_map.get(vtype, ("◈", vtype))
    short = desc[:160] + ("…" if len(desc) > 160 else "")
    return f"""<div class="visual-placeholder">
  <div style="font-size:48px;margin-bottom:14px;color:{BRAND}">{icon}</div>
  <div style="font-size:20px;color:{BRAND};letter-spacing:2px;text-transform:uppercase;
              margin-bottom:12px">{label}</div>
  <div style="font-size:22px;line-height:1.7">{short}</div>
</div>"""


def build_exam_tip_html(chunk: dict) -> str:
    et = chunk.get("exam_tip") or {}
    if not et.get("pattern"):
        return ""
    return f"""<div class="exam-tip">
  <div class="exam-tip-label">💡 ಪರೀಕ್ಷಾ ಸೂಚನೆ</div>
  <div>{et.get('pattern','')}</div>
  <div style="margin-top:8px;color:rgba(255,200,0,0.6);font-size:24px">
    ⚠ {et.get('distractor_logic','')}
  </div>
</div>"""


def bullets_html(items: list, color: str = BRAND) -> str:
    items_html = "".join(
        f"<li><span class='bullet-node' style='background:{color}'></span>{b}</li>"
        for b in items
    )
    return f"<ul class='bullet-list'>{items_html}</ul>"


# ==============================
# SLIDE BUILDERS PER CHUNK TYPE
# ==============================

def slide_intro(chunk: dict, module: dict) -> str:
    blts = bullets_html(chunk.get("display_bullets") or [])
    body = f"""{sidebar(module, 'intro')}
<div class="content" style="justify-content:center">
  <div class="intro-domain">{module.get('target_exam','')} · ಸಮಾಜ ವಿಜ್ಞಾನ</div>
  <div class="intro-title">{chunk.get('chunk_title','')}</div>
  <div class="accent-line"></div>
  <div class="intro-script">{chunk.get('script','')[:380]}</div>
  <div style="margin-top:40px">{blts}</div>
</div>"""
    return base_html(body)


def slide_default(chunk: dict, module: dict, chunk_type: str) -> str:
    vis_html = build_visual(chunk.get("visual") or {})
    blts     = bullets_html(chunk.get("display_bullets") or [])
    exam     = build_exam_tip_html(chunk)
    if vis_html:
        inner = f"""<div class="two-col">
  <div class="col-text">{blts}{exam}</div>
  <div class="col-visual">{vis_html}</div>
</div>"""
    else:
        inner = f"{blts}{exam}"
    body = f"""{sidebar(module, chunk_type)}
<div class="content">
  <div class="type-badge">{chunk_type.replace('_',' ')}</div>
  <div class="slide-title">{chunk.get('chunk_title','')}</div>
  <div class="accent-line"></div>
  {inner}
</div>"""
    return base_html(body)


def slide_cause_effect(chunk: dict, module: dict) -> str:
    bullets = chunk.get("display_bullets") or []
    mid     = max(1, len(bullets) // 2)
    causes  = bullets[:mid]
    effects = bullets[mid:]
    c_items = "".join(
        f"<li><span class='bullet-node' style='background:{DANGER}'></span>{b}</li>"
        for b in causes
    )
    e_items = "".join(
        f"<li><span class='bullet-node'></span>{b}</li>" for b in effects
    )
    body = f"""{sidebar(module, 'cause_effect')}
<div class="content">
  <div class="type-badge">ಕಾರಣ · ಪರಿಣಾಮ</div>
  <div class="slide-title">{chunk.get('chunk_title','')}</div>
  <div class="accent-line"></div>
  <div style="display:flex;gap:40px;flex-grow:1;align-items:flex-start">
    <div class="cause-box">
      <div class="box-label" style="color:{DANGER}">ಕಾರಣ</div>
      <ul class="bullet-list">{c_items}</ul>
    </div>
    <div style="display:flex;align-items:center;font-size:48px;color:{BRAND};margin-top:60px">→</div>
    <div class="effect-box">
      <div class="box-label" style="color:{BRAND}">ಪರಿಣಾಮ</div>
      <ul class="bullet-list">{e_items}</ul>
    </div>
  </div>
  {build_exam_tip_html(chunk)}
</div>"""
    return base_html(body)


def slide_timeline_analysis(chunk: dict, module: dict) -> str:
    bullets  = chunk.get("display_bullets") or []
    tl_items = ""
    for i, b in enumerate(bullets):
        m         = re.match(r"^([^:：]+[:：]\s*)(.+)", b)
        year_part = m.group(1).strip(": ：") if m else ""
        text_part = m.group(2) if m else b
        is_last   = (i == len(bullets) - 1)
        line_html = "" if is_last else '<div class="tl-line"></div>'
        tl_items += f"""<div class="timeline-item">
  <div class="tl-dot-col"><div class="tl-dot"></div>{line_html}</div>
  <div class="tl-content">
    <div class="tl-year">{year_part}</div>
    <div class="tl-text">{text_part}</div>
  </div>
</div>"""
    body = f"""{sidebar(module, 'timeline_analysis')}
<div class="content">
  <div class="type-badge">ಕಾಲರೇಖೆ</div>
  <div class="slide-title">{chunk.get('chunk_title','')}</div>
  <div class="accent-line"></div>
  <div class="timeline-bar">{tl_items}</div>
  {build_exam_tip_html(chunk)}
</div>"""
    return base_html(body)


def slide_recap(chunk: dict, module: dict) -> str:
    blts = bullets_html(chunk.get("display_bullets") or [])
    body = f"""{sidebar(module, 'recap')}
<div class="content">
  <div class="type-badge">ಪುನರಾವರ್ತನೆ</div>
  <div class="slide-title">{chunk.get('chunk_title','')}</div>
  <div class="accent-line"></div>
  {blts}
  <div style="margin-top:36px;padding:20px 28px;
              background:rgba(0,198,255,0.07);
              border:1px solid rgba(0,198,255,0.2);
              border-radius:12px;font-size:30px;color:{SUBTEXT};line-height:1.7">
    {chunk.get('script','')[:300]}
  </div>
</div>"""
    return base_html(body)


def slide_pedagogy(chunk: dict, module: dict) -> str:
    p    = chunk.get("pedagogy_note") or {}
    body = f"""{sidebar(module, 'pedagogy')}
<div class="content" style="justify-content:center">
  <div class="type-badge">ತಪ್ಪು ಗ್ರಹಿಕೆ ಸರಿಪಡಿಸುವಿಕೆ</div>
  <div class="slide-title">{chunk.get('chunk_title','')}</div>
  <div class="accent-line"></div>
  <div style="display:flex;flex-direction:column;gap:32px;max-width:1200px">
    <div style="background:rgba(255,100,100,0.08);border:1px solid rgba(255,100,100,0.3);
                border-radius:14px;padding:32px 40px;">
      <div style="font-size:18px;font-weight:700;color:{DANGER};letter-spacing:3px;
                  text-transform:uppercase;margin-bottom:14px">⚠ ತಪ್ಪು ಗ್ರಹಿಕೆ</div>
      <div style="font-size:36px;color:{SUBTEXT};line-height:1.6">{p.get('misconception','')}</div>
    </div>
    <div style="background:rgba(0,255,120,0.06);border:1px solid rgba(0,255,120,0.25);
                border-radius:14px;padding:32px 40px;">
      <div style="font-size:18px;font-weight:700;color:#44cc88;letter-spacing:3px;
                  text-transform:uppercase;margin-bottom:14px">✓ ಸರಿಯಾದ ಗ್ರಹಿಕೆ</div>
      <div style="font-size:36px;color:{SUBTEXT};line-height:1.6">{p.get('correction_strategy','')}</div>
    </div>
  </div>
</div>"""
    return base_html(body)


def slide_exam_tip_full(chunk: dict, module: dict) -> str:
    et   = chunk.get("exam_tip") or {}
    body = f"""{sidebar(module, 'exam_tip')}
<div class="content" style="justify-content:center">
  <div class="type-badge">ಪರೀಕ್ಷಾ ಸೂಚನೆ · GPSTR</div>
  <div class="slide-title">{chunk.get('chunk_title','')}</div>
  <div class="accent-line"></div>
  <div style="display:flex;flex-direction:column;gap:32px;max-width:1200px">
    <div style="background:rgba(255,200,0,0.07);border:1px solid rgba(255,200,0,0.3);
                border-radius:14px;padding:32px 40px;">
      <div style="font-size:18px;font-weight:700;color:{WARN};letter-spacing:3px;
                  text-transform:uppercase;margin-bottom:14px">💡 ಪ್ರಶ್ನಾ ಮಾದರಿ</div>
      <div style="font-size:36px;color:{SUBTEXT};line-height:1.6">{et.get('pattern','')}</div>
    </div>
    <div style="background:rgba(255,100,100,0.07);border:1px solid rgba(255,100,100,0.25);
                border-radius:14px;padding:28px 40px;">
      <div style="font-size:18px;font-weight:700;color:{DANGER};letter-spacing:3px;
                  text-transform:uppercase;margin-bottom:14px">⚠ ತಪ್ಪು ಆಯ್ಕೆ ತರ್ಕ</div>
      <div style="font-size:32px;color:rgba(255,255,255,0.5);line-height:1.6">{et.get('distractor_logic','')}</div>
    </div>
  </div>
</div>"""
    return base_html(body)


# ==============================
# CHUNK TYPE -> SLIDE HTML
# ==============================

def chunk_to_html(chunk: dict, module: dict, segment_type: str = "script") -> str:
    if segment_type == "pedagogy":
        return slide_pedagogy(chunk, module)
    if segment_type == "exam_tip":
        return slide_exam_tip_full(chunk, module)

    ctype = chunk.get("type", "")
    if ctype == "intro":
        return slide_intro(chunk, module)
    if ctype == "cause_effect":
        return slide_cause_effect(chunk, module)
    if ctype == "timeline_analysis":
        return slide_timeline_analysis(chunk, module)
    if ctype == "recap":
        return slide_recap(chunk, module)
    # default: definition, concept_explanation, event_analysis,
    #          structure_explanation, map_analysis
    return slide_default(chunk, module, ctype)


# ==============================
# BUILD SLIDE PLAN
# mirrors generate_Aduio.py label convention:
#   chunk_{i}_script
#   chunk_{i}_pedagogy   (if pedagogy_note exists)
#   chunk_{i}_exam_tip   (if exam_tip exists)
# ==============================

def build_slide_plan(module_data: dict, slides_dir: Path) -> list[dict]:
    plan   = []
    chunks = module_data.get("chunks", [])
    for i, chunk in enumerate(chunks):
        # script slide
        label = f"chunk_{i}_script"
        plan.append({
            "label":      label,
            "slide_path": slides_dir / f"{label}.png",
            "html":       chunk_to_html(chunk, module_data, "script"),
        })
        # pedagogy slide
        if (chunk.get("pedagogy_note") or {}).get("misconception"):
            label = f"chunk_{i}_pedagogy"
            plan.append({
                "label":      label,
                "slide_path": slides_dir / f"{label}.png",
                "html":       chunk_to_html(chunk, module_data, "pedagogy"),
            })
        # exam tip slide
        if (chunk.get("exam_tip") or {}).get("pattern"):
            label = f"chunk_{i}_exam_tip"
            plan.append({
                "label":      label,
                "slide_path": slides_dir / f"{label}.png",
                "html":       chunk_to_html(chunk, module_data, "exam_tip"),
            })
    return plan


# ==============================
# RENDER SLIDES (Playwright)
# ==============================

async def render_slides(page, plan: list[dict]):
    for entry in plan:
        if entry["slide_path"].exists():
            continue
        print(f"    🖼  {entry['slide_path'].name}")
        await page.set_content(entry["html"], wait_until="networkidle")
        await page.wait_for_timeout(400)
        await page.screenshot(path=str(entry["slide_path"]))


# ==============================
# FFMPEG HELPERS
# ==============================

def run_ffmpeg(cmd: list, label: str) -> bool:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ❌ ffmpeg failed [{label}]")
        print(f"     {result.stderr[-600:]}")
        return False
    return True


def ffmpeg_segment(slide: str, audio: str, out: str, duration: float) -> bool:
    return run_ffmpeg([
        "ffmpeg", "-y",
        "-loop", "1", "-i", slide,
        "-i", audio,
        "-c:v", "libx264", "-tune", "stillimage",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        "-t", str(duration + 0.15),
        "-pix_fmt", "yuv420p",
        "-vf", f"scale={WIDTH}:{HEIGHT}",
        "-r", str(FPS),
        out
    ], Path(out).name)


def ffmpeg_concat(paths: list, out: Path) -> bool:
    concat_txt = out.parent / "_concat.txt"
    with open(concat_txt, "w") as f:
        for p in paths:
            f.write(f"file '{Path(p).resolve()}'\n")
    ok = run_ffmpeg([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_txt),
        "-c", "copy", str(out)
    ], out.name)
    concat_txt.unlink(missing_ok=True)
    return ok


def ffmpeg_wrap_intro_end(content: Path, out: Path) -> bool:
    intro = Path(INTRO_VIDEO) if INTRO_VIDEO else None
    end   = Path(END_VIDEO)   if END_VIDEO   else None

    parts = []
    if intro and intro.exists():
        parts.append(str(intro))
    parts.append(str(content))
    if end and end.exists():
        parts.append(str(end))

    if len(parts) == 1:
        return run_ffmpeg(
            ["ffmpeg", "-y", "-i", parts[0], "-c", "copy", str(out)], out.name
        )

    inputs, filter_parts = [], []
    for idx, p in enumerate(parts):
        inputs += ["-i", p]
        filter_parts.append(f"[{idx}:v][{idx}:a]")

    n = len(parts)
    fcomplex = "".join(filter_parts) + f"concat=n={n}:v=1:a=1[v][a]"
    return run_ffmpeg([
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", fcomplex,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-c:a", "aac",
        "-pix_fmt", "yuv420p", str(out)
    ], out.name)


# ==============================
# ASSEMBLE ONE MODULE (content only)
# ==============================

def assemble_module_content(
    plan:        list[dict],
    timeline:    list[dict],
    slides_dir:  Path,
    audio_dir:   Path,
    content_out: Path,
) -> bool:
    # label -> (timeline_entry, wav_path)
    tl_map = {
        t["label"]: (t, audio_dir / f"seg_{idx:04d}.wav")
        for idx, t in enumerate(timeline)
    }

    segments = []
    for entry in plan:
        match = tl_map.get(entry["label"])
        if not match:
            print(f"    ⚠  No timeline entry for label: {entry['label']}")
            continue
        tl, wav = match
        if not wav.exists():
            print(f"    ⚠  WAV missing: {wav.name}")
            continue
        if not entry["slide_path"].exists():
            print(f"    ⚠  Slide missing: {entry['slide_path'].name}")
            continue

        safe    = re.sub(r'[^\w\-]', '_', entry["label"])
        seg_mp4 = slides_dir / f"seg_{safe}.mp4"
        if not seg_mp4.exists():
            print(f"    🎬 {seg_mp4.name}")
            ok = ffmpeg_segment(
                str(entry["slide_path"]), str(wav),
                str(seg_mp4), tl["duration"]
            )
            if not ok:
                continue
        segments.append(seg_mp4)

    print(f"    ✅ {len(segments)}/{len(plan)} segments ready")
    if not segments:
        print("    ❌ No segments — cannot assemble.")
        return False

    return ffmpeg_concat(segments, content_out)


# ==============================
# COLLECT ALL MODULE JOBS
# ==============================

def collect_jobs() -> list[dict]:
    jobs = []
    for chunk_file in sorted(CHUNKS_DIR.rglob("*.json")):
        with open(chunk_file, "r", encoding="utf-8") as f:
            module_data = json.load(f)

        module_title  = module_data.get("module_title", chunk_file.stem)
        safe_title    = slugify(module_title)
        relative      = chunk_file.relative_to(CHUNKS_DIR)
        session_name  = relative.parent.name
        audio_dir     = AUDIO_DIR / session_name / safe_title
        timeline_file = audio_dir / "timeline.json"

        if not timeline_file.exists():
            print(f"  ⚠  timeline.json missing → skipping [{module_title}]")
            continue

        out_dir = OUTPUT_DIR / session_name
        out_dir.mkdir(parents=True, exist_ok=True)
        safe_stem = slugify(chunk_file.stem)

        jobs.append({
            "chunk_file":    chunk_file,
            "module_data":   module_data,
            "audio_dir":     audio_dir,
            "timeline_file": timeline_file,
            "session":       session_name,
            "module_title":  module_title,
            "out_dir":       out_dir,
            # raw content (no intro/end) — used for session stitching
            "content_mp4":   out_dir / f"{safe_stem}_content.mp4",
            # final module video with intro + end
            "module_mp4":    out_dir / f"{safe_stem}.mp4",
        })
    return jobs


# ==============================
# MAIN
# ==============================

async def main():
    print("\n🎬 Video Pipeline — Kannada Social Studies (GPSTR)\n")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    jobs = collect_jobs()
    if not jobs:
        print("❌ No jobs found. Verify CHUNKS_DIR and AUDIO_DIR paths.")
        return

    if DEBUG:
        jobs = jobs[:1]
        print("🐛 DEBUG — first module only\n")

    print(f"📦 {len(jobs)} module(s) to process\n")

    # group by session for full-session video later
    sessions: dict[str, list] = {}
    for job in jobs:
        sessions.setdefault(job["session"], []).append(job)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page    = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})

        for idx, job in enumerate(jobs, 1):
            print(f"\n── [{idx}/{len(jobs)}] {job['module_title']}")

            if job["module_mp4"].exists():
                print(f"  ⏭  Already done: {job['module_mp4'].name}")
                continue

            with open(job["timeline_file"], "r", encoding="utf-8") as f:
                timeline = json.load(f)

            slides_dir = job["out_dir"] / f"slides_{slugify(job['module_title'])}"
            slides_dir.mkdir(parents=True, exist_ok=True)

            plan = build_slide_plan(job["module_data"], slides_dir)
            print(f"  🖼  Rendering {len(plan)} slides...")
            await render_slides(page, plan)

            ok = assemble_module_content(
                plan, timeline, slides_dir,
                job["audio_dir"], job["content_mp4"]
            )
            if not ok or not job["content_mp4"].exists():
                print("  ❌ Content assembly failed")
                continue

            print(f"  🎞  Wrapping intro/end → {job['module_mp4'].name}")
            ffmpeg_wrap_intro_end(job["content_mp4"], job["module_mp4"])

            if job["module_mp4"].exists():
                mb = job["module_mp4"].stat().st_size // 1_000_000
                print(f"  ✅ {job['module_mp4'].name}  ({mb} MB)")
            else:
                print("  ❌ Module MP4 not created")

        await browser.close()

    # ==============================
    # FULL SESSION VIDEOS
    # ==============================
    print("\n\n═══ Full Session Videos ═══\n")

    for session_name, session_jobs in sessions.items():
        session_out = OUTPUT_DIR / session_name / "FULL_SESSION.mp4"
        if session_out.exists():
            print(f"⏭  {session_out}")
            continue

        parts = [job["content_mp4"] for job in session_jobs if job["content_mp4"].exists()]
        missing = len(session_jobs) - len(parts)
        if missing:
            print(f"  ⚠  {missing} module(s) missing content — included what's available")
        if not parts:
            print(f"❌  No content for session [{session_name}]")
            continue

        print(f"🗂  [{session_name}] {len(parts)} modules → FULL_SESSION.mp4")

        raw = OUTPUT_DIR / session_name / "_session_raw.mp4"
        if ffmpeg_concat(parts, raw):
            ffmpeg_wrap_intro_end(raw, session_out)
            raw.unlink(missing_ok=True)

        if session_out.exists():
            mb = session_out.stat().st_size // 1_000_000
            print(f"✅ {session_out}  ({mb} MB)")
        else:
            print(f"❌ Session video not created")

    print("\n\n🎉 Done!\n")
    print("Output layout:")
    print("  videos/")
    print("    <session>/")
    print("      <module>.mp4         ← module video (intro + content + end)")
    print("      FULL_SESSION.mp4     ← full session (intro + all modules + end)")


if __name__ == "__main__":
    asyncio.run(main())