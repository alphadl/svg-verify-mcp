"use strict";

(() => {
  const one = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const language = document.getElementById("language");
  const translations = all("[data-zh]").map(el => [el, el.textContent]);
  const demo = one(".experiment");
  const diff = one("#show-diff");
  const original = one("#bolt");
  const paint = node => node.querySelector('path[fill="#ad7d44"]');
  const sharedFill = paint(original);
  const isolated = original.cloneNode(true);
  isolated.id = "isolatedBolt";
  paint(isolated).setAttribute("fill", "#0568ff");
  original.parentNode.appendChild(isolated);

  const url = new URL(location.href);
  let zh = url.searchParams.get("lang") === "zh";
  let state = "shared";
  // These numbers are measured on examples/bolts.svg at 480 × 360.
  // The interactive drawing illustrates the stored run without launching a renderer.
  const captions = {
    original: [
      ["21 bolts share one definition", "The spare on the right is linked to the same shape."],
      ["21 颗螺栓共享一个定义", "右下方的备用螺栓也引用了相同的图形。"],
    ],
    shared: [
      ["20 other bolts changed", "363 pixels changed inside the target and 7,313 outside."],
      ["误改了另外 20 颗螺栓", "目标框内变化 363 个像素，框外变化 7,313 个像素。"],
    ],
    isolated: [
      ["Only the target changed", "363 pixels changed inside the target and 0 outside."],
      ["只有目标螺栓发生了变化", "目标框内变化 363 个像素，框外变化 0 个像素。"],
    ],
  };

  function display(mode) {
    state = mode;
    demo.dataset.state = mode;
    diff.disabled = mode === "original";
    if (diff.disabled) {
      diff.setAttribute("aria-pressed", "false");
      demo.classList.remove("diff");
    }
    sharedFill.setAttribute("fill", mode === "shared" ? "#0568ff" : "#ad7d44");
    one("#target").setAttributeNS("http://www.w3.org/1999/xlink", "xlink:href",
      mode === "isolated" ? "#isolatedBolt" : "#bolt");
    for (const button of all(".controls button")) {
      button.setAttribute("aria-pressed", String(mode === button.dataset.state));
    }
    const [heading, message] = captions[mode][Number(zh)];
    const verdict = one("#edit-verdict");
    verdict.hidden = mode === "original";
    const status = mode === "isolated" ? "ready" : "failed";
    verdict.className = "status-code " + status;
    verdict.textContent = mode === "original" ? "" : status;
    one("#result").textContent = heading;
    one("#explanation").textContent = message;
  }

  let priceCase = "clipped";
  function showPrice(key) {
    priceCase = key;
    const proof = window.SVG_PROOFS?.[key];
    if (!proof) return;
    for (const button of all("[data-case]")) {
      button.setAttribute("aria-pressed", String(key === button.dataset.case));
    }
    const labels = {
      clear: ["Passed · The last digit changes", "通过 · 末位可再次修改"],
      clipped: ["Blocked · The last digit is invisible", "已拦截 · 末位被裁切"],
      covered: ["Blocked · The middle is obscured", "已拦截 · 中间数字被遮住"]
    };
    const status = one("#proof-status");
    status.textContent = labels[key][Number(zh)];
    status.classList.toggle("ok", proof.status === "ready");
    const preview = one("#proof-image");
    preview.src = proof.preview;
    preview.alt = "Inkscape · " + status.textContent;
    const stats = proof.engines.inkscape;
    const missing = stats.visibility.missing_pixels;
    one("#proof-readout").textContent = zh
      ? `Inkscape 实测缺失 ${missing} 个文字像素。二次编辑使框内 ${stats.reedit_inside} 个像素发生变化。librsvg 复核结论相同。`
      : `Inkscape found ${missing} missing ink pixels. The second edit changed ${stats.reedit_inside} pixels inside the box. Both engines agree on the verdict.`;
  }
  for (const button of all("[data-case]")) {
    button.addEventListener("click", () => showPrice(button.dataset.case));
  }

  // Preview the same three files used by the command line example.
  const maps = {
    "map.svg": [
      ["Before", "The curve is missing. Two labels and the green marker are out of place."],
      ["修复前", "两站之间缺少一条曲线，两行文字和绿色标记的位置也有偏差。"]
    ],
    "map-fixed.svg": [
      ["4 edits", "The curve is back. Both labels line up and the green marker moved 41 px left."],
      ["4 处修改", "补回一条曲线，对齐两行文字，将绿色标记左移 41 像素。"]
    ],
    "map.png": [
      ["PNG", "The reference guides the repair. The saved SVG keeps its own paths and text."],
      ["PNG 原图", "参考图用来定位差异。修复后的 SVG 仍保留独立路径和可编辑的文字。"]
    ]
  };
  let currentMap = one("[data-asset][aria-pressed=true]").dataset.asset;
  function showMap(asset) {
    currentMap = asset;
    const [title, description] = maps[asset][Number(zh)];
    for (const button of all("[data-asset]")) {
      button.setAttribute("aria-pressed", String(button.dataset.asset === asset));
    }
    const image = one("#repair-art");
    const src = "./repair/" + asset;
    if (image.getAttribute("src") !== src) image.src = src;
    image.alt = (zh ? "路线图 · " : "Route map · ") + title + ". " + description;
    one("[data-map-count]").textContent = title;
    one("[data-map-caption]").textContent = description;
  }
  for (const button of all("[data-asset]")) {
    button.addEventListener("click", () => showMap(button.dataset.asset));
  }

  const barStates = {
    before: ["0", "0",
      "The two charts matched pixel for pixel in all four renderers.",
      "四个渲染器中，两张图都逐像素一致。"],
    edit: ["3", "4",
      "SVGO merged four bars into one path. Changing the fill for apples recolored them all.",
      "SVGO 把四根柱子合成了一条路径。只想给苹果换色，四根柱子却一起变了。"],
    fix: ["3", "3",
      "Disabling mergePaths kept the bars separate. Only apples changed, for 192 extra bytes.",
      "关闭 mergePaths 后四根柱子保持独立，只有苹果变色。文件多了 192 字节。"]
  };
  let currentChart = "edit";
  function showChart(mode) {
    currentChart = mode;
    const record = barStates[mode];
    for (const button of all("[data-chart]")) {
      button.setAttribute("aria-pressed", String(button.dataset.chart === mode));
    }
    const alt = {
      "0": ["Four black bars.", "四根黑色柱子。"],
      "3": ["Only apples are orange.", "只有苹果一栏是橙色。"],
      "4": ["All four bars are orange.", "四根柱子都变成了橙色。"]
    };
    [one("#bar-source"), one("#bar-export")].forEach((image, side) => {
      const key = record[side];
      const src = "./edits/bars-" + key + ".png";
      if (image.getAttribute("src") !== src) image.src = src;
      image.alt = alt[key][Number(zh)];
    });
    one("#bar-label").textContent = mode === "fix"
      ? (zh ? "关闭 mergePaths" : "SVGO without mergePaths")
      : (zh ? "SVGO 默认配置" : "SVGO default");
    one("#bar-result").textContent = record[2 + Number(zh)];
  }
  for (const button of all("[data-chart]")) {
    button.addEventListener("click", () => showChart(button.dataset.chart));
  }

  // Keep bookmarks to individual examples and older studies usable.
  const panels = all(".case-panel");
  const links = all(".example-list a");
  function showExample(panel) {
    for (const item of panels) item.hidden = item !== panel;
    for (const link of links) {
      if (link.hash === "#" + panel.id) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
  }
  function revealSection() {
    const target = document.getElementById(location.hash.slice(1));
    if (!target) return;
    for (let ancestor = target; ancestor; ancestor = ancestor.parentElement) {
      if (ancestor.tagName === "DETAILS") ancestor.open = true;
    }
    if (panels.includes(target)) {
      showExample(target);
      one("#examples").scrollIntoView({block: "start"});
    } else {
      target.scrollIntoView();
    }
  }
  showExample(panels[0]);
  window.addEventListener("hashchange", revealSection);
  for (const link of all('a[href^="#"]')) {
    link.addEventListener("click", event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (location.hash === link.hash) {
        event.preventDefault();
        revealSection();
      }
    });
  }

  function translate() {
    for (const anchor of all("[data-local], #companion, .verify-series a")) {
      const next = new URL(anchor.href);
      if (zh) next.searchParams.set("lang", "zh");
      else next.searchParams.delete("lang");
      anchor.href = next.href;
    }
    for (const el of all("[data-label-zh]")) {
      if (!el.dataset.labelEn) el.dataset.labelEn = el.getAttribute("aria-label");
      el.setAttribute("aria-label", zh ? el.dataset.labelZh : el.dataset.labelEn);
    }
    showMap(currentMap);
    showChart(currentChart);
    showPrice(priceCase);
    document.documentElement.lang = zh ? "zh-CN" : "en";
    document.title = zh ? "SVG Verify MCP — 原图对比、局部修复与编辑验收" :
      "SVG Verify MCP — Compare, repair and verify editable SVGs";
    language.textContent = zh ? "English" : "中文";
    language.lang = zh ? "en" : "zh-CN";
    for (const [element, english] of translations) {
      element.textContent = zh ? element.dataset.zh : english;
    }
    const run = window.SVG_RESULTS;
    if (run && Number.isInteger(run.probes_run)) {
      one("#coverage").textContent = zh
        ? `在 ${run.total} 份文件中，${run.probes_run} 份执行了指定编辑，${run.controls_run} 份执行了误改对照实验。仅在框内改动的对照有 ${run.positive_ready} 份通过。指定编辑有 12 份未通过，7 份需要复核。4 份输入未通过静态检查，1 份没有合适的局部目标。`
        : `Of ${run.total} files, ${run.probes_run} had an edit test and ${run.controls_run} had a control. The inside-only edit passed in ${run.positive_ready} controls. Of the selected edits, 12 failed and 7 needed review. Four files failed static checks and one had no eligible bounded target.`;
    }
    display(state);
  }

  for (const button of all(".controls button")) {
    button.addEventListener("click", () => display(button.dataset.state));
  }
  diff.addEventListener("click", () => {
    if (state === "original") return;
    const visible = demo.classList.toggle("diff");
    diff.setAttribute("aria-pressed", String(visible));
  });
  language.addEventListener("click", () => {
    zh = !zh;
    translate();
    const next = new URL(location.href);
    if (zh) next.searchParams.set("lang", "zh");
    else next.searchParams.delete("lang");
    if (next.protocol.startsWith("http")) history.replaceState(null, "", next);
  });
  translate();

  const stats = window.SVG_RESULTS;
  if (stats) {
    for (const key of ["probe_ready", "controls_detected", "export_ready"]) {
      const denominator = key === "controls_detected" ? stats.controls_run : stats.total;
      if (!Number.isInteger(stats[key]) || !Number.isInteger(denominator) || !denominator) continue;
      const small = document.createElement("small");
      small.textContent = " / " + denominator;
      one("#" + key).replaceChildren(String(stats[key]), small);
    }
    for (const item of stats.sources) {
      const li = document.createElement("li");
      const count = document.createElement("b");
      count.textContent = item.count;
      li.append(item.name + " × ", count);
      one("#source-list").appendChild(li);
    }
  }

  // On a fresh URL the browser may scroll to the panel after defer scripts run.
  revealSection();
  if (panels.some(panel => location.hash === "#" + panel.id)) {
    window.addEventListener("load", () => requestAnimationFrame(revealSection), {once: true});
  }

  for (const button of all(".command button")) {
    let reset;
    button.addEventListener("click", async () => {
      const code = button.closest(".command").querySelector("code");
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = zh ? "已复制" : "Copied";
      } catch {
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(code);
        selection.removeAllRanges();
        selection.addRange(range);
        button.textContent = zh ? "已选中" : "Selected";
      }
      clearTimeout(reset);
      reset = setTimeout(() => { button.textContent = zh ? "复制" : "Copy"; }, 1800);
    });
  }
})();
