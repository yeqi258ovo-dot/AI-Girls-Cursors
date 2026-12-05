"""Generate an offline preview from the actual Windows cursors in a release."""

import argparse
import base64
import io
import json
import struct
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parent
CHARACTERS = {"gpt": "GPT", "claude": "Claude", "deepseek": "DeepSeek", "grok": "Grok", "gemini": "Gemini"}
STATES = {
    "normal": "常规选择", "help": "帮助选择", "working": "后台运行", "busy": "忙碌等待",
    "precision": "精确定位", "text": "文本选择", "handwriting": "手写", "unavailable": "不可用",
    "resize_v": "垂直调整", "resize_h": "水平调整", "resize_d1": "沿对角线调整 ↖↘",
    "resize_d2": "沿对角线调整 ↗↙", "move": "移动", "alternate": "候选选择",
    "link": "链接选择", "location": "位置选择", "person": "人员选择",
}
SIZE = 64


def riff_chunks(data):
    offset = 0
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError("Truncated RIFF chunk header")
        tag, size = struct.unpack_from("<4sI", data, offset)
        offset += 8
        if offset + size > len(data):
            raise ValueError("Truncated RIFF chunk data")
        yield tag, data[offset:offset + size]
        offset += size + size % 2


def decode_cursor(data, size, fallback_hotspot=None):
    reserved, kind, count = struct.unpack_from("<HHH", data)
    if reserved or kind not in (1, 2) or not count:
        raise ValueError("Invalid cursor/icon header")
    for index in range(count):
        width, height, colors, _, x, y, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + index * 16)
        if (width or 256, height or 256) != (size, size):
            continue
        raw = data[offset:offset + length]
        if len(raw) != length:
            raise ValueError("Truncated icon image")
        hotspot = (x, y) if kind == 2 else fallback_hotspot
        if not hotspot or any(value < 0 or value >= size for value in hotspot):
            raise ValueError("Missing or invalid click hotspot")
        # ICO and CUR share their pixel payload; Image's ICO decoder also handles
        # original upstream palettes, PNG frames and alpha masks.
        # The ICO directory bit depth decides whether Pillow preserves the
        # 8-bit alpha channel or substitutes the one-bit transparency mask.
        bits = 32 if raw.startswith(b"\x89PNG\r\n\x1a\n") else struct.unpack_from("<H", raw, 14)[0]
        entry = struct.pack("<BBBBHHII", width, height, colors, 0, 1, bits, length, 22)
        with Image.open(io.BytesIO(struct.pack("<HHH", 0, 1, 1) + entry + raw)) as icon:
            image = icon.convert("RGBA")
        if image.size != (size, size):
            raise ValueError("Cursor pixels differ from the directory dimensions")
        return image, hotspot
    raise ValueError(f"Missing {size}px cursor image")


def read_animation(directory, state, size):
    try:
        data = (directory / f"{state}.ani").read_bytes()
        signature, length, format_id = struct.unpack_from("<4sI4s", data)
        if (signature, length, format_id) != (b"RIFF", len(data) - 8, b"ACON"):
            raise ValueError("Invalid animated cursor header")
        entries = list(riff_chunks(data[12:]))
        chunks = dict(entries)
        _, count, steps, _, _, _, _, default_rate, _ = struct.unpack_from("<9I", chunks[b"anih"])
        icons = [block for key, group in entries if key == b"LIST" and group[:4] == b"fram"
                 for tag, block in riff_chunks(group[4:]) if tag == b"icon"]
        if len(icons) != count or not count or not steps:
            raise ValueError("Animated cursor frame count mismatch")
        static = directory / f"{state}.cur"
        fallback = decode_cursor(static.read_bytes(), size)[1] if static.is_file() else None
        order = list(struct.unpack(f"<{steps}I", chunks[b"seq "])) if b"seq " in chunks else list(range(steps))
        rates = list(struct.unpack(f"<{steps}I", chunks[b"rate"])) if b"rate" in chunks else [default_rate] * steps
        if any(index >= count for index in order) or any(rate <= 0 for rate in rates):
            raise ValueError("Animated cursor has an invalid sequence or rate")
        return [decode_cursor(icon, size, fallback) for icon in icons], order, rates
    except (KeyError, struct.error, ValueError) as error:
        raise ValueError(f"{directory / state}: {error}") from error


def make_atlas(directory, size):
    frames_by_state = [read_animation(directory, state, size) for state in STATES]
    columns = max(len(frames) for frames, _, _ in frames_by_state)
    sheet = Image.new("RGBA", (size * columns, size * len(STATES)))
    animations = []
    for row, (frames, order, rates) in enumerate(frames_by_state):
        for column, (frame, _) in enumerate(frames):
            sheet.paste(frame, (column * size, row * size))
        animations.append({"order": order, "rates": rates, "hotspots": [hotspot for _, hotspot in frames]})
    image = io.BytesIO()
    sheet.save(image, "PNG", optimize=True)
    return {"image": base64.b64encode(image.getvalue()).decode("ascii"), "animations": animations}


HTML = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI 角色光标 · 离线预览</title>
<style>
:root { color-scheme:light; --page:#f5f4f0; --card:#fffefa; --stage:#f1efea; --ink:#282a2b; --muted:#616460; --line:#d8d8d0; --sel:#303c3a; --sel-ink:#fff; }
:root[data-tone=dark] { color-scheme:dark; --page:#202322; --card:#292d2c; --stage:#181c1b; --ink:#f1f3ed; --muted:#b7bfb9; --line:#49504c; --sel:#d8e5dd; --sel-ink:#1b2520; }
* { box-sizing:border-box; }
body { margin:0; background:var(--page); color:var(--ink); font:15px/1.5 system-ui,"Microsoft YaHei",sans-serif; }
main { max-width:1584px; padding:clamp(16px,3vw,48px); margin:auto; }
h1 { font-size:clamp(28px,4vw,44px); font-weight:650; line-height:1.2; letter-spacing:-.035em; margin:0 0 8px; }
p { margin:0; color:var(--muted); }
.bar { display:flex; flex-wrap:wrap; align-items:center; gap:12px 28px; margin:24px 0; }
fieldset { display:flex; align-items:center; gap:3px; border:0; margin:0; padding:0; }
legend { float:left; margin-right:10px; padding:0; color:var(--muted); }
button { appearance:none; font:inherit; font-size:14px; line-height:1.3; color:var(--ink); background:var(--card); border:1px solid var(--line); border-radius:6px; padding:6px 12px; cursor:pointer; }
button[aria-pressed=true] { background:var(--sel); color:var(--sel-ink); border-color:var(--sel); }
button:focus-visible { outline:3px solid #5287cb; outline-offset:2px; }
#cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr)); gap:16px; }
article { border:1px solid var(--line); border-radius:12px; background:var(--card); min-width:0; overflow:hidden; }
h2 { margin:0; padding:15px 18px 12px; font-size:20px; line-height:1.3; letter-spacing:-.025em; }
.stage { display:grid; grid-template-columns:minmax(64px, 1fr) minmax(192px, 2fr); text-align:center; align-items:center; min-width:0; background:var(--stage); border-top:1px solid var(--line); padding:12px 4px; }
.stage.sampling, .stage.sampling * { cursor:none; }
.view { display:grid; justify-items:center; grid-template-rows:196px auto; align-items:center; gap:8px; margin:0; }
figcaption { color:var(--muted); font-size:11px; }
canvas { display:block; image-rendering:pixelated; }
#hover-cursor { position:fixed; left:0; top:0; width:64px; height:64px; pointer-events:none; z-index:10; }
#hover-cursor[hidden] { display:none; }
select { margin-left:8px; padding:6px; color:var(--ink); background:var(--card); border:1px solid var(--line); border-radius:6px; font:inherit; }
select:focus-visible { outline:3px solid #5287cb; outline-offset:2px; }
#error { margin-block:12px; }
</style>
<main>
<h1>AI 角色光标</h1>
<p>将鼠标移入角色卡片可试用当前光标。要应用到 Windows，请打开同目录的 <bdi>AICharacterCursors.exe</bdi>。</p>
<div class="bar">
  <label for="state">指针状态<select id="state"></select></label>
  <fieldset id="tones"><legend>背景</legend><button data-tone="light">浅色</button><button data-tone="dark">深色</button></fieldset>
</div>
<noscript>请启用浏览器 JavaScript 来播放本地光标动画。</noscript><p id="error" role="alert" hidden></p>
<div id="cards"></div>
</main>
<canvas id="hover-cursor" width="64" height="64" aria-hidden="true" hidden></canvas>
<script id="cursor-data" type="application/json">__DATA__</script>
<script>
"use strict";
const {characters:library,states}=JSON.parse(document.getElementById("cursor-data").textContent);
const cards=document.getElementById("cards");
const picker=document.getElementById("state");
const hover=document.getElementById("hover-cursor");
const hoverContext=hover.getContext("2d");
const tiles=[];
const size=64;
let timer=0, epoch=0;
let activeTile=null, mouseX=0, mouseY=0;
function element(tag, parent, text) {
  const child=document.createElement(tag);
  if (text) child.textContent=text;
  parent.appendChild(child);
  return child;
}
for (const [value,label] of Object.entries(states)) picker.add(new Option(label,value));

function hideHover() {
  if (activeTile) activeTile.stage.classList.remove("sampling");
  activeTile=null;
  hover.hidden=true;
}
function paintHover() {
  if (!activeTile || activeTile.frame<0) return;
  const [x,y]=activeTile.animation.hotspots[activeTile.frame];
  hover.style.transform="translate("+Math.round(mouseX-x)+"px,"+Math.round(mouseY-y)+"px)";
  hoverContext.clearRect(0,0,size,size);
  hoverContext.drawImage(activeTile.canvases[0],0,0);
  hover.hidden=false;
}
for (const [id,role] of Object.entries(library)) {
  const card=element("article",cards);
  element("h2",card,role.name);
  const stage=element("div",card);
  stage.className="stage";
  const canvases=[1,3].map(scale=>{
      const figure=element("figure",stage);
      figure.className="view";
      const canvas=element("canvas",figure);
      canvas.width=canvas.height=size;
      canvas.style.width=canvas.style.height=(size*scale)+"px";
      canvas.setAttribute("aria-label",role.name+"，"+scale+" 倍");
      element("figcaption",figure,scale===1?"原尺寸 · 64 px":"放大 3 倍");
      return canvas;
  });
  const tile={id,stage,canvases,frame:-1};
  tiles.push(tile);
  stage.addEventListener("pointermove",event=>{
    if (event.pointerType!=="mouse" || tile.frame<0) return;
    activeTile=tile;
    mouseX=event.clientX;
    mouseY=event.clientY;
    stage.classList.add("sampling");
    paintHover();
  });
  stage.addEventListener("pointerleave",hideHover);
  stage.addEventListener("pointercancel",hideHover);
}
function loadAtlas(id) {
  const image=new Image();
  image.src="data:image/png;base64,"+library[id].image;
  return image.decode().then(()=>[id,image]);
}
function paint() {
  clearTimeout(timer);
  if (document.hidden) return;
  const elapsed=(performance.now()-epoch)*60/1000;
  let next=Infinity;
  for (const tile of tiles) {
    if (!tile.image) continue;
    const animation=tile.animation;
    let inside=elapsed%tile.period;
    let step=0;
    while (step<animation.rates.length-1 && inside>=animation.rates[step]) {
      inside-=animation.rates[step++];
    }
    next=Math.min(next,animation.rates[step]-inside);
    const frame=animation.order[step];
    if (frame===tile.frame) continue;
    tile.frame=frame;
    for (const canvas of tile.canvases) {
      const ctx=canvas.getContext("2d");
      ctx.clearRect(0,0,size,size);
      ctx.drawImage(tile.image,frame*size,tile.row*size,size,size,0,0,size,size);
    }
    if (activeTile===tile) paintHover();
  }
  if (Number.isFinite(next)) timer=setTimeout(paint,Math.max(1,Math.ceil(next*1000/60)));
}
function changeState() {
  hideHover();
  const row=picker.selectedIndex;
  for (const tile of tiles) {
    tile.row=row;
    tile.frame=-1;
    tile.animation=library[tile.id].animations[row];
    tile.period=tile.animation.rates.reduce((a,b)=>a+b,0);
  }
  epoch=performance.now();
  paint();
}
async function start() {
  try {
    const images=Object.fromEntries(await Promise.all(Object.keys(library).map(loadAtlas)));
    for (const tile of tiles) {
      tile.image=images[tile.id];
    }
    changeState();
  } catch {
    const message=document.getElementById("error");
    message.hidden=false;
    message.textContent="光标预览图片读取失败，请重新生成预览。";
  }
}
function setTone(value) {
  document.documentElement.dataset.tone=value;
  document.querySelectorAll("button[data-tone]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.tone===value)));
}
document.querySelectorAll("button[data-tone]").forEach(b=>b.addEventListener("click",()=>setTone(b.dataset.tone)));
picker.addEventListener("change",changeState);
window.addEventListener("blur",hideHover);
window.addEventListener("scroll",hideHover,{passive:true});
document.addEventListener("visibilitychange",paint);
setTone(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");
start();
</script></html>
"""


def generate(cursors, output):
    library = {}
    for role, name in CHARACTERS.items():
        library[role] = {"name": name, **make_atlas(cursors / role / str(SIZE), SIZE)}
    payload = json.dumps({"characters": library, "states": STATES}, ensure_ascii=False, separators=(",", ":"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(HTML.replace("__DATA__", payload), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cursors", type=Path, default=ROOT / "output" / "cursors")
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "预览.html")
    args = parser.parse_args()
    generate(args.cursors, args.output)
    print(args.output)
