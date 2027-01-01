"use strict";

(() => {
  const one = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const link = document.getElementById("language");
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

  for (const b of all("[data-asset]")) {
    b.addEventListener("click", () => {
      for (const c of all("[data-asset]")) c.setAttribute("aria-pressed", String(b === c));
      one("#repair-art").src = "./repair/" + b.dataset.asset;
    });
  }

  function translate() {
    for (const a of all("[data-repair]")) a.search = zh ? "?lang=zh" : "";
    one("#repair-art").alt = zh ? "每日订单图，关注基线和周四的柱子与数值" : "Daily orders chart. Inspect the baseline and Thursday’s bar and label.";
    one("#companion").search = zh ? "?lang=zh" : "";
    for (const a of all(".verify-series a")) a.search = zh ? "?lang=zh" : "";
    for (const a of all("[data-picker]")) a.href = zh ? "./pick/?lang=zh" : "./pick/";
    showPrice(priceCase);
    document.documentElement.lang = zh ? "zh-CN" : "en";
    document.title = zh ? "SVG Verify MCP — 原图对比、局部修复与编辑验收" :
      "SVG Verify MCP — Compare, repair and verify editable SVGs";
    link.textContent = zh ? "English" : "中文";
    link.lang = zh ? "en" : "zh-CN";
    one("nav").setAttribute("aria-label", zh ? "导航" : "Main");
    one(".controls").setAttribute("aria-label", zh ? "比较修改结果" : "Compare changes");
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
  link.addEventListener("click", () => {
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
