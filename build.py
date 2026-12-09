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
        f'<img class="layer {k}" src="images/{folder}/{f}" alt="{label}">'
        for k, f, label, _ in VERSIONS
    )
    g = f"m{idx}"
    # 탭 = 라디오 버튼 (CSS만으로 전환, 원본이 기본 선택)
    radios = "".join(
        f'<input type="radio" name="{g}" id="{g}-{k}" class="pick-{k}"{" checked" if k == "v0" else ""}>'
        for k, _, _, _ in VERSIONS
    )
    # 좌우 화살표 = 다른 버전 라디오를 가리키는 label. 버전마다 '이전/다음'용을 모두 만들어 두고
    # CSS 에서 현재 선택된 버전의 앞뒤 것만 보이게 한다 (끝에서는 처음/마지막으로 순환)
    arrows = "".join(
        f'<label for="{g}-{k}" class="arrow prev to-{k}" aria-label="이전 버전">&#8249;</label>'
        f'<label for="{g}-{k}" class="arrow next to-{k}" aria-label="다음 버전">&#8250;</label>'
        for k, _, _, _ in VERSIONS
    )
    tabs = "".join(
        f'<label for="{g}-{k}">{label if k == "v0" else label + " · " + desc}</label>'
        for k, _, label, desc in VERSIONS
    )
    w, h = info["size"]
    sw, sh = info["src_size"]
    return f"""
<section class="box" tabindex="0" aria-label="{idx:02d}번 이미지 비교 (좌우 방향키로 버전 전환)">
  <header class="box-head">
    <div>
      <h2>{idx:02d}. {html.escape(info["name"])}</h2>
      <p class="meta">업로드 원본 {sw}×{sh} · {fmt_bytes(info["src_bytes"])} → 리사이즈 {w}×{h}</p>
    </div>
    <ul class="sizes">{sizes}</ul>
  </header>
  {radios}
  <input type="checkbox" id="{g}-z" class="zoom">
  <nav class="tabs">
    {tabs}
    <label for="{g}-z" class="zoom-btn">실제 크기(100%)</label>
  </nav>
  <div class="view-wrap">
    <div class="viewport">
      <div class="stage" style="aspect-ratio:{w}/{h}; --w:{w}px">
        {imgs}
        <span class="tag"></span>
      </div>
    </div>
    {arrows}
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
  .tabs label {{ cursor:pointer; padding:8px 16px; border-radius:8px; border:1px solid var(--line); font-size:14px; user-select:none; }}
  .zoom-btn {{ margin-left:auto; }}
  .pick-v0:checked ~ .tabs label[for$="-v0"], .pick-v1:checked ~ .tabs label[for$="-v1"],
  .pick-v2:checked ~ .tabs label[for$="-v2"], .pick-v3:checked ~ .tabs label[for$="-v3"],
  .zoom:checked ~ .tabs .zoom-btn {{ background:var(--ink); color:#fff; border-color:var(--ink); }}

  /* 보기 영역: 4개 이미지를 같은 자리에 겹쳐 두고 선택한 탭의 이미지만 보이게 (전환해도 위치가 그대로라 차이 비교가 쉬움) */
  .viewport {{ border-radius:10px; overflow:auto; background:#e9e9e6; max-height:85vh; }}
  .stage {{ position:relative; width:100%; }}
  .zoom:checked ~ .view-wrap .stage {{ width:var(--w); }}
  .layer {{ position:absolute; inset:0; width:100%; height:100%; display:none; }}
  .pick-v0:checked ~ .view-wrap .v0, .pick-v1:checked ~ .view-wrap .v1,
  .pick-v2:checked ~ .view-wrap .v2, .pick-v3:checked ~ .view-wrap .v3 {{ display:block; }}

  /* 현재 보고 있는 버전 표시 */
  .tag {{ position:absolute; top:12px; left:12px; background:rgba(23,23,26,.78); color:#fff; font-size:12px; font-weight:600;
         padding:5px 10px; border-radius:6px; z-index:2; }}
  .pick-v0:checked ~ .view-wrap .tag::after {{ content:"원본 · JPG"; }}
  .pick-v1:checked ~ .view-wrap .tag::after {{ content:"1 · PNG 무손실"; }}
  .pick-v2:checked ~ .view-wrap .tag::after {{ content:"2 · PNG 압축"; }}
  .pick-v3:checked ~ .view-wrap .tag::after {{ content:"3 · WebP"; }}

  /* 키보드 포커스된 박스 표시 */
  .box:focus-within {{ outline:2px solid var(--accent); outline-offset:2px; }}
  .box:focus {{ outline:2px solid var(--accent); outline-offset:2px; }}

  /* 좌우 화살표 */
  .view-wrap {{ position:relative; }}
  .arrow {{ position:absolute; top:50%; transform:translateY(-50%); z-index:3; display:none; place-items:center;
           width:48px; height:48px; border-radius:50%; background:rgba(255,255,255,.92); color:var(--ink);
           font-size:34px; line-height:1; padding-bottom:4px; cursor:pointer; user-select:none;
           box-shadow:0 2px 10px rgba(0,0,0,.25); transition:transform .15s; }}
  .arrow:hover {{ transform:translateY(-50%) scale(1.08); }}
  .arrow.prev {{ left:16px; }} .arrow.next {{ right:16px; }}
{arrow_css}
  @media (max-width:720px) {{ .wrap {{ padding:24px 12px 64px; }} .box {{ padding:16px; }} .zoom-btn {{ margin-left:0; }} }}
</style>
</head>
<body>
<main class="wrap">
  <header class="page-head">
    <h1>이미지 변환 비교</h1>
    <p>업로드한 JPG를 가로 {width}px로 리사이즈한 것을 원본으로 두고, 세 가지 형식으로 변환해 비교합니다.<br>
       박스마다 <b>원본 · 1 · 2 · 3</b> 탭을 번갈아 눌러 보세요. 같은 자리에서 이미지만 바뀌어 차이를 눈으로 비교할 수 있습니다.<br>
       이미지 양옆 <b>‹ ›</b> 화살표나, 박스를 클릭한 뒤 키보드 <b>← →</b> 방향키로 앞뒤 버전을 번갈아 넘길 수 있습니다.</p>
    <ul class="legend">
      <li><b>원본</b>JPG q{jq} · {width}px</li><li><b>1</b>PNG 무손실</li>
      <li><b>2</b>PNG 압축 (libimagequant 256색)</li><li><b>3</b>WebP q{wq}</li>
    </ul>
  </header>
  {boxes}
</main>
<script>
  /* 키보드 ← → 로 버전 전환
     - 박스를 클릭(또는 Tab 키)하면 그 박스가 포커스되고, 방향키로 원본→1→2→3 을 순환한다.
     - CSS 만으로는 키 입력을 받을 수 없어 이 부분만 JS 사용. 실제 화면 전환은 라디오 checked 로 CSS 가 처리. */
  document.querySelectorAll('.box').forEach(function (box) {{
    var radios = box.querySelectorAll('input[type="radio"]');

    box.addEventListener('keydown', function (e) {{
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault(); /* 라디오 기본 방향키 이동·페이지 가로 스크롤과 겹치지 않게 막음 */
      var cur = Array.prototype.findIndex.call(radios, function (r) {{ return r.checked; }});
      var step = e.key === 'ArrowRight' ? 1 : -1;
      radios[(cur + step + radios.length) % radios.length].checked = true;
    }});

    /* 박스 안 아무 곳(화살표·탭 포함)을 클릭해도 박스에 포커스가 가도록 */
    box.addEventListener('mousedown', function (e) {{
      if (e.target.closest('label, .viewport')) box.focus({{ preventScroll: true }});
    }});
  }});
</script>
</body>
</html>
"""


def arrow_css() -> str:
    """선택된 버전 기준으로 이전/다음 버전을 가리키는 화살표만 보이게 하는 CSS 생성"""
    keys = [k for k, _, _, _ in VERSIONS]
    rules = []
    for i, k in enumerate(keys):
        prev_k, next_k = keys[i - 1], keys[(i + 1) % len(keys)]
        rules.append(f"  .pick-{k}:checked ~ .view-wrap .prev.to-{prev_k}, "
                     f".pick-{k}:checked ~ .view-wrap .next.to-{next_k} {{ display:grid; }}")
    return "\n".join(rules)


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
    page = PAGE.format(arrow_css=arrow_css(),width=TARGET_WIDTH, jq=JPEG_QUALITY, wq=WEBP_QUALITY, boxes="".join(boxes))
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    print(f"완료: {ROOT / 'index.html'}")


if __name__ == "__main__":
    main()
