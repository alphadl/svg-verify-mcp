"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const strings = Array.from(document.querySelectorAll("[data-zh]"), el => [el, el.textContent]);
  const url = new URL(location.href);
  const params = url.searchParams;
  let zh = params.get("lang") === "zh";
  const t = (en, cn) => zh ? cn : en;
  const num = n => Number.isInteger(n) ? n.toLocaleString(zh ? "zh-CN" : "en-US") : "—";
  const engines = ["Inkscape", "librsvg", "resvg", "Chromium"];
  const families = {plot: "Observable Plot", flag: "Flag Icons", emoji: "OpenMoji",
                    icon: "Tabler Icons", unlimited: "Unlimited-SVG"};
  const family = r => ["plot","flag","emoji","icon"].includes(r.category) ? r.category : "unlimited";
  const verdicts = () => ({ready: t("Passed","通过"), needs_review: t("Review","待复核"), failed: t("Failed","失败")});
  const references = () => ({clean: t("Clean","正常"), repaired: t("Repaired","已修复"),
    withheld: t("Withheld","未写出修复"), failed: t("Failed","失败")});
  const findings = () => ({
    page: t("Page or viewBox","画布或 viewBox"), native_text: t("Text content or order","文字内容或顺序"),
    id_order: t("Order of retained IDs","原有 ID 的顺序"), target_types: t("Wrong target type","引用目标类型错误"),
    ids: t("Missing or retagged IDs","ID 丢失或元素类型改变"), aria_targets: t("Missing ARIA targets","ARIA 目标缺失"),
    labels: t("Titles, descriptions or metadata","标题、描述或元数据"),
    attributes: t("Accessibility, language or data attributes","无障碍、语言或数据属性"),
    links: t("Reference bindings","引用关系"), text_runs: t("Text runs","文字片段"), classes: t("Classes","类名")
  });
  const signals = {
    changed: r => r.counts.some(n => n > 0),
    large: r => r.large.some(n => n > 0),
    matched: r => r.counts.every(n => n === 0),
    structural: r => r.findings.length > 0,
    invisible: r => r.findings.length > 0 && signals.matched(r),
    missing: r => r.counts.includes(null),
    input: r => r.source === "failed",
    output: r => r.output === "failed"
  };
  const controls = ["family", "signal", "links", "metric", "sort"];
  const limit = 20;
  let rows = [];
  let status = Object.hasOwn(verdicts(), params.get("status")) ? params.get("status") : "";
  let desc = params.get("order") === "desc";
  let page = Math.max(1, Number.parseInt(params.get("page"), 10) || 1);
  const opened = new Set();
  let failed = false;
  $("query").value = params.get("q") || "";

  function node(tag, text, cls) {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }

  function options(id, map) {
    const select = $(id);
    const selected = select.length ? select.value : params.get(id);
    select.replaceChildren(...Object.entries(map).map(([v,s]) => new Option(s,v)));
    if (selected !== null && Object.hasOwn(map, selected)) select.value = selected;
  }

  function overview() {
    $("bars").replaceChildren(...engines.map((engine, i) => {
      const measured = rows.filter(r => r.counts[i] !== null).length;
      const changed = rows.filter(r => r.counts[i] > 0).length;
      const bar = node("div", undefined, "bar");
      bar.setAttribute("aria-hidden", "true");
      for (const n of [measured - changed, changed, rows.length - measured]) {
        const span = node("span");
        span.style.width = n * 100 / rows.length + "%";
        bar.append(span);
      }
      const line = node("div", undefined, "engine");
      const note = t(" identical, "," 份一致，") + num(changed) + t(" changed, "," 份有变化，");
      line.title = num(measured - changed) + note + num(rows.length - measured) + t(" unavailable"," 份未测量");
      line.append(node("b", engine), bar, node("span", num(changed) + " / " + num(measured)));
      return line;
    }));
  }

  function localize() {
    document.documentElement.lang = zh ? "zh-CN" : "en";
    document.title = t("SVG Verify MCP · SVGO benchmark", "SVG Verify MCP · SVGO 优化实测");
    for (const [el, en] of strings) el.textContent = t(en, el.dataset.zh);
    document.querySelectorAll("[data-local]").forEach(a => { a.href = a.dataset.local + t("", "?lang=zh"); });
    $("language").textContent = t("中文","English");
    $("language").lang = t("zh-CN","en");
    if (failed) {
      $("loading").textContent = t("Couldn’t load all ten result files. Reload to try again.",
        "未能完整读取十份结果文件。请刷新重试。");
    }
    if (!rows.length) return;
    overview();
    const all = t("All","全部");
    $("outcomes").setAttribute("aria-label", t("v0.6 verdict", "v0.6 验收结果"));
    $("outcomes").replaceChildren(...Object.entries({"": t("All files","全部文件"), ...verdicts()}).map(([key,label]) => {
      const button = node("button");
      button.type = "button";
      button.dataset.key = key;
      button.append(node("b", num(rows.filter(r => !key || key === r.status).length)), node("span", label));
      button.onclick = () => { status = key; restart(); };
      return button;
    }));
    $("query").placeholder = t("ID or filename","ID 或文件名");
    options("family", {"": all, ...families});
    const specific = {};
    for (const [key, label] of Object.entries(findings())) {
      if (rows.some(r => r.findings.includes(key))) specific["check-" + key] = label;
    }
    options("signal", {"": all, changed: t("Any pixel change","有像素变化"),
      large: t("White RGB delta > 16","白底 RGB 差值 > 16"),
      matched: t("All four identical","四引擎像素一致"), structural: t("Structural findings","有结构差异"),
      invisible: t("Structure changed, pixels identical","结构异常但像素一致"),
      missing: t("Incomplete renders","渲染不完整"), input: t("Input failed","原图检查失败"),
      output: t("Output failed","优化后检查失败"), ...specific});
    options("links", {"": all, ...references()});
    options("metric", {counts: t("v0.6 · Exact RGBA","v0.6 · RGBA 差异"),
      large: t("v0.6 · White RGB > 16","v0.6 · 白底 RGB > 16"),
      base: t("v0.5 · Exact RGBA","v0.5 · RGBA 差异")});
    sortOptions();
    render();
  }

  function sortOptions() {
    const choices = {id: t("File ID","文件 ID"), status: t("v0.6 verdict","v0.6 验收结果"),
      findings: t("Finding count","结构问题数")};
    engines.slice(0, $("metric").value === "base" ? 2 : 4).forEach((name,i) => {
      choices["engine" + i] = name;
    });
    options("sort", choices);
  }

  function matches(r) {
    if (status && r.status !== status) return false;
    if ($("family").value && family(r) !== $("family").value) return false;
    if ($("links").value && r.links !== $("links").value) return false;
    const key = $("signal").value;
    if (key && !(key.startsWith("check-") ? r.findings.includes(key.slice(6)) : signals[key](r))) return false;
    const search = $("query").value.trim().toLowerCase();
    return (r.id + " " + r.url.split("/").pop()).toLowerCase().includes(search);
  }

  function value(r) {
    const key = $("sort").value;
    if (key === "findings") return r.findings.length;
    if (key === "status") return ["ready","needs_review","failed"].indexOf(r.status);
    if (key === "id") return r.id;
    return r[$("metric").value][Number(key.slice(6))];
  }

  function compare(a,b) {
    const v = value(a), w = value(b);
    if (v === w) return a.id.localeCompare(b.id);
    if (v === null || w === null) return v === null ? 1 : -1;
    return (v < w ? -1 : 1) * (desc ? -1 : 1);
  }

  function source(r) {
    const link = node("a", t("Source SVG ↗","原始 SVG ↗"), "link");
    try {
      const url = new URL(r.url);
      if (url.protocol === "https:" && ["github.com","raw.githubusercontent.com"].includes(url.hostname)
          && !url.username && !url.password) {
        link.href = url.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        return link;
      }
    } catch { /* No navigation for malformed source links. */ }
    return node("span", "—");
  }

  function details(r) {
    const shell = node("div", undefined, "inspection");
    const info = node("div");
    const size = r.size ? r.size.map(num).join(" × ") + " px" : "—";
    info.append(source(r), node("p", r.url.split("/").pop() + " · " + size));
    const labels = verdicts();
    info.append(node("p", t("Static SVG checks","静态 SVG 检查") + " · " +
      t("Input ","原图") + labels[r.source] + " → " + t("Output ","优化后") + labels[r.output]));
    info.append(node("p", t("Source references","原图引用检查") + " · " + references()[r.links]));
    if (r.issues?.length) info.append(node("p", r.issues.join(" · ")));
    if (r.retried?.length) info.append(node("p", t("Reran after renderer error","引擎异常后重测") + " · " + r.retried.join(", ")));
    const flags = r.findings.map(key => findings()[key] || key);
    const empty = r.status === "failed" ? t("Unavailable","未测量") : t("None","无");
    info.append(node("p", t("Structural findings","结构问题") + " · " + (flags.join(t(", ","、")) || empty)));
    const grid = node("div", undefined, "comparison");
    for (const label of [t("Pixels","像素数"), "v0.6 RGBA", t("White > 16","白底 > 16"), "v0.5 RGBA"]) {
      grid.append(node("b", label));
    }
    engines.forEach((name,i) => {
      grid.append(node("b", name), ...["counts","large","base"].map(k => node("span",num(r[k][i]))));
    });
    shell.append(info, grid);
    return shell;
  }

  function result(r, labels, index) {
    const line = node("tr", undefined, "pair");
    const th = node("th");
    th.scope = "row";
    const toggle = node("button",r.id);
    toggle.type = "button";
    const more = node("tr", undefined, "detail");
    more.id = "detail-" + index;
    toggle.setAttribute("aria-controls",more.id);
    const cell = node("td");
    cell.colSpan = labels.length;
    more.append(cell);
    function expand(show) {
      more.hidden = !show;
      toggle.setAttribute("aria-expanded", String(show));
      if (show && !cell.childElementCount) cell.append(details(r));
    }
    toggle.onclick = () => {
      expand(more.hidden);
      if (more.hidden) opened.delete(r.id);
      else opened.add(r.id);
    };
    expand(opened.has(r.id));
    th.append(toggle, node("small", families[family(r)]));
    line.append(th);
    const statusCell = node("td");
    const badge = {ready:"matched", needs_review:"withheld", failed:"blocked"}[r.status];
    statusCell.append(node("span", verdicts()[r.status], "badge " + badge));
    line.append(statusCell);
    const issues = r.status === "failed" ? null : r.findings.length;
    for (const n of [issues, ...r[$("metric").value]]) {
      line.append(node("td", num(n), n > 0 ? "changed" : n === null ? "unknown" : ""));
    }
    Array.from(line.cells).forEach((el,i) => { el.dataset.label = labels[i]; });
    return [line,more];
  }

  function render() {
    const filtered = rows.filter(matches).sort(compare);
    const count = filtered.length;
    const pages = Math.ceil(count / limit);
    page = Math.max(1, Math.min(page,pages));
    const start = (page - 1) * limit;
    const labels = [t("File / collection","文件 / 来源"), t("v0.6 verdict","v0.6 验收"), t("Findings","结构问题"),
      ...engines.slice(0, $("metric").value === "base" ? 2 : 4)];
    $("headings").replaceChildren(...labels.map(s => node("th",s)));
    $("results").replaceChildren(...filtered.slice(start,start + limit).flatMap((r,i) => result(r, labels, i)));
    $("range").textContent = (count ? num(start + 1) + "–" + num(Math.min(count, start + limit)) + " / " : "") +
      num(count) + t(" files"," 份文件");
    $("empty").hidden = count > 0;
    $("pager").hidden = pages < 2;
    $("page").textContent = num(page) + " / " + num(pages);
    $("prev").disabled = page <= 1;
    $("next").disabled = page >= pages;
    $("direction").textContent = desc ? t("↓ Descending","↓ 降序") : t("↑ Ascending","↑ 升序");
    for (const el of $("outcomes").children) el.setAttribute("aria-pressed", String(el.dataset.key === status));
    const query = {status, lang: zh ? "zh" : "", order: desc ? "desc" : "", page: page > 1 ? page : "", q: $("query").value};
    for (const key of controls) query[key] = $(key).selectedIndex > 0 ? $(key).value : "";
    for (const [key,v] of Object.entries(query)) v ? params.set(key,v) : params.delete(key);
    url.hash = location.hash;
    history.replaceState(null,"",url);
  }

  function restart() {
    page = 1;
    opened.clear();
    render();
  }
  $("language").onclick = () => {
    zh = !zh;
    if (zh) params.set("lang","zh"); else params.delete("lang");
    url.hash = location.hash;
    history.replaceState(null,"",url);
    localize();
  };
  $("query").oninput = restart;
  for (const key of controls) $(key).onchange = () => {
    if (key === "metric") sortOptions();
    if (key === "sort") desc = $("sort").value !== "id";
    restart();
  };
  $("direction").onclick = () => { desc = !desc; restart(); };
  $("reset").onclick = () => {
    status = "";
    $("query").value = "";
    for (const id of ["signal","family","links"]) $(id).value = "";
    restart();
  };
  for (const id of ["prev","next"]) $(id).onclick = () => {
    page += id === "next" ? 1 : -1;
    render();
    $("range").scrollIntoView({block:"start"});
    $("range").focus({preventScroll:true});
  };

  const vector = (v,n) => Array.isArray(v) && v.length === n &&
    v.every(x => x === null || (Number.isSafeInteger(x) && x >= 0));
  function valid(r) {
    return r && typeof r.id === "string" && typeof r.url === "string" && typeof r.category === "string" &&
      ["ready","failed"].includes(r.source) && ["ready","failed"].includes(r.output) &&
      Object.hasOwn(verdicts(),r.status) && Object.hasOwn(references(),r.links) &&
      Array.isArray(r.findings) && r.findings.every(key => typeof key === "string") &&
      vector(r.counts,4) && vector(r.large,4) && vector(r.base,2) && (r.size === null || vector(r.size,2));
  }
  async function load() {
    localize();
    try {
      const parts = await Promise.all(Array.from({length:10}, async (_,i) => {
        const response = await fetch("./part-" + i + ".json");
        if (!response.ok) throw new Error("Missing data");
        const part = await response.json();
        if (!Array.isArray(part) || part.length !== 100 || !part.every(valid)) throw new Error("Invalid data");
        return part;
      }));
      const records = parts.flat();
      if (new Set(records.map(r => r.id)).size !== records.length) throw new Error("Duplicate IDs");
      rows = records;
    } catch {
      failed = true;
      localize();
      return;
    }
    $("loading").hidden = true;
    $("explorer").hidden = false;
    localize();
  }
  load();
})();
