"""
이미지 변환 비교 페이지 빌더
사용법: D:\\모음\\원본 폴더에 jpg 를 넣고  python build.py

처리 순서 (이미지 1장당) — 먼저 가로 1900px 로 리사이즈(비율 유지)한 뒤 아래 5가지로 저장
  원본     : 0.jpg  JPG quality 100, 색 서브샘플링 없음(4:4:4) — 리사이즈 결과를 손실 거의 없이 보관
  원본92%  : 1.jpg  JPG quality 92
  webp100  : 2.webp WebP quality 100
  webp95~80: 3~6.webp WebP quality 95 / 90 / 85 / 80
  (투명 이미지는 원본 → PNG 무손실, 원본92% → PNG 압축 q92)
결과: images/NN/ 에 7개 파일, index.html 에 비교 박스 생성
"""
from pathlib import Path
import html
import re
import shutil

from PIL import Image, ImageOps
import imagequant

ROOT = Path(__file__).resolve().parent
SRC_DIR = ROOT / "원본"
OUT_DIR = ROOT / "images"
TARGET_WIDTH = 1900
SRC_EXTS = {".jpg", ".jpeg", ".png", ".webp"}  # 대소문자 무시하고 비교

# (키, 파일명, 탭 이름, 설명, 저장 형식, 저장 옵션)
VERSIONS = [
    ("v0", "0.jpg", "원본", "JPG q100", "JPEG", {"quality": 100, "subsampling": 0, "optimize": True}),
    ("v1", "1.jpg", "원본92%", "JPG q92", "JPEG", {"quality": 92, "optimize": True, "progressive": True}),
    ("v2", "2.webp", "webp100", "WebP q100", "WEBP", {"quality": 100, "method": 6}),
    ("v3", "3.webp", "webp95", "WebP q95", "WEBP", {"quality": 95, "method": 6}),
    ("v4", "4.webp", "webp90", "WebP q90", "WEBP", {"quality": 90, "method": 6}),
    ("v5", "5.webp", "webp85", "WebP q85", "WEBP", {"quality": 85, "method": 6}),
    ("v6", "6.webp", "webp80", "WebP q80", "WEBP", {"quality": 80, "method": 6}),
]

# 투명 배경 이미지는 JPG 가 투명을 담지 못하므로 앞의 두 버전만 바꾼다 (탭 이름·순서는 그대로)
#   원본    → PNG 무손실 (투명 유지)
#   원본92% → PNG 압축 — PNG 는 '품질' 값이 없어서 libimagequant(pngquant 엔진)로 색을 줄이되
#             품질 상한을 92 로 둔다 (투명 유지)
ALPHA_OVERRIDES = {
    "v0": ("0.png", "PNG 무손실 · 투명", "PNG", {"optimize": True, "compress_level": 9}),
    "v1": ("1.png", "PNG 압축 q92 · 투명", "PNG_QUANT", {"max_quality": 92}),
}


def versions_for(has_alpha: bool) -> list:
    """이미지 하나에 적용할 버전 목록 [(키, 파일명, 탭 이름, 설명, 형식, 옵션)]"""
    if not has_alpha:
        return VERSIONS
    result = []
    for k, f, label, desc, fmt, opts in VERSIONS:
        if k in ALPHA_OVERRIDES:
            f, desc, fmt, opts = ALPHA_OVERRIDES[k]
        result.append((k, f, label, desc, fmt, opts))
    return result


def has_transparency(img: Image.Image) -> bool:
    """실제로 투명한 픽셀이 하나라도 있으면 True (알파 채널만 있고 전부 불투명이면 False)"""
    if img.mode == "P" and "transparency" in img.info:
        img = img.convert("RGBA")
    return "A" in img.getbands() and img.getchannel("A").getextrema()[0] < 255


def resize_to_width(img: Image.Image, width: int) -> Image.Image:
    """가로 width 로 맞춘다(세로는 비율 유지). 이미 같으면 그대로."""
    if img.width == width:
        return img
    height = round(img.height * width / img.width)
    return img.resize((width, height), Image.LANCZOS)


def convert_one(src: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as raw:
        img = ImageOps.exif_transpose(raw)  # 회전 정보 반영
        alpha = has_transparency(img)
        img = img.convert("RGBA" if alpha else "RGB")
    src_size = (img.width, img.height)
    img = resize_to_width(img, TARGET_WIDTH)
    versions = versions_for(alpha)

    for _, fname, _, _, fmt, opts in versions:
        if fmt == "PNG_QUANT":  # 색 수를 줄인 압축 PNG (투명 유지)
            imagequant.quantize_pil_image(img, dithering_level=1.0, max_colors=256, **opts).save(
                out / fname, "PNG", optimize=True)
        else:
            img.save(out / fname, fmt, **opts)

    return {
        "name": src.name,
        "src_bytes": src.stat().st_size,
        "src_size": src_size,
        "size": (img.width, img.height),
        "alpha": alpha,
        "versions": versions,
        "bytes": {k: (out / f).stat().st_size for k, f, *_ in versions},
    }


def fmt_bytes(n: int) -> str:
    return f"{n / 1024 / 1024:.2f} MB" if n >= 1024 * 1024 else f"{n / 1024:.0f} KB"


def render_box(idx: int, folder: str, info: dict) -> str:
    base = info["bytes"]["v0"]
    sizes = "".join(
        f'<li><b>{label}</b><span class="desc">{desc}</span>'
        f'<span class="kb">{fmt_bytes(info["bytes"][k])}</span>'
        f'<span class="pct">{info["bytes"][k] / base * 100:.0f}%</span></li>'
        for k, _, label, desc, *_ in info["versions"]
    )
    imgs = "".join(
        f'<img class="layer {k}" src="images/{folder}/{f}" alt="{label}" draggable="false">'
        for k, f, label, *_ in info["versions"]
    )
    g = f"m{idx}"
    # 탭 = 라디오 버튼 (CSS만으로 전환, 원본이 기본 선택)
    radios = "".join(
        f'<input type="radio" name="{g}" id="{g}-{k}" class="pick-{k}"{" checked" if k == "v0" else ""}>'
        for k, *_ in info["versions"]
    )
    tabs = "".join(
        f'<label for="{g}-{k}">{label}</label>'
        for k, _, label, desc, *_ in info["versions"]
    )
    alpha_note = " · <b class=\"alpha-note\">투명 배경</b>" if info["alpha"] else ""
    w, h = info["size"]
    sw, sh = info["src_size"]
    return f"""
<section class="box" tabindex="0" aria-label="{idx:02d}번 이미지 비교 (좌우 방향키로 버전 전환)">
  <header class="box-head">
    <div>
      <h2>{idx:02d}. {html.escape(info["name"])}</h2>
      <p class="meta">업로드 원본 {sw}×{sh} · {fmt_bytes(info["src_bytes"])} → 리사이즈 {w}×{h}{alpha_note}</p>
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
  </div>
</section>"""


PAGE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>이미지 변환 비교 — 원본 / 원본92% / WebP 100~80</title>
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
  .alpha-note {{ color:var(--accent); }}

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
{tab_on_css},
  .zoom:checked ~ .tabs .zoom-btn {{ background:var(--ink); color:#fff; border-color:var(--ink); }}

  /* 보기 영역: 버전별 이미지를 같은 자리에 겹쳐 두고 선택한 탭의 이미지만 보이게 (전환해도 위치가 그대로라 차이 비교가 쉬움) */
  .viewport {{ border-radius:10px; overflow:auto; background:#e9e9e6; max-height:85vh; }}
  /* 체크무늬 배경: 투명한 부분이 체크무늬로 보인다 (불투명 이미지는 그대로 덮음) */
  .stage {{ position:relative; width:100%;
           background:repeating-conic-gradient(#d9d9d6 0 25%, #fff 0 50%) 0 0 / 24px 24px; }}
  .zoom:checked ~ .view-wrap .stage {{ width:var(--w); }}
  .layer {{ position:absolute; inset:0; width:100%; height:100%; display:none; -webkit-user-drag:none; user-select:none; }}
  /* 실제 크기 보기: 손 모양 커서, 드래그 중에는 잡은 손 */
  .zoom:checked ~ .view-wrap .viewport {{ cursor:grab; }}
  .zoom:checked ~ .view-wrap .viewport.dragging {{ cursor:grabbing; }}
{layer_on_css} {{ display:block; }}

  /* 현재 보고 있는 버전 표시 */
  .tag {{ position:absolute; top:12px; left:12px; background:rgba(23,23,26,.78); color:#fff; font-size:12px; font-weight:600;
         padding:5px 10px; border-radius:6px; z-index:2; }}
{tag_css}

  /* 키보드 포커스된 박스 표시 */
  .box:focus-within {{ outline:2px solid var(--accent); outline-offset:2px; }}
  .box:focus {{ outline:2px solid var(--accent); outline-offset:2px; }}

  @media (max-width:720px) {{ .wrap {{ padding:24px 12px 64px; }} .box {{ padding:16px; }} .zoom-btn {{ margin-left:0; }} }}
</style>
</head>
<body>
<main class="wrap">
  <header class="page-head">
    <h1>이미지 변환 비교</h1>
    <p>업로드한 JPG를 가로 {width}px로 리사이즈한 뒤 JPG 2종, WebP 5종(100·95·90·85·80)으로 저장해 비교합니다.<br>
       박스마다 탭을 번갈아 눌러 보세요. 같은 자리에서 이미지만 바뀌어 차이를 눈으로 비교할 수 있습니다.<br>
       박스를 클릭한 뒤 키보드 <b>← →</b> 방향키로 앞뒤 버전을 번갈아 넘길 수 있습니다.<br>
       투명 이미지는 원본·원본92%를 PNG로 두고(원본92%는 품질 92 압축 PNG), 투명한 부분은 체크무늬로 보입니다.<br>
       <b>실제 크기(100%)</b>를 켜면 이미지를 마우스로 끌어서 보고 싶은 부분으로 옮길 수 있습니다.</p>
    <ul class="legend">{legend}</ul>
  </header>
  {boxes}
</main>
<script>
  /* 키보드 ← → 로 버전 전환
     - 박스를 클릭(또는 Tab 키)하면 그 박스가 포커스되고, 방향키로 탭 순서대로 순환한다.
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

    /* 실제 크기(100%) 보기에서 마우스로 끌어 이미지 이동
       - 보기 영역(.viewport)은 스크롤 박스라, 끈 거리만큼 scrollLeft/scrollTop 을 반대로 움직인다.
       - 실제 크기가 꺼져 있으면(이미지가 박스에 꽉 맞음) 아무 것도 하지 않는다. */
    var zoom = box.querySelector('.zoom');
    var vp = box.querySelector('.viewport');
    var drag = null;
    vp.addEventListener('pointerdown', function (e) {{
      if (!zoom.checked || e.button !== 0) return;
      drag = {{ x: e.clientX, y: e.clientY, left: vp.scrollLeft, top: vp.scrollTop }};
      vp.setPointerCapture(e.pointerId); /* 박스 밖으로 나가도 계속 따라가게 */
      vp.classList.add('dragging');
      e.preventDefault();
    }});
    vp.addEventListener('pointermove', function (e) {{
      if (!drag) return;
      vp.scrollLeft = drag.left - (e.clientX - drag.x);
      vp.scrollTop = drag.top - (e.clientY - drag.y);
    }});
    function endDrag() {{ drag = null; vp.classList.remove('dragging'); }}
    vp.addEventListener('pointerup', endDrag);
    vp.addEventListener('pointercancel', endDrag);

    /* 박스 안 아무 곳(탭·이미지)을 클릭해도 박스에 포커스가 가도록 */
    box.addEventListener('mousedown', function (e) {{
      if (e.target.closest('label, .viewport')) box.focus({{ preventScroll: true }});
    }});
  }});
</script>
</body>
</html>
"""


def natural_key(p: Path) -> list:
    """파일명 숫자 순 정렬 (1, 2, ..., 10 — 문자열 정렬이면 1, 10, 2 가 됨)"""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


def version_css() -> dict:
    """VERSIONS 개수에 맞춰 탭 활성·이미지 표시·버전 표시 CSS 와 범례를 만든다"""
    keys = [(k, label, desc) for k, _, label, desc, *_ in VERSIONS]
    return {
        "tab_on_css": ",\n".join(f'  .pick-{k}:checked ~ .tabs label[for$="-{k}"]' for k, _, _ in keys),
        "layer_on_css": ",\n".join(f"  .pick-{k}:checked ~ .view-wrap .{k}" for k, _, _ in keys),
        "tag_css": "\n".join(
            f'  .pick-{k}:checked ~ .view-wrap .tag::after {{ content:"{label}"; }}' for k, label, desc in keys),
        "legend": "".join(f"<li><b>{label}</b>{desc}</li>" for _, label, desc in keys),
    }


def main() -> None:
    sources = sorted((p for p in SRC_DIR.iterdir() if p.suffix.lower() in SRC_EXTS), key=natural_key)
    if not sources:
        raise SystemExit(f"{SRC_DIR} 에 jpg 가 없습니다.")
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)  # 매번 새로 생성 (원본 폴더는 건드리지 않음)
    boxes = []
    for i, src in enumerate(sources, 1):
        folder = f"{i:02d}"
        info = convert_one(src, OUT_DIR / folder)
        print(f"[{folder}] {src.name}: " + ", ".join(
            f"{f} {fmt_bytes(info['bytes'][k])}" for k, f, *_ in info["versions"]))
        boxes.append(render_box(i, folder, info))
    page = PAGE.format(width=TARGET_WIDTH, boxes="".join(boxes), **version_css())
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    print(f"완료: {ROOT / 'index.html'}")


if __name__ == "__main__":
    main()
