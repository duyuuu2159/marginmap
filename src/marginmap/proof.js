(() => {
  "use strict";
  const $ = (selector) => document.querySelector(selector);
  const {report, ui} = JSON.parse($("#data").textContent);
  const byLabel = new Map(report.entries.map(row => [row.label, row]));
  const mobile = window.matchMedia("(max-width: 680px)");
  const terms = $("#terms"), warnings = $("#warnings"), rows = $("#rows");
  const query = $("#query"), detail = $("#detail"), proof = $("#proof");
  const reviewType = {
    "ambiguous-alias": ui.ambiguous,
    "missing-term": ui.missing,
    "unclosed-fence": ui.fence
  };
  const batch = 120;
  let reviewing = false, results = [], active = -1, shown = 0;

  function el(tag, value, css) {
    const item = document.createElement(tag);
    if (value !== undefined) item.textContent = value;
    if (css) item.className = css;
    return item;
  }
  function action(text, fn, css) {
    const item = el("button", text, css);
    item.type = "button";
    item.addEventListener("click", fn);
    return item;
  }
  function pageName(n) {
    return document.documentElement.lang === "zh" ? "第 " + n + " 页" : "p. " + n;
  }
  function title(row) {
    return row.label || row.alias || (pageName(row.page) + " · L" + row.line);
  }
  function fold(s) {
    return s.normalize("NFKD").toLowerCase().replace(/ß/g, "ss").replace(/\s+/g, " ");
  }
  function filter(source, q) {
    const hits = source.hits || [];
    if (!q) return {source, hits};
    const fields = [title(source), source.see, reviewType[source.code],
      ...(source.aliases || []), ...(source.see_also || []), ...(source.candidates || []),
      ...(source.referenced_by || [])];
    if (fields.some(t => t && fold(t).includes(q))) return {source, hits};
    const subset = hits.filter(h => String(h.page) === q || fold(h.before + h.text + h.after).includes(q));
    return subset.length ? {source, hits: subset} : null;
  }

  function jump(label) {
    reviewing = false;
    query.value = "";
    refresh(byLabel.get(label));
    proof.focus({preventScroll: true});
    if (mobile.matches) proof.scrollIntoView({block: "start"});
  }
  function links(heading, labels) {
    if (!labels || !labels.length) return;
    const group = el("p", undefined, "meta related");
    group.append(el("span", heading));
    for (const label of labels) {
      group.append(action(label, () => jump(label)));
    }
    detail.append(group);
  }
  function excerpt(hit) {
    const quote = el("blockquote");
    const cite = el("cite");
    const coords = "L" + hit.line + ":" + hit.column;
    cite.title = ui.line + " " + hit.line + " · " + ui.col + " " + hit.column;
    cite.append(el("b", pageName(hit.page)), el("span", coords));
    const copy = el("p");
    copy.dir = "auto";
    copy.append(hit.before, el("mark", hit.text), hit.after);
    quote.append(cite, copy);
    return quote;
  }
  function evidence(hits, isWarning) {
    if (!hits.length) return;
    const ribbon = el("div", undefined, "ribbon");
    const total = el("span", "", "total");
    ribbon.append(el("h3", ui.evidence), total);
    const folio = el("div", undefined, "folio");
    const pages = Array.from(new Set(hits.map(h => h.page)));
    const list = el("div");
    detail.append(ribbon, folio, list);

    function choose(page) {
      const subset = page ? hits.filter(h => h.page === page) : hits;
      total.textContent = subset.length + " " + (isWarning ? ui.withheld : subset.length === 1 ? ui.hit : ui.hits);
      folio.querySelectorAll("button").forEach(btn => {
        btn.setAttribute("aria-pressed", String(Number(btn.value) === page));
      });
      list.replaceChildren();
      function appendMore(start) {
        const limit = Math.min(start + 60, subset.length);
        for (let i = start; i < limit; i++) list.append(excerpt(subset[i]));
        if (limit < subset.length) {
          const more = action(ui.more, () => {
            more.remove();
            appendMore(limit);
          }, "more");
          list.append(more);
        }
      }
      appendMore(0);
    }
    if (pages.length > 12) {
      const selector = el("select");
      selector.setAttribute("aria-label", ui.page);
      selector.add(new Option(ui.all, "0"));
      for (const page of pages) selector.add(new Option(pageName(page), String(page)));
      selector.onchange = () => choose(Number(selector.value));
      folio.append(selector);
    } else if (pages.length > 1) {
      for (const page of [0, ...pages]) {
        const button = action(page ? String(page) : ui.all, () => choose(page));
        button.value = String(page);
        button.setAttribute("aria-label", page ? pageName(page) : ui.all);
        folio.append(button);
      }
    } else {
      folio.hidden = true;
    }
    choose(0);
  }

  function describe(item) {
    detail.replaceChildren();
    proof.scrollTop = 0;
    if (!item) {
      const msg = reviewing && !report.warnings.length ? ui.clean : ui.none;
      detail.append(el("p", msg, "empty"));
      return;
    }
    const {source: row, hits} = item;
    const heading = el("h2", title(row));
    heading.setAttribute("aria-live", "polite");
    detail.append(heading);
    if (row.code) {
      detail.append(el("p", reviewType[row.code], "meta"));
      if (row.code === "ambiguous-alias") {
        detail.append(el("p", ui.ambiguousHelp, "note"));
        links(ui.candidates, row.candidates);
      } else if (row.code === "missing-term") {
        detail.append(el("p", ui.missingHelp, "note"));
        links(ui.topic, [row.label]);
        links(ui.refs, row.referenced_by);
      } else {
        detail.append(el("p", ui.fenceHelp, "note"));
      }
    } else {
      if (row.aliases.length) {
        const names = el("p", ui.aliases + " · ", "meta");
        names.append(el("strong", row.aliases.join(" / ")));
        detail.append(names);
      }
      if (row.see) {
        links(ui.see, [row.see]);
        detail.append(el("p", ui.redirect, "meta"));
      }
      links(ui.also, row.see_also);
      if (!row.see && !row.pages.length) detail.append(el("p", ui.missingHelp, "note"));
    }
    evidence(hits, Boolean(row.code));
  }

  function makeRow(item, i) {
    const row = item.source;
    const button = action(undefined, () => {
      select(i);
      if (mobile.matches) {
        proof.focus({preventScroll: true});
        proof.scrollIntoView({block: "start"});
      }
    }, "row");
    const suffix = row.code ? reviewType[row.code] :
      row.see ? ui.see + " " + row.see : row.ranges || ui.missing;
    const flagged = row.code || (!row.pages.length && !row.see);
    button.append(el("bdi", title(row)), el("small", suffix, flagged ? "flag" : ""));
    button.dataset.i = String(i);
    button.setAttribute("aria-current", "false");
    return button;
  }
  function appendRows(limit = shown + batch) {
    const previous = shown;
    const more = rows.querySelector(".more");
    if (more) more.remove();
    shown = Math.min(limit, results.length);
    const nodes = document.createDocumentFragment();
    for (let i = previous; i < shown; i++) nodes.append(makeRow(results[i], i));
    if (shown < results.length) {
      nodes.append(action(ui.moreRows, () => {
        const nextIndex = shown;
        appendRows();
        rows.children[nextIndex].focus();
      }, "more"));
    }
    rows.append(nodes);
  }
  function select(i, keyboard = false) {
    if (i < 0 || i >= results.length) return;
    if (i >= shown) appendRows(i + batch);
    if (active !== -1) rows.children[active].setAttribute("aria-current", "false");
    active = i;
    const current = rows.children[active];
    current.setAttribute("aria-current", "true");
    if (keyboard) current.focus({preventScroll: true});
    const outer = rows.getBoundingClientRect();
    const inner = current.getBoundingClientRect();
    if (inner.bottom > outer.bottom) rows.scrollTop += inner.bottom - outer.bottom;
    if (inner.top < outer.top) rows.scrollTop += inner.top - outer.top;
    describe(results[i]);
  }
  function refresh(preferred) {
    terms.setAttribute("aria-pressed", String(!reviewing));
    warnings.setAttribute("aria-pressed", String(reviewing));
    $("#clear").hidden = !query.value;
    $("kbd").hidden = Boolean(query.value);
    const q = fold(query.value.trim());
    results = (reviewing ? report.warnings : report.entries).map(r => filter(r, q)).filter(Boolean);
    rows.replaceChildren();
    rows.scrollTop = 0;
    shown = 0;
    active = -1;
    if (results.length) {
      const initial = results.findIndex(item => item.source === preferred);
      appendRows(Math.max(batch, initial + 1));
      select(Math.max(0, initial));
    } else {
      describe(null);
      rows.append(el("p", detail.textContent, "empty"));
    }
  }
  function clear() {
    query.value = "";
    refresh();
    query.focus();
  }
  function switchView(which) {
    reviewing = which;
    query.value = "";
    refresh();
  }
  terms.onclick = () => switchView(false);
  warnings.onclick = () => switchView(true);
  warnings.classList.toggle("pending", report.warnings.length > 0);
  $("#print").onclick = () => window.print();
  $("#clear").onclick = clear;
  $("#back").onclick = () => {
    $("#catalog").scrollIntoView({block: "start"});
    (rows.querySelector('[aria-current="true"]') || query).focus({preventScroll: true});
  };
  query.oninput = () => refresh();
  document.addEventListener("keydown", (event) => {
    if (event.isComposing || event.ctrlKey || event.altKey || event.metaKey) return;
    const row = event.target.closest(".row");
    if (event.key === "/" && event.target !== query) {
      event.preventDefault();
      query.focus();
      query.select();
    } else if (event.key === "Escape") {
      clear();
    } else if (row && ["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      const i = Number(row.dataset.i);
      select({ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: results.length - 1}[event.key], true);
    } else if (event.target === query && event.key === "ArrowDown" && results.length) {
      event.preventDefault();
      select(0, true);
    }
  });
  document.documentElement.classList.add("js");
  refresh(report.entries.find(row => row.pages.length));
})();
