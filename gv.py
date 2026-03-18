import json
import asyncio
import multiprocessing
import subprocess
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

from playwright.async_api import async_playwright

# ==============================
# CONFIG
# ==============================

CHUNKS_DIR = Path("medival_history_chunks")
AUDIO_DIR  = Path("medival_history_audio")
SLIDES_DIR = Path("medival_history_slides")
VIDEOS_DIR = Path("medival_history_videos")

INTRO_VIDEO = "intro_v0.mp4"
END_VIDEO   = "end_v0.mp4"

WIDTH, HEIGHT = 1920, 1080
FPS           = 30
MAX_WORKERS   = 3

print("CPU cores:", multiprocessing.cpu_count())

# ==============================
# HTML TEMPLATES
# ==============================

def get_content_html(title, markdown_text):
    bullets = ""
    for line in markdown_text.split("\n"):
        if line.strip():
            clean_line = line.strip().lstrip("- ").lstrip("* ")
            bullets += f"<li><span class='bullet-node'></span>{clean_line}</li>"

    return f"""
    <html>
    <head>
    <meta charset="UTF-8">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&family=Noto+Sans+Kannada:wght@400;700&display=swap" rel="stylesheet">
    <style>
        body {{
            margin: 0; padding: 0;
            width: {WIDTH}px; height: {HEIGHT}px;
            background-color: #020202;
            background-image: radial-gradient(circle at 80% 50%, #001a25 0%, #020202 70%);
            font-family: 'Inter', 'Noto Sans Kannada', sans-serif;
            color: #ffffff;
            display: flex; overflow: hidden;
        }}
        .sidebar {{
            width: 500px; height: 100%;
            display: flex; align-items: flex-start;
            padding-left: 80px; padding-top: 100px;
            border-right: 1px solid rgba(255,255,255,0.05);
        }}
        .brand-name {{
            font-size: 24px; font-weight: 600;
            letter-spacing: 5px; color: #00c6ff;
            text-transform: uppercase;
            border-left: 3px solid #00c6ff;
            padding-left: 20px; line-height: 1;
        }}
        .content-area {{
            flex-grow: 1;
            padding: 100px 100px 100px 80px;
            display: flex; flex-direction: column;
            justify-content: center;
        }}
        .title {{
            font-size: 72px; font-weight: 800;
            margin-bottom: 25px; line-height: 1.2;
            color: #ffffff; max-width: 1100px;
        }}
        .accent-line {{
            width: 120px; height: 5px;
            background: #00c6ff; margin-bottom: 60px;
            border-radius: 2px;
            box-shadow: 0 0 20px rgba(0,198,255,0.5);
        }}
        ul {{ list-style: none; padding: 0; margin: 0; }}
        li {{
            font-size: 42px; line-height: 1.5;
            margin-bottom: 40px;
            display: flex; align-items: flex-start;
            color: #cfcfcf; font-weight: 400;
        }}
        .bullet-node {{
            width: 8px; height: 28px;
            background: #00c6ff;
            margin-top: 18px; margin-right: 30px;
            flex-shrink: 0; border-radius: 1px;
        }}
    </style>
    </head>
    <body>
        <div class="sidebar">
            <div class="brand-name">SRINIVAS IAS ACADEMY</div>
        </div>
        <div class="content-area">
            <div class="title">{title}</div>
            <div class="accent-line"></div>
            <ul>{bullets}</ul>
        </div>
    </body>
    </html>
    """


def get_intro_html(session_name, section_heading):
    return f"""
    <html>
    <head>
        <meta charset="UTF-8">
        <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Kannada:wght@400;700;800&display=swap" rel="stylesheet">
        <style>
            body {{
                margin: 0; background: #020202; color: white;
                font-family: 'Noto Sans Kannada', sans-serif;
                display: flex; flex-direction: column;
                align-items: center; justify-content: center;
                text-align: center;
                width: {WIDTH}px; height: {HEIGHT}px;
                background-image: radial-gradient(circle at 50% 50%, #001a25 0%, #020202 80%);
            }}
            .tag {{
                font-size: 30px; color: #00c6ff;
                border: 2px solid #00c6ff;
                padding: 10px 40px; border-radius: 50px;
                margin-bottom: 40px;
            }}
            .chapter {{
                font-size: 72px; font-weight: 800;
                max-width: 1500px; line-height: 1.2;
            }}
            .bar {{
                width: 300px; height: 4px;
                background: linear-gradient(90deg, transparent, #00c6ff, transparent);
                margin: 50px 0;
            }}
            .module {{ font-size: 45px; color: #aaa; }}
        </style>
    </head>
    <body>
        <div class="tag">ಮಧ್ಯಕಾಲೀನ ಭಾರತ ಇತಿಹಾಸ</div>
        <div class="chapter">{session_name}</div>
        <div class="bar"></div>
        <div class="module">{section_heading}</div>
    </body>
    </html>
    """


# ==============================
# SLIDE GENERATOR
# ==============================

async def generate_slides(chunk_file: Path, timeline_file: Path, slides_dir: Path, session_name: str):

    with open(chunk_file, "r", encoding="utf-8") as f:
        meta = json.load(f)

    with open(timeline_file, "r", encoding="utf-8") as f:
        timeline = json.load(f)

    slides_dir.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})

        # Intro slide
        await page.set_content(
            get_intro_html(session_name, meta.get("module_title", ""))
        )
        await page.screenshot(path=str(slides_dir / "slide_intro.png"))

        # Content slides (one per chunk/segment)
        for i, segment in enumerate(timeline):
            await page.set_content(
                get_content_html(
                    segment["display"]["title"],
                    segment["display"]["markdown"]
                )
            )
            await page.screenshot(path=str(slides_dir / f"slide_{i}.png"))

        await browser.close()


# ==============================
# FFMPEG HELPERS
# ==============================

def render_segment(slide, audio, out):
    subprocess.run([
        "ffmpeg", "-y",
        "-loop", "1", "-i", slide,
        "-i", audio,
        "-c:v", "libx264", "-tune", "stillimage",
        "-shortest", "-pix_fmt", "yuv420p",
        "-vf", f"scale={WIDTH}:{HEIGHT}",
        "-r", str(FPS),
        out
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def concat_videos(video_list, output_path):
    concat_file = output_path.parent / f"_concat_{output_path.stem}.txt"
    with open(concat_file, "w") as f:
        for v in video_list:
            f.write(f"file '{Path(v).resolve()}'\n")
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        str(output_path)
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    concat_file.unlink(missing_ok=True)


# ==============================
# ASSEMBLE ONE SECTION VIDEO
# ==============================

def assemble_section_video(timeline_file: Path, slides_dir: Path, output_path: Path):

    with open(timeline_file, "r", encoding="utf-8") as f:
        timeline = json.load(f)

    temp_segs = []

    for i, seg in enumerate(timeline):
        audio = Path(seg["file"].replace("\\", "/")).resolve()
        slide = slides_dir / f"slide_{i}.png"

        if not audio.exists() or not slide.exists():
            print(f"  ⚠️  Missing: {audio.name if not audio.exists() else slide.name}")
            continue

        out = slides_dir / f"seg_video_{i:02d}.mp4"
        render_segment(str(slide), str(audio), str(out))
        temp_segs.append(out)

    if not temp_segs:
        print(f"  ❌ No segments rendered for {output_path.name}")
        return

    # Concat content segments
    content_video = slides_dir / "section_content.mp4"
    concat_videos(temp_segs, content_video)

    # Wrap with intro + end
    subprocess.run([
        "ffmpeg", "-y",
        "-i", INTRO_VIDEO,
        "-i", str(content_video),
        "-i", END_VIDEO,
        "-filter_complex", "[0:v][0:a][1:v][1:a][2:v][2:a]concat=n=3:v=1:a=1",
        "-pix_fmt", "yuv420p",
        str(output_path)
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print(f"  ✅ Section video: {output_path}")


# ==============================
# MODULE WORKER (runs per section)
# ==============================

def process_section(args):
    chunk_file, session_name = args

    section_stem = chunk_file.stem.replace("_chunks", "")

    slides_dir   = SLIDES_DIR / session_name / section_stem
    audio_dir    = AUDIO_DIR  / session_name / section_stem
    timeline_file = audio_dir / "timeline.json"

    section_video = VIDEOS_DIR / session_name / f"{section_stem}.mp4"
    section_video.parent.mkdir(parents=True, exist_ok=True)

    if section_video.exists():
        print(f"  ⏭  Skipped (exists): {section_video.name}")
        return str(section_video)

    if not timeline_file.exists():
        print(f"  ⚠️  No timeline.json for: {section_stem}")
        return None

    print(f"\n  🎬 Rendering section: {section_stem}")

    # Generate slides (needs asyncio)
    asyncio.run(generate_slides(chunk_file, timeline_file, slides_dir, session_name))

    # Assemble video
    assemble_section_video(timeline_file, slides_dir, section_video)

    return str(section_video) if section_video.exists() else None


# ==============================
# SESSION MERGE
# ==============================

def assemble_session_video(session_name: str, section_videos: list):

    session_video = VIDEOS_DIR / session_name / f"{session_name}_FULL.mp4"

    if session_video.exists():
        print(f"  ⏭  Full session video exists: {session_video.name}")
        return

    valid = [v for v in section_videos if v and Path(v).exists()]

    if not valid:
        print(f"  ⚠️  No section videos to merge for session: {session_name}")
        return

    concat_videos(valid, session_video)
    print(f"\n  🎉 Full session video: {session_video}")


# ==============================
# MAIN CONTROLLER
# ==============================

def run():
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)

    # Gather all chunk files grouped by session
    session_dirs = sorted([d for d in CHUNKS_DIR.iterdir() if d.is_dir()])

    if not session_dirs:
        print(f"No session folders found in '{CHUNKS_DIR}/'")
        return

    print(f"📚 Found {len(session_dirs)} sessions\n")

    for session_dir in session_dirs:
        session_name = session_dir.name
        chunk_files  = sorted(session_dir.glob("*_chunks.json"))

        if not chunk_files:
            print(f"⚠️  No chunk files in session: {session_name}")
            continue

        print(f"\n📂 Session: {session_name}  ({len(chunk_files)} sections)")

        jobs = [(cf, session_name) for cf in chunk_files]

        # Parallel section rendering
        with ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
            section_videos = list(executor.map(process_section, jobs))

        # Merge all sections into one full session video (in order)
        assemble_session_video(session_name, section_videos)

    print("\n🎉 All videos completed!")
    print(f"📁 Output: {VIDEOS_DIR}/")


if __name__ == "__main__":
    print("\n🎬 Medieval History Video Pipeline Started\n")
    run()