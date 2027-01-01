"use strict";
(() => {
  const byId = id => document.getElementById(id);
  const all = selector => [...document.querySelectorAll(selector)];
  const tr = all("[data-zh]").map(node => [node, node.textContent]);
  const base = new URL(location.href);
  let zh = base.searchParams.get("lang") === "zh";
  const t = (en, cn) => zh ? cn : en;
  let view = "before";
  let zoom = "all";
  const files = {before:"./repair.svg", after:"./candidate.svg", reference:"./reference.png"};
  const data = window.REPAIR_RESULTS || {};
  const rows = Array.isArray(data.rows) ? data.rows : [];
  const summary = data.summary || {};
  const num = n => Number.isFinite(n) ? n.toLocaleString(zh ? "zh-CN" : "en-US") : "—";
  const metric = n => Number.isFinite(n) ? n.toFixed(4) : "—";
  const node = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  };

  function sample() {
    const img = byId("sample");
    const description = {
      reference:t("The reference shows April in blue, with June’s marker centered over its bar.",
                  "原图中四月的柱子是蓝色，六月的短横线与柱子居中对齐。"),
      before:t("April is orange. June’s marker is 6 px too far right.",
               "四月的柱子成了橙色，六月的短横线向右偏了 6 个像素。"),
      after:t("The repair changes one fill and moves one marker 6 px left. Both shapes remain editable.",
              "修复只改了一处填充色，并把一条短横线向左平移 6 个像素。两个图形仍可单独编辑。")
    };
    if (img.getAttribute("src") !== files[view]) img.src = files[view];
    img.alt = description[view];
    img.parentElement.dataset.focus = zoom;
    byId("caption").textContent = description[view];
    byId("views").setAttribute("aria-label",t("Views","切换视图"));
    byId("zooms").setAttribute("aria-label",t("Inspect a detail","放大细节"));
    for (const b of all("[data-view]")) b.setAttribute("aria-pressed",String(view === b.dataset.view));
    for (const b of all("[data-zoom]")) b.setAttribute("aria-pressed",String(zoom === b.dataset.zoom));
  }
  for (const b of all("[data-view]")) b.onclick = () => { view = b.dataset.view; sample(); };
  for (const b of all("[data-zoom]")) b.onclick = () => { zoom = b.dataset.zoom; sample(); };

  const categoryName = name => {
    const translations = {
      nature:"自然", scenes:"场景", people:"人物", calligraphy:"书法",
      science:"科学", architecture:"建筑", charts:"图表", cad:"CAD"
    };
    const key = String(name || "").toLowerCase();
    if (zh && translations[key]) return translations[key];
    if (key === "cad") return "CAD";
    return key.charAt(0).toUpperCase() + key.slice(1);
  };
  const outcomeName = key => ({
    improved:t("Improved","已改善"), matched:t("Matched","已一致"),
    withheld:t("Review","待复核"), blocked:t("Blocked","已拦截"), measured:t("Measured","已测量")
  })[key];
  function outcome(row) {
    if (["improved","matched","blocked","withheld","measured"].includes(row.outcome)) return row.outcome;
    if (row.status === "failed") return "blocked";
    return row.status === "ready" ? "measured" : "withheld";
  }
  function options(el, values) {
    const old = el.value;
    el.replaceChildren();
    for (const [value, caption] of values) el.add(new Option(caption, value));
    if (values.some(pair => pair[0] === old)) el.value = old;
  }
  function gain(engine) {
    const before = engine?.before?.abs_error;
    const after = engine?.after?.abs_error;
    if (!(before > 0) || !Number.isFinite(after)) return null;
    return 100*(before-after)/before;
  }
  function measurement(engine) {
    const cell = node("td");
    const change = gain(engine);
    cell.append(node("span",metric(engine?.before?.mae) + " → " + metric(engine?.after?.mae)));
    if (change !== null) {
      const value = Math.abs(change);
      cell.append(node("small",(change<0 ? "↑ " : "↓ ") +
        (value > 0 && value < .01 ? "<0.01" : value.toFixed(2)) + "%"));
    }
    return cell;
  }
  function asset(title, href) {
    if (typeof href !== "string") return null;
    try {
      const url = new URL(href);
      if (url.protocol !== "https:" || url.username || url.password ||
          !["raw.githubusercontent.com","github.com"].includes(url.hostname)) return null;
      const link = node("a", title+" ↗");
      link.href = url.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      return link;
    } catch { return null; }
  }
  function details(row, key) {
    const tr = node("tr",undefined,"detail");
    tr.id = key;
    const td = node("td");
    td.colSpan = 6;
    const links = node("div",undefined,"sources");
    links.append(node("b",categoryName(row.category)));
    for (const item of [asset(t("Source image","参考原图"),row.reference),
                        asset(t("Input SVG","原始 SVG"),row.svg)]) {
      if (item) links.append(item);
    }
    const direct = new URL(location.href);
    direct.searchParams.set("sample", row.id);
    direct.hash = "files";
    const permalink = node("a", t("Link to this pair", "本组链接"));
    permalink.href = direct.href;
    links.append(permalink);
    td.append(links);
    if (row.chart) {
      td.append(node("b",t("Chart checks · internal consistency only","图表检查 · 只检查内部一致性")));
      for (const check of row.chart) {
        td.append(node("p", (check.status === "pass" ? "✓ " : "⚠ ") + check.code + " · " + check.message));
      }
    }
    for (const [id, label] of [["inkscape","Inkscape"],["librsvg","librsvg"]]) {
      const e = row.engines?.[id];
      if (!e?.before) continue;
      const paired = row.paired?.[id];
      if (paired) {
        const result = {win:t("lower","降低"), tie:t("unchanged","持平"), loss:t("higher","升高")};
        td.append(node("strong", label + " · v0.4 → v0.5 · " + num(paired.baseline) + " → " +
          num(paired.candidate) + t(" RGB error · "," RGB 误差 · ") + result[paired.result]));
      }
      const local = num(e.before.abs_error) + " → " + num(e.after?.abs_error);
      td.append(node("p",label + t(" · RGB error sum "," · RGB 绝对误差总和 ") + local
                     + t(" · Outside "," · 框外变化 ") + num(e.outside) + " px"));
      if (e.after && Number.isFinite(e.after.edge_mae)) {
        td.append(node("p", label + t(" · Edge MAE ", " · 边缘误差 ")
          + metric(e.before.edge_mae) + " → " + metric(e.after.edge_mae)
          + t(" · Pixels above 16 levels ", " · 误差超过 16 的像素 ")
          + num(e.before.significant_pixels) + " → " + num(e.after.significant_pixels)));
        if (e.after.edge_mae > e.before.edge_mae || e.after.significant_pixels > e.before.significant_pixels) {
          td.append(node("strong", t("Review details. RGB error fell, but a secondary metric increased.",
            "请复核细节。整体 RGB 误差下降，但有辅助指标变差。")));
        }
      }
    }
    if (row.second_edit) {
      td.append(node("p", t(
        "On a disposable copy, both engines detected a second edit in every repair box. Expand below for changed pixel counts.",
        "两个渲染器都在临时副本的每个修复框内检测到了二次编辑。展开下方列表可查看变化像素数。"
      )));
    }
    if (Array.isArray(row.patches) && row.patches.length) {
      const list = node("details");
      list.append(node("summary", t("Native edits and new paths","原生对象修改与新增路径")));
      for (const [i, edit] of row.patches.entries()) {
        const entry = node("p");
        entry.append(node("code", "#" + edit.index + " · " + edit.kind + " · " + edit.attr + " · " +
          (edit.old ?? "—") + " → " + (edit.attr === "insert" ? JSON.stringify(edit.value) : edit.value) + " · [" + edit.box.join(", ") + "]"));
        if (edit.match) {
          const m = edit.match;
          entry.append(node("small",t(" · SVG role "," · SVG 角色 ") + m.role +
            t(" · appearance "," · 外观 ") + metric(m.appearance) +
            t(" · edge agreement "," · 边缘一致性 ") + metric(m.boundary)));
        }
        if (edit.layout) entry.append(node("small",t(" · Row "," · 行 ") + edit.layout.line + "/" + edit.layout.lines));
        if (edit.appearance) entry.append(node("small", t(" · Paint probe support "," · 改色探测支持像素 ") + num(edit.appearance.pixels)));
        if (row.second_edit) {
          entry.append(node("small", t(" · Second edit, Inkscape / librsvg · ", " · 二次编辑，Inkscape / librsvg · ")
            + num(row.second_edit.inkscape[i]) + " / " + num(row.second_edit.librsvg[i]) + " px"));
        }
        list.append(entry);
      }
      td.append(list);
    }
    if (Array.isArray(row.reasons) && row.reasons.length) {
      td.append(node("p",t("Recorded findings","原始检查记录")));
      for (const reason of row.reasons) td.append(node("p",reason));
    }
    tr.append(td);
    return tr;
  }

  const expanded = new Set();
  function display() {
    const q = byId("search").value.toLowerCase().trim();
    const cat = byId("category").value;
    const verdict = byId("outcome").value;
    const order = byId("order").value;
    const selected = rows.filter(row =>
      (!cat || cat === row.category) && (!verdict || verdict === outcome(row)) &&
      (!q || [row.id,row.category,categoryName(row.category),row.outcome,outcomeName(outcome(row)),
              ...(row.reasons || [])].join(" ").toLowerCase().includes(q)));
    if (order === "gain") selected.sort((a,b) =>
      (gain(b.engines?.inkscape) ?? -Infinity) - (gain(a.engines?.inkscape) ?? -Infinity));
    const net = row => row.paired?.inkscape ? row.paired.inkscape.baseline-row.paired.inkscape.candidate : -Infinity;
    if (order === "paired") selected.sort((a,b) => net(b)-net(a));
    if (order === "edits") selected.sort((a,b) => (b.edits || 0)-(a.edits || 0));
    byId("count").textContent = selected.length+" / "+rows.length+t(" pairs"," 组");
    byId("table").hidden = !selected.length;
    byId("empty").hidden = !!selected.length;
    byId("empty").textContent = rows.length
      ? t("No results. Change the search or reset the filters.","没有匹配的样本，请更换搜索词或重置筛选。")
      : t("Results unavailable. Open the benchmark data on GitHub.","当前无法加载结果，可在 GitHub 查看实测数据。");
    const labels = all("thead th").map(th => th.textContent);
    const fragment = document.createDocumentFragment();
    selected.forEach((row,i) => {
      const tr = node("tr",undefined,"pair");
      const key = "pair-" + i;
      const header = node("th");
      header.scope = "row";
      const open = node("button",row.id);
      open.type = "button";
      open.setAttribute("aria-controls",key);
      header.append(open);
      const status = node("td");
      status.append(node("span",outcomeName(outcome(row)),"badge "+outcome(row)));
      const {inkscape, librsvg} = row.engines || {};
      const pairs = Object.values(row.paired || {});
      if (pairs.length === 2) {
        const d = pairs[0].result === pairs[1].result ? pairs[0].result : "mixed";
        const words = {win:t("better","更优"),tie:t("tied","持平"),loss:t("worse","退步"),mixed:t("mixed","不一致")};
        status.append(node("small", "v0.4 → " + words[d]));
      }
      const outside = [inkscape?.outside,librsvg?.outside];
      const outsideText = outside.every(Number.isFinite) && outside[0] === outside[1]
        ? num(outside[0])+" px" : outside.every(v => v == null) ? "—" : outside.map(num).join(" / ");
      const cells = [header,status,node("td",num(row.edits)),measurement(inkscape),
                     measurement(librsvg),node("td",outsideText)];
      cells.forEach((cell,k) => { cell.dataset.label = labels[k]; tr.append(cell); });
      const more = details(row,key);
      function reveal() {
        more.hidden = !expanded.has(row.id);
        open.setAttribute("aria-expanded", String(!more.hidden));
      }
      open.onclick = () => {
        if (more.hidden) expanded.add(row.id);
        else expanded.delete(row.id);
        reveal();
      };
      reveal();
      fragment.append(tr,more);
    });
    byId("rows").replaceChildren(fragment);
  }

  function aggregate() {
    const scores = byId("scores");
    scores.replaceChildren();
    for (const [name,label] of [["inkscape","Inkscape"],["librsvg","librsvg"]]) {
      const stats = summary.engines?.[name];
      if (!stats || ![stats.mae_before,stats.mae_after,stats.reduction,stats.local_reduction].every(Number.isFinite)) continue;
      const card = node("div");
      const percent = n => (n*100).toFixed(2)+"%";
      card.append(node("b",label+" · "+t("Page MAE","全图平均绝对误差")),
        node("strong",metric(stats.mae_before)+" → "+metric(stats.mae_after)),
        node("span",t("Page reduction ","全图降幅 ")+percent(stats.reduction)+
             t(" · Local reduction "," · 局部降幅 ")+percent(stats.local_reduction)));
      scores.append(card);
    }
    byId("aggregate").hidden = !scores.childElementCount;
  }
  function language() {
    document.documentElement.lang = zh ? "zh-CN" : "en";
    document.title = t("SVG Verify MCP · Reference repair","SVG Verify MCP · 对照原图修复");
    byId("language").textContent = t("中文","English");
    byId("language").lang = t("zh-CN","en");
    for (const [el,en] of tr) el.textContent = t(en, el.dataset.zh);
    for (const link of all("[data-home]")) link.href = zh ? "../?lang=zh" : "../";
    const totals = byId("totals");
    totals.replaceChildren();
    for (const [label,value] of [
      [t("Original pairs","原始样本对"),summary.total],
      [t("Compared","可比较"),summary.compared],
      [t("Improved pairs","确认改善"),summary.improved],
      [t("Accepted edits","通过的局部修改"),summary.edits]
    ]) {
      const item = node("div");
      item.append(node("b",num(value)),node("span",label));
      totals.append(item);
    }
    aggregate();
    const categories = [...new Set(rows.map(r => r.category).filter(Boolean))].sort();
    const outcomes = [...new Set(rows.map(outcome))];
    options(byId("category"),[["",t("All categories","全部类别")],...categories.map(k=>[k,categoryName(k)])]);
    options(byId("outcome"),[["",t("All outcomes","全部结果")],...outcomes.map(k=>[k,outcomeName(k)])]);
    options(byId("order"),[["original",t("Source order","原始顺序")],
      ["paired",t("RGB gain vs v0.4 (Inkscape)","相比 v0.4 的 RGB 收益（Inkscape）")],
      ["gain",t("Inkscape reduction %","Inkscape 降幅")],["edits",t("Most edits","修改数从多到少")]]);
    sample();
    display();
  }
  byId("language").onclick = () => {
    zh = !zh;
    const url = new URL(location.href);
    if (zh) url.searchParams.set("lang","zh");
    else url.searchParams.delete("lang");
    if (url.protocol.startsWith("http")) history.replaceState(null,"",url);
    language();
  };
  const selectedPair = base.searchParams.get("sample");
  if (rows.some(row => row.id === selectedPair)) {
    byId("search").value = selectedPair;
    expanded.add(selectedPair);
  }
  byId("search").oninput = display;
  for (const id of ["category","outcome","order"]) byId(id).onchange = display;
  byId("reset").onclick = () => {
    byId("search").value = "";
    for (const id of ["category","outcome","order"]) byId(id).selectedIndex = 0;
    expanded.clear();
    const url = new URL(location.href);
    if (url.protocol.startsWith("http") && url.searchParams.has("sample")) {
      url.searchParams.delete("sample");
      history.replaceState(null, "", url);
    }
    display();
  };
  let reset;
  byId("copy").onclick = async () => {
    const code = byId("cmd");
    try {
      await navigator.clipboard.writeText(code.textContent);
      byId("copy").textContent = t("Copied","已复制");
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
      byId("copy").textContent = t("Selected","已选中");
    }
    clearTimeout(reset);
    reset = setTimeout(() => { byId("copy").textContent = t("Copy","复制"); }, 1500);
  };
  language();
})();
