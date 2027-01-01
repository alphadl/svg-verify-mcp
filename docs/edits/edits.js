"use strict";
const $ = id => document.getElementById(id);
const url = new URL(location.href);
let zh = url.searchParams.get("lang") === "zh";
let example = ["ticks", "flags"].includes(url.searchParams.get("case")) ? url.searchParams.get("case") : "bars";
let mode = ["fix", "before"].includes(url.searchParams.get("mode")) ? url.searchParams.get("mode") : "edit";
let rows = [];
const t = (en, cn) => zh ? cn : en;
const translated = [...document.querySelectorAll("[data-zh]")].map(el => [el, el.textContent]);
const groups = () => ({
  silent: t("Wrong pixels", "静默误改"), all: t("All files", "全部文件"),
  spill: t("Extra marks", "改色越界"), retargeted: t("Wrong tick", "写错刻度"),
  missing: t("Inner lookup failed", "内部目标失效"), root: t("Lost root ID", "根 ID 失效"),
  same: t("Same edit", "编辑一致"), mixed: t("Mixed visibility", "引擎有分歧"),
  inconclusive: t("No visible edit", "原编辑不可见")
});
const match = (r, key) => key === "all" || key === r.result ||
  (key === "silent" && ["spill", "retargeted"].includes(r.result));
function options() {
  const selected = $("result").value || "silent";
  $("result").replaceChildren(...Object.entries(groups()).map(([key, label]) =>
    new Option(label + " (" + rows.filter(r => match(r, key)).length + ")", key)));
  $("result").value = selected;
}
function table() {
  const q = $("search").value.trim().toLowerCase();
  const selected = rows.filter(r => match(r, $("result").value) &&
    [r.id, ...r.op].some(s => s.toLowerCase().includes(q)));
  $("count").textContent = selected.length + " / " + rows.length;
  const labels = groups();
  $("rows").replaceChildren(...selected.map(r => {
    const tr = document.createElement("tr");
    const link = document.createElement("a");
    link.textContent = r.id;
    link.href = "../audit/?q=" + encodeURIComponent(r.id) + (zh ? "&lang=zh" : "") + "#files";
    function cell(top, bottom) {
      const td = tr.insertCell();
      const span = document.createElement("span");
      span.textContent = bottom;
      td.append(top, span);
    }
    cell(link, labels[r.result]);
    cell(r.op[0], r.op[1] + " = " + r.op[2]);
    const p = r.pixels[$("engine").selectedIndex];
    for (const n of [p[0], p[1], p[3], p[6]]) tr.insertCell().textContent = n.toLocaleString("en-US");
    return tr;
  }));
}
function show() {
  const bars = example === "bars", ticks = example === "ticks";
  const before = mode === "before", bad = mode === "edit";
  const root = document.documentElement;
  root.lang = zh ? "zh-CN" : "en";
  root.dataset.mode = mode;
  root.dataset.case = example;
  for (const [el, en] of translated) el.textContent = t(en, el.dataset.zh);
  for (const a of document.querySelectorAll("a[data-local]")) a.search = zh ? "?lang=zh" : "";
  for (const el of document.querySelectorAll("#examples button, #states button")) {
    el.setAttribute("aria-pressed", String(el.dataset.case === example || el.dataset.mode === mode));
  }
  $("lang").textContent = t("中文", "English");
  $("search").placeholder = t("ID or selector in this filter", "在当前分组搜索 ID 或选择器");
  const data = bars ? {
    title: t("I only wanted to highlight the apples.", "我只想改苹果的颜色。"),
    deck: t("Both charts matched pixel for pixel in four renderers. Then I changed the first bar’s fill.",
            "四个渲染器都显示两张图完全一样。接着，我给第一根柱子换了颜色。"),
    source: t("1 bar", "只改 1 根"), output: t("4 bars", "4 根全改"),
    score: t("12,407 extra pixels", "多改了 12,407 个像素"),
    why: t("Four rectangles became one path. The selector still finds a single element.",
           "四个矩形合成了一条路径。选择器仍然只命中一个元素。"),
    tip: t("Set mergePaths to false in preset-default. The bars stay separate. It costs 192 bytes here. If you also need to edit width, keep the rectangles by disabling convertShapeToPath instead.",
           "在 preset-default 中关闭 mergePaths，即可保留四条独立路径。这张图只多 192 字节。还要修改宽度的话，可以改为关闭 convertShapeToPath 来保留矩形。"),
    code: 'svg.querySelector(\'[aria-label="bar"] > :first-child\')\n   .setAttribute("fill", "#e54c2c")',
    credit: "Observable Plot · fruitSales.svg · librsvg · 640 × 140"
  } : ticks ? {
    title: t("Where did the 1M tick go?", "1M 刻度去哪了？"),
    deck: t("The third label was blank. Filling it with 400k works until the empty text nodes disappear.",
            "第三个刻度原本留空。删掉空文本节点后，同样的补写操作落在了 1M 的位置。"),
    source: t("400k and 1M", "400k 和 1M 都在"), output: t("400k replaces 1M", "400k 覆盖 1M"),
    score: t("259 different pixels", "259 个像素不同"),
    why: t("Only 6 of 18 text nodes remained. The changed regions never overlap. Underlines mark the two positions.",
           "18 个文本节点仅剩 6 个。写入位置完全错开。下划线标出两处位置。"),
    tip: t("Set removeEmptyText to false to preserve the blank labels. It costs 647 bytes here. Where possible, give each tick a stable identifier that survives export.",
           "关闭 removeEmptyText，保留空刻度。这张图多 647 字节。条件允许时，可以为每个刻度添加并保留稳定的标识。"),
    code: 'const axis = svg.querySelector(\'[aria-label="x-axis tick label"]\')\naxis.querySelector("text:nth-child(3)").textContent = "400k"',
    credit: t("Observable Plot · metroInequality.svg · librsvg · axis detail", "Observable Plot · metroInequality.svg · librsvg · 横轴局部")
  } : {
    title: t("Five petals became one.", "五片花瓣只剩一片。"),
    deck: t("Each icon rendered correctly on its own. The two files shared an ID once I put them in one SVG.",
            "两张图标单独渲染都正确。放进同一张 SVG 后，两个不同的图形用了同一个 ID。"),
    source: t("5 petals", "5 片花瓣"), output: t("1 petal", "1 片花瓣"),
    score: t("24,913 different pixels", "24,913 个像素不同"),
    why: t("Both files now define #a. The right icon’s four copies point to part of the star on the left.",
           "两个文件都定义了 #a。右图四次复用花瓣的引用，指向了左图星星的一部分。"),
    tip: t("Keep the original, distinct IDs or give each file a unique prefix. In a separate test, 25 of 39 ordered pairs changed in resvg. Changing just #a and its references in the right icon made all 39 match. The flag-icons repo already ships its own configuration.",
           "保留原本互不重复的 ID，或按文件加唯一前缀。独立拼图测试中，resvg 有 25/39 组出现差异，仅重命名右图 #a 及引用后，39 组都一致。flag-icons 仓库已有自己的配置。"),
    code: t("Place mm.svg at x = 0 and hk.svg at x = 640\nin a single 1280 × 480 SVG. Keep both sets of IDs.",
            "在同一张 1280 × 480 的 SVG 中嵌入两图。\nmm.svg 放在 x = 0，hk.svg 放在 x = 640。"),
    credit: "flag-icons · mm.svg + hk.svg · resvg · 1280 × 480"
  };
  const chart = bars || ticks;
  for (const key of ["title","deck","code","tip","credit"]) $(key).textContent = data[key];
  document.title = data.title + " · SVG Verify MCP";
  $("left").textContent = t("Source SVG", "原始 SVG");
  $("right").textContent = mode === "fix" ? t("Custom preset", "调整配置后") : t("SVGO default", "SVGO 默认配置");
  $("a").src = chart ? example + (before ? "-0.png" : "-3.png") : "flags-source.png";
  $("b").src = chart ? example + (before ? "-0.png" : bad ? "-4.png" : "-3.png") :
    (bad ? "flags-default.png" : "flags-source.png");
  const start = chart ? t("Unedited", "未编辑") : t("Separate renders", "分别渲染");
  $("noteL").textContent = before ? start : data.source;
  $("noteR").textContent = before ? start : bad ? data.output : data.source;
  $("a").alt = $("left").textContent + " · " + $("noteL").textContent;
  $("b").alt = $("right").textContent + " · " + $("noteR").textContent;
  $("score").textContent = bad ? data.score : t("0 different pixels", "0 个差异像素");
  $("why").textContent = bad ? data.why : chart ?
    t("Both sides match in Inkscape, librsvg, resvg and Chromium.", "两侧在 Inkscape、librsvg、resvg 和 Chromium 中均逐像素一致。") :
    t("The two sides match in resvg.", "两侧在 resvg 中逐像素一致。");
  if (!bad) $("next").textContent = t("Replay the default →", "回放默认配置 →");
  zh ? url.searchParams.set("lang","zh") : url.searchParams.delete("lang");
  example === "bars" ? url.searchParams.delete("case") : url.searchParams.set("case",example);
  mode === "edit" ? url.searchParams.delete("mode") : url.searchParams.set("mode",mode);
  history.replaceState(null, "", url);
  const next = new URL(url);
  next.searchParams.set("mode", bad ? "fix" : "edit");
  $("next").href = next.href;
  options();
  table();
}
$("lang").onclick = () => { zh = !zh; show(); };
$("next").onclick = e => { e.preventDefault(); mode = mode === "edit" ? "fix" : "edit"; show(); };
for (const el of document.querySelectorAll("#examples button")) {
  el.onclick = () => { example = el.dataset.case; mode = "edit"; show(); };
}
for (const el of document.querySelectorAll("#states button")) {
  el.onclick = () => { mode = el.dataset.mode; show(); };
}
for (const key of ["result","engine","search"]) $(key).oninput = table;
show();
fetch("./results.json").then(r => r.json()).then(data => {
  rows = data.rows;
  options();
  table();
}).catch(() => { $("count").textContent = t("Open the raw records below.", "请查看下方原始记录。"); });
