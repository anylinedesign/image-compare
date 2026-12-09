"""
이미지 변환 비교 페이지 빌더
사용법: D:\\모음\\원본 폴더에 jpg 를 넣고  python build.py

처리 순서 (이미지 1장당)
  0) 원본 jpg → 가로 1900px 로 리사이즈 (비율 유지) → 0.jpg  (비교 기준 '원본')
  1) 1.png  : 무손실 PNG (optimize, 압축레벨 9)
  2) 2.png  : 압축 PNG — libimagequant 로 256색 팔레트 양자화 (pngquant 와 같은 엔진)
  3) 3.webp : WebP 손실 압축 (quality 80, method 6)
결과: images/NN/ 에 4개 파일, index.html 에 비교 박스 생성
"""
from pathlib import Path
import html
import shutil

from PIL import Image, ImageOps
import imagequant

ROOT = Path(__file__).resolve().parent
SRC_DIR = ROOT / "원본"
OUT_DIR = ROOT / "images"
TARGET_WIDTH = 1900
JPEG_QUALITY = 95
WEBP_QUALITY = 80
SRC_EXTS = {".jpg", ".jpeg", ".JPG", ".JPEG"}

VERSIONS = [  # (키, 파일명, 표시 이름, 설명)
    ("v0", "0.jpg", "원본", f"JPG · {TARGET_WIDTH}px 리사이즈"),
    ("v1", "1.png", "1", "PNG 무손실"),
    ("v2", "2.png", "2", "PNG 압축 (256색)"),
    ("v3", "3.webp", "3", f"WebP q{WEBP_QUALITY}"),
]


def resize_to_width(img: Image.Image, width: int) -> Image.Image:
    """가로 width 로 맞춘다(세로는 비율 유지). 이미 같으면 그대로."""
    if img.width == width:
        return img
    height = round(img.height * width / img.width)
    return img.resize((width, height), Image.LANCZOS)


def convert_one(src: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as raw:
        img = ImageOps.exif_transpose(raw).convert("RGB")  # 회전 정보 반영
    src_size = (img.width, img.height)
    img = resize_to_width(img, TARGET_WIDTH)

    img.save(out / "0.jpg", "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    img.save(out / "1.png", "PNG", optimize=True, compress_level=9)
    imagequant.quantize_pil_image(img, dithering_level=1.0, max_colors=256).save(
        out / "2.png", "PNG", optimize=True
    )
    img.save(out / "3.webp", "WEBP", quality=WEBP_QUALITY, method=6)

    return {
        "name": src.name,
        "src_bytes": src.stat().st_size,
        "src_size": src_size,
        "size": (img.width, img.height),
        "bytes": {k: (out / f).stat().st_size for k, f, _, _ in VERSIONS},
    }


def fmt_bytes(n: int) -> str:
    return f"{n / 1024 / 1024:.2f} MB" if n >= 1024 * 1024 else f"{n / 1024:.0f} KB"


def render_box(idx: int, folder: str, info: dict) -> str:
    base = info["bytes"]["v0"]
    sizes = "".join(
        f'<li><b>{label}</b><span class="desc">{desc}</span>'
        f'<span class="kb">{fmt_bytes(info["bytes"][k])}</span>'
        f'<span class="pct">{info["bytes"][k] / base * 100:.0f}%</span></li>'
        for k, _, label, desc in VERSIONS
    )
    imgs = "".join(
        f'<img class="layer {k}" src="images/{folder}/{f}" alt="{label}" loading="lazy">'
        for k, f, label, _ in VERSIONS
    )
    g = f"m{idx}"
    w, h = info["size"]
    sw, sh = info["src_size"]
    return f"""
<section class="box">
  <header class="box-head">
    <div>
      <h2>{idx:02d}. {html.escape(info["name"])}</h2>
      <p class="meta">업로드 원본 {sw}×{sh} · {fmt_bytes(info["src_bytes"])} → 리사이즈 {w}×{h}</p>
    </div>
    <ul class="sizes">{sizes}</ul>
  </header>
  <input type="radio" name="{g}" id="{g}-q" class="mode-q" checked>
  <input type="radio" name="{g}" id="{g}-1" class="mode-1">
  <input type="radio" name="{g}" id="{g}-2" class="mode-2">
  <input type="radio" name="{g}" id="{g}-3" class="mode-3">
  <input type="checkbox" id="{g}-z" class="zoom">
  <nav class="tabs">
    <label for="{g}-q">4분할 한눈에</label>
    <label for="{g}-1">원본 ↔ 1</label>
    <label for="{g}-2">원본 ↔ 2</label>
    <label for="{g}-3">원본 ↔ 3</label>
    <label for="{g}-z" class="zoom-btn">실제 크기(100%)</label>
  </nav>
  <div class="viewport">
    <div class="stage" style="aspect-ratio:{w}/{h}; --w:{w}px">
      {imgs}
      <span class="tag tag-l">원본</span><span class="tag tag-r"></span>
      <span class="q-labels"><i>원본</i><i>1</i><i>2</i><i>3</i></span>
      <span class="handle"></span>
      <input type="range" class="slider" min="0" max="100" value="50" aria-label="비교 위치">
    </div>
  </div>
</section>"""


PAGE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>이미지 변환 비교 — 원본 / PNG / PNG 압축 / WebP</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<style>
  :root {{ --bg:#f4f4f2; --card:#fff; --ink:#17171a; --sub:#6b6b73; --line:#e3e3e0; --accent:#ff5a1f; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--ink); font-family:Pretendard,system-ui,sans-serif; }}
  .wrap {{ max-width:1320px; margin:0 auto; padding:48px 24px 96px; }}
  .page-head h1 {{ font-size:28px; margin:0 0 8px; letter-spacing:-.02em; }}
  .page-head p {{ margin:0 0 32px; color:var(--sub); line-height:1.6; }}
  .legend {{ display:flex; flex-wrap:wrap; gap:8px; margin:0 0 32px; padding:0; list-style:none; }}
  .legend li {{ background:var(--card); border:1px solid var(--line); border-radius:999px; padding:6px 14px; font-size:13px; }}
  .legend b {{ color:var(--accent); margin-right:6px; }}

  .box {{ background:var(--card); border:1px solid var(--line); border-radius:16px; padding:24px; margin-bottom:32px; }}
  .box-head {{ display:flex; justify-content:space-between; align-items:flex-start; gap:24px; flex-wrap:wrap; margin-bottom:16px; }}
  .box-head h2 {{ font-size:18px; margin:0 0 6px; word-break:break-all; }}
  .meta {{ margin:0; font-size:13px; color:var(--sub); }}

  /* 우측 상단 파일별 용량 */
  .sizes {{ list-style:none; margin:0; padding:12px 16px; background:#fafaf8; border:1px solid var(--line); border-radius:12px;
           display:grid; grid-template-columns:auto auto auto auto; column-gap:14px; row-gap:6px; font-size:13px; }}
  .sizes li {{ display:contents; }}
  .sizes b {{ color:var(--accent); }}
  .sizes .desc {{ color:var(--sub); }}
  .sizes .kb {{ font-weight:700; text-align:right; font-variant-numeric:tabular-nums; }}
  .sizes .pct {{ color:var(--sub); text-align:right; font-variant-numeric:tabular-nums; }}

  /* 탭 (라디오 버튼으로 CSS만으로 전환) */
  .box > input {{ position:absolute; opacity:0; pointer-events:none; }}
  .tabs {{ display:flex; flex-wrap:wrap; gap:6px; margin-bottom:12px; }}
  .tabs label {{ cursor:pointer; padding:8px 14px; border-radius:8px; border:1px solid var(--line); font-size:14px; user-select:none; }}
  .zoom-btn {{ margin-left:auto; }}
  .mode-q:checked ~ .tabs label[for$="-q"], .mode-1:checked ~ .tabs label[for$="-1"],
  .mode-2:checked ~ .tabs label[for$="-2"], .mode-3:checked ~ .tabs label[for$="-3"],
  .zoom:checked ~ .tabs .zoom-btn {{ background:var(--ink); color:#fff; border-color:var(--ink); }}

  /* 비교 무대 */
  .viewport {{ border-radius:10px; overflow:auto; background:#e9e9e6; max-height:85vh; }}
  .stage {{ position:relative; width:100%; --pos:50%; }}
  .zoom:checked ~ .viewport .stage {{ width:var(--w); }}
  .layer {{ position:absolute; inset:0; width:100%; height:100%; display:block; }}

  /* 4분할: 원본|1|2|3 이 세로 띠로 나란히 */
  .mode-q:checked ~ .viewport .v0 {{ clip-path:inset(0 75% 0 0); }}
  .mode-q:checked ~ .viewport .v1 {{ clip-path:inset(0 50% 0 25%); }}
  .mode-q:checked ~ .viewport .v2 {{ clip-path:inset(0 25% 0 50%); }}
  .mode-q:checked ~ .viewport .v3 {{ clip-path:inset(0 0 0 75%); }}
  .q-labels {{ position:absolute; inset:0; display:none; grid-template-columns:repeat(4,1fr); pointer-events:none; }}
  .q-labels i {{ font-style:normal; justify-self:start; align-self:start; margin:12px; }}
  .mode-q:checked ~ .viewport .q-labels {{ display:grid; }}
  /* 4분할 경계선 (흰 세로줄 3개) */
  .mode-q:checked ~ .viewport .stage::after {{ content:""; position:absolute; inset:0; pointer-events:none; z-index:1;
      background:linear-gradient(90deg, transparent calc(25% - 1px), #fff 0 calc(25% + 1px), transparent 0 calc(50% - 1px),
      #fff 0 calc(50% + 1px), transparent 0 calc(75% - 1px), #fff 0 calc(75% + 1px), transparent 0); }}

  /* 비포/애프터: 왼쪽 원본, 오른쪽 선택 버전 */
  .mode-1:checked ~ .viewport .layer:not(.v0, .v1),
  .mode-2:checked ~ .viewport .layer:not(.v0, .v2),
  .mode-3:checked ~ .viewport .layer:not(.v0, .v3) {{ display:none; }}
  .mode-1:checked ~ .viewport .v1, .mode-2:checked ~ .viewport .v2, .mode-3:checked ~ .viewport .v3
    {{ clip-path:inset(0 0 0 var(--pos)); }}
  .mode-1:checked ~ .viewport .tag-r::after {{ content:"1 · PNG 무손실"; }}
  .mode-2:checked ~ .viewport .tag-r::after {{ content:"2 · PNG 압축"; }}
  .mode-3:checked ~ .viewport .tag-r::after {{ content:"3 · WebP"; }}

  .tag, .q-labels i {{ background:rgba(23,23,26,.78); color:#fff; font-size:12px; font-weight:600; padding:5px 10px; border-radius:6px; z-index:2; }}
  .tag {{ position:absolute; top:12px; }}
  .tag-l {{ left:12px; }} .tag-r {{ right:12px; }}
  .handle {{ position:absolute; top:0; bottom:0; left:var(--pos); width:2px; margin-left:-1px; background:#fff;
            box-shadow:0 0 0 1px rgba(0,0,0,.25); pointer-events:none; z-index:2; }}
  .handle::after {{ content:"⇆"; position:absolute; top:50%; left:50%; transform:translate(-50%,-50%); width:36px; height:36px;
            border-radius:50%; background:#fff; display:grid; place-items:center; font-size:16px; box-shadow:0 2px 8px rgba(0,0,0,.25); }}
  .slider {{ position:absolute; inset:0; width:100%; height:100%; margin:0; opacity:0; cursor:ew-resize; z-index:3; }}
  .mode-q:checked ~ .viewport :is(.tag, .handle, .slider) {{ display:none; }}

  @media (max-width:720px) {{ .wrap {{ padding:24px 12px 64px; }} .box {{ padding:16px; }} .zoom-btn {{ margin-left:0; }} }}
</style>
</head>
<body>
<main class="wrap">
  <header class="page-head">
    <h1>이미지 변환 비교</h1>
    <p>업로드한 JPG를 가로 {width}px로 리사이즈한 것을 원본으로 두고, 세 가지 형식으로 변환해 비교합니다.<br>
       탭에서 <b>4분할</b>로 한 번에 보거나, <b>원본 ↔ 버전</b>을 골라 가운데 핸들을 끌어 비포/애프터로 비교하세요.</p>
    <ul class="legend">
      <li><b>원본</b>JPG q{jq} · {width}px</li><li><b>1</b>PNG 무손실</li>
      <li><b>2</b>PNG 압축 (libimagequant 256색)</li><li><b>3</b>WebP q{wq}</li>
    </ul>
  </header>
  {boxes}
</main>
<script>
  /* 비포/애프터 슬라이더: range 값(0~100)을 각 박스의 --pos(%) 로 넘겨
     CSS clip-path 와 핸들 위치를 움직인다. CSS만으로는 드래그 값을 읽을 수 없어 이 부분만 JS 사용. */
  document.querySelectorAll('.slider').forEach(function (s) {{
    s.addEventListener('input', function () {{
      s.closest('.stage').style.setProperty('--pos', s.value + '%');
    }});
  }});
</script>
</body>
</html>
"""


def main() -> None:
    sources = sorted(p for p in SRC_DIR.iterdir() if p.suffix in SRC_EXTS)
    if not sources:
        raise SystemExit(f"{SRC_DIR} 에 jpg 가 없습니다.")
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)  # 매번 새로 생성 (원본 폴더는 건드리지 않음)
    boxes = []
    for i, src in enumerate(sources, 1):
        folder = f"{i:02d}"
        info = convert_one(src, OUT_DIR / folder)
        print(f"[{folder}] {src.name}: " + ", ".join(
            f"{f} {fmt_bytes(info['bytes'][k])}" for k, f, _, _ in VERSIONS))
        boxes.append(render_box(i, folder, info))
    page = PAGE.format(width=TARGET_WIDTH, jq=JPEG_QUALITY, wq=WEBP_QUALITY, boxes="".join(boxes))
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    print(f"완료: {ROOT / 'index.html'}")


if __name__ == "__main__":
    main()
