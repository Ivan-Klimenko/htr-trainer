// The desk page (release 36: the full page). It renders every card of the built desk from the data embedded in the
// page and saves through one function: first to the log that only grows, then to the current record. Every card asks
// in plain words, labels every field and says beside each button what it writes. Open cards come first, done ones
// after, with tallies at the top; a card saved here moves to done and shows what was saved. The cut fix is a box drawn
// over the line's page region: its corners and edges are dragged by mouse or touch (pointer events), and "Save cut"
// writes four corners in whole page pixels with the cut they were made on. A choice card shows the candidates side by
// side; one tap picks and the save names the choice.
// Release 37 (the owner, 2026-12-13): the page opens on its tasks, each with its open count, and a row of sections that
// narrows every task; the choice is kept in the page address (#task=…&section=…, &list=1; #view=all for the whole desk
// as one list, #view=done for the done cards). A task opens one card at a time ("N of M"); a save that finishes the card
// opens the next; a note stays; after the last card, "All done in this task".
// Release 39 (the owner, 2026-12-13): the language check under the hint (text only, never the picture) with Claude's
// proposal and "Use proposed"; a reading save says which text it started from (started_from); one switch, Waiting /
// Done, over the same tasks and views (#side=done), Done newest save first with the saved text, its time, the letters
// changed from the hint and Edit; a search box on both sides.
// Release 40 (the owner, 2026-12-17): every card names its section at its top, and each task button its count per
// section; above the shown card a strip of numbered buttons, one per line of the task in its section (✓ when
// labelled) that opens a line; a third side, All, shows a task's waiting and labelled cards together in line order (#side=all).
(function () {
  "use strict";
  const data = JSON.parse(document.getElementById("desk-data").textContent);
  // The store is store.js's (or the test harness's recorder). Without one, nothing is kept and the page says so: the
  // in-memory store is used only when the render harness sets window.__deskHarness (release 31, review finding 1).
  const banner = document.getElementById("store-state");
  function notSaved(text) {
    if (!banner) return;
    banner.dataset.state = "failed";
    banner.className = "store-state failed";
    banner.textContent = text;
  }
  const store = window.deskStore || (window.__deskHarness === true ? {
    log: async (save) => { (window.__deskLog = window.__deskLog || []).push(save); },
    current: async (save) => { (window.__deskCurrent = window.__deskCurrent || {})[save.collection + ":" + save.key] = save; },
  } : {
    log: async (save) => {
      notSaved("NOT SAVED: " + save.key + ": the page's store did not load; nothing you save here is kept.");
      throw new Error("no store");
    },
    current: async () => { throw new Error("no store"); },
  });
  if (!window.deskStore && window.__deskHarness !== true) {
    notSaved("NOT SAVED: the page's store did not load; nothing you save here is kept. Reload the page.");
  }

  const SVG = "http://www.w3.org/2000/svg";
  const HANDLE = 14;                           // a handle's radius on the screen, in CSS pixels (a fingertip)
  let made = 0;
  const newId = (prefix) => prefix + "-" + (++made);

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  // --- A save: where each named field comes from ----------------------------------------------------------------------
  // The illegible mark is ⁇ (U+2047). A phone keyboard gives "??", but a letter may hold real double question marks,
  // and the convention is the owner's: the owner's text is never rewritten silently. A reading (a save to "answers")
  // with two or more "?" in a row asks first; the record keeps the text as chosen and names the choice in
  // question_marks. A single "?" never asks; a message's text is saved as typed (2026-12-12).
  const DOUBT = "\u2047";
  const ASKS = /\?{2,}/;
  const MARKS = {
    unreadable: { button: "?? = letters I can't read (each run saved as one " + DOUBT + ")",
                  field: "letters I can't read: saved as " + DOUBT,
                  text: (t) => String(t).replace(/\?{2,}/g, DOUBT) },
    typed: { button: "real question marks (save as typed)", field: "real question marks: saved as typed",
             text: (t) => String(t) },
  };
  const readsLine = (kind) => kind.buttons.some((b) => b.writes.collection === "answers");
  const FIELD = {
    text: (card, ctx) => ctx.value("text"),
    tag: (card, ctx) => ctx.value("tag"),
    value: (card, ctx) => ctx.value("value"),
    note: (card, ctx) => ctx.value("note"),
    cut: (card, ctx) => card.cut,
    on_cut: (card, ctx) => card.cut,
    corners: (card, ctx) => ctx.corners(),
    choice: (card, ctx) => ctx.choice,
    candidates: (card, ctx) => card.candidates,
    started_from: (card, ctx) => ctx.origin || "typed",
  };

  async function saveRecord(card, button, ctx) {
    const fields = Object.assign({}, button.writes.value || {});
    for (const name of button.writes.fields) {
      if (name in fields) continue;
      fields[name] = FIELD[name] ? FIELD[name](card, ctx) : "";
    }
    if (button.writes.collection === "answers" && typeof fields.text === "string") {
      if (ctx.marks) {                     // the owner's answer applies to the text it was asked about, never another
        fields.text = MARKS[ctx.marks].text(ctx.asked);
        fields.question_marks = MARKS[ctx.marks].field;
      }
      fields.text = fields.text.normalize("NFC");                    // NFC only (never NFKC, never a case change)
    }
    // a button may name its own card (release 37: the document card saves under script/… and doctag/… as before)
    const record = { kind: button.card || card.kind, collection: button.writes.collection,
                     key: (button.card || card.card) + "/" + card.about,
                     at: new Date().toISOString(), fields: JSON.parse(JSON.stringify(fields)) };
    await store.log(record);        // every owner save is logged first ...
    await store.current(record);    // ... and only then becomes current
    return record;
  }

  function said(record, button) {
    const f = record.fields;
    switch (record.collection) {
      case "answers": return "✓ " + f.text;
      case "flags": return "saved: " + button.label;
      case "cuts": return "saved: your cut (" + (f.corners || []).map((p) => p.join(",")).join(" ") + ")";
      case "tags": return "saved: " + f.tag + " = " + f.value;
      case "taps": return "saved: " + button.label;
      case "choices": {
        const picked = (f.candidates || []).find((c) => c.name === f.choice);
        return "saved: picked " + (picked ? "reading " + picked.name + ": " + (picked.text || "") : f.choice);
      }
      case "messages": return "sent: " + f.text;
      default: return "note saved";
    }
  }

  // A save finishes its card when its kind says which card's save does (done_by), else when it is not a note.
  function finishes(card, button) {
    const kind = data.kinds[card.kind] || {};
    if (kind.done_by) return (button.card || kind.card) === kind.done_by;
    return button.writes.collection !== "notes";
  }

  // -> true when the store kept the save. A failed save never looks kept: the card goes back to open (also one that
  // was done) and says NOT SAVED (release 36 review, finding 3).
  async function save(card, button, ctx, node) {
    try {
      const record = await saveRecord(card, button, ctx);
      node.dataset.saved = record.at;
      delete node.dataset.failed;
      node.querySelector(".saved-now").textContent = said(record, button);
      if (finishes(card, button) && card.status !== "message") {
        node._saved = { text: record.collection === "answers" ? record.fields.text : said(record, button),
                        at: record.at, answer: record.collection === "answers" };
        delete node.dataset.editing;
        doneView(node, card);
        node.dataset.search = searchText(card, node);
        moveToDone(node);
        nav.finished(node);
      }
      return true;
    } catch (e) {
      const code = (e && (e.code || e.message)) || "error";
      node.dataset.failed = code;
      delete node.dataset.saved;
      node.querySelector(".saved-now").textContent = "NOT SAVED (" + code + "): " + button.label +
        " was not kept. Save it again.";
      if (card.status !== "message") moveToOpen(node);
      return false;
    }
  }

  // --- Parts and tallies ----------------------------------------------------------------------------------------------
  const PART_TITLES = { open: "To do", done: "Done", messages: "Messages" };
  const parts = {};
  const slots = [];                             // the All side's list: each card moved there leaves a slot behind
  function gather(ids) {
    restore();
    const list = parts.all.querySelector(".cards");
    for (const id of ids) {
      const node = nodes[id];
      const slot = document.createComment("");
      node.parentNode.insertBefore(slot, node);
      slots.push([slot, node]);
      list.appendChild(node);
    }
  }
  function restore() {                          // every card back in its own part, where it was built
    while (slots.length) {
      const [slot, node] = slots.pop();
      slot.parentNode.replaceChild(node, slot);
    }
  }
  function moveTo(node, list) {                // a card on the All side's list stays there: its slot moves (release 40)
    const entry = slots.find((e) => e[1] === node);
    list.insertBefore(entry ? entry[0] : node, list.firstChild);
  }

  function moveToDone(node) {
    node.dataset.status = "done";
    moveTo(node, parts.done.querySelector(".cards"));
    tally();
  }

  function moveToOpen(node) {
    if (node.dataset.status === "open") return;
    node.dataset.status = "open";
    moveTo(node, parts.open.querySelector(".cards"));
    tally();
  }

  function tally() {
    if (nav.ready && nav.view === "task") nav.lines();              // review L4: the strip's marks follow each save
    const count = (status) => document.querySelectorAll('.card[data-status="' + status + '"]').length;
    for (const status of ["open", "done", "check"]) {
      const n = document.querySelector('#tally [data-tally="' + status + '"] .n');
      if (n) n.textContent = String(count(status));
    }
    const rows = [];
    for (const [kind, words] of Object.entries(data.kind_names || {})) {
      const n = document.querySelectorAll('.card[data-status="open"][data-kind="' + kind + '"]').length;
      if (n) rows.push(words + " " + n);
    }
    document.getElementById("by-kind").textContent = rows.length ? "to do: " + rows.join(" · ") : "nothing to do";
    if (nav.ready) nav.home();
  }

  function placeText(card) {
    if (!card.chip) return card.place;
    return card.section + " → " + card.group + " → chip " + card.chip + " as of v" + data.version;
  }

  // --- Fields and buttons, each with its words --------------------------------------------------------------------------
  function fieldRow(kind, name, control) {
    const id = newId("f");
    control.id = id;
    const row = el("div", { "class": "field" });
    const labelNode = el("label", { "for": id }, (kind.labels || {})[name] || "");
    row.appendChild(labelNode);
    row.appendChild(control);
    return row;
  }

  function actionRow(label, says, onClick, attrs) {
    const id = newId("s");
    const row = el("div", { "class": "act" });
    const b = el("button", Object.assign({ type: "button", "data-label": label, "aria-describedby": id }, attrs || {}),
                 label);
    b.addEventListener("click", onClick);
    row.appendChild(b);
    row.appendChild(el("span", { "class": "says", id: id }, says));
    return row;
  }

  // "??" in a reading: the question, in the card, before anything is saved
  function askMarks(node, form, choose) {
    for (const old of node.querySelectorAll(".marks-ask")) old.remove();
    const box = el("div", { "class": "marks-ask", role: "group", "aria-label": "What are the question marks?" });
    box.appendChild(el("p", {}, "Your text has two or more ? in a row. What are they?"));
    for (const [choice, m] of Object.entries(MARKS)) {
      const b = el("button", { type: "button", "data-marks": choice }, m.button);
      b.addEventListener("click", async () => { box.remove(); await choose(choice); });   // choose checks the text
      box.appendChild(b);
    }
    form.appendChild(box);
    box.scrollIntoView({ block: "nearest" });
  }

  // --- A line picture: its box of a sheet (release 38) ---------------------------------------------------------------
  // The frame has at most the picture's size and, by its ratio box, the picture's shape; the sheet inside is scaled
  // with it and moved so that only the box shows (the white gap between two pictures keeps a neighbour out at any scale).
  // The sheet is placed by pixels from the frame's laid-out width, again whenever that width changes (release 38 fix:
  // a percentage top resolves against the frame's rounded height times y/h, and drifted most of a pixel on tall
  // sheets); the percentages stay as the first placement and where ResizeObserver is missing.
  function placeSheet(frame) {
    const p = frame._box, img = frame._img;
    const width = frame.getBoundingClientRect().width;
    if (!width) return;
    const k = width / p.w;
    img.style.width = (p.sheet_w * k) + "px";
    img.style.height = (p.sheet_h * k) + "px";
    img.style.left = (-p.x * k) + "px";
    img.style.top = (-p.y * k) + "px";
    frame.dataset.placed = String(width);
  }
  const sheetSizes = typeof ResizeObserver === "function"
    ? new ResizeObserver(entries => { for (const e of entries) placeSheet(e.target); }) : null;

  function sheetPicture(p, alt) {
    if (typeof p === "string") return el("img", { src: p, alt: alt });
    const frame = el("span", { "class": "sheetpic", "data-box": [p.x, p.y, p.w, p.h, p.sheet_w, p.sheet_h].join(",") });
    frame.style.width = p.w + "px";
    // the shape by a ratio box (padding-top of the frame's width), not aspect-ratio, which older Safari lacks
    const shape = el("span", { "class": "sheetbox" });
    shape.style.paddingTop = (p.h / p.w * 100) + "%";
    const img = el("img", { src: p.sheet, alt: alt, draggable: "false" });
    img.style.width = (p.sheet_w / p.w * 100) + "%";
    img.style.left = (-p.x / p.w * 100) + "%";
    img.style.top = (-p.y / p.h * 100) + "%";
    shape.appendChild(img);
    frame.appendChild(shape);
    frame._box = p;
    frame._img = img;
    if (sheetSizes) sheetSizes.observe(frame);
    else frame.dataset.placed = "by percentages";
    return frame;
  }

  // --- The language check (release 39): text only, never the picture --------------------------------------------------
  function langcheckBlock(card, inputs, ctx) {
    const lc = card.langcheck;
    if (!lc) return null;
    const box = el("div", { "class": "langcheck" });
    box.appendChild(el("p", { "class": "lc-title" }, "Language check (text only, not the picture)"));
    if (lc.flagged.length) {
      const list = el("ul", { "class": "lc-words" });
      for (const w of lc.flagged) {
        const item = el("li", {});
        item.appendChild(el("span", { "class": "lc-word", lang: "ka" }, w.word));
        const what = " — not a known word";
        const near = w.candidates.length
          ? "; closest real words: " + w.candidates.map((c) => c.word + " (" + c.count + ")").join(", ")
          : "; no close real word";
        item.appendChild(document.createTextNode(what + near));
        list.appendChild(item);
      }
      box.appendChild(list);
      if (lc.others_known) box.appendChild(el("p", { "class": "lc-ok" }, "✓ other words are known"));
    } else if (lc.words === 0) {
      box.appendChild(el("p", { "class": "lc-none muted" }, "no word to check"));
    } else {
      box.appendChild(el("p", { "class": "lc-ok" }, "✓ every word is known"));
    }
    if (lc.proposed) {
      const p = el("p", { "class": "lc-proposed" }, "Proposed: ");
      p.appendChild(el("span", { lang: "ka" }, lc.proposed));
      box.appendChild(p);
      box.appendChild(el("p", { "class": "lc-meaning" }, "Meaning: " + lc.meaning));
      box.appendChild(el("p", { "class": "muted" }, "by " + lc.by));
      box.appendChild(actionRow("Use proposed", "puts the proposed reading into the text box; nothing is saved until " +
                                "Save text", () => {
        const input = inputs.text;
        if (!input) return;
        input.value = lc.proposed;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        ctx.origin = "proposed";
        input.focus();
      }));
    }
    return box;
  }

  // --- The Done side (release 39): the saved text, its time, the letters changed from the hint, Edit ------------------
  function changes(from, to) {                  // the saved text, its letters not in the hint (by the longest common
                                                // subsequence) marked
    const a = Array.from(from), b = Array.from(to);
    const n = a.length, m = b.length;
    const L = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0));
    for (let i = n - 1; i >= 0; i--) {
      for (let j = m - 1; j >= 0; j--) L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    }
    const out = el("span", { "class": "saved-text", lang: "ka" });
    let i = 0, j = 0, plain = "";
    const flush = () => { if (plain) { out.appendChild(document.createTextNode(plain)); plain = ""; } };
    while (i < n || j < m) {
      if (i < n && j < m && a[i] === b[j]) { plain += b[j]; i++; j++; continue; }
      flush();
      if (j < m && (i >= n || L[i][j + 1] >= L[i + 1][j])) { out.appendChild(el("mark", {}, b[j])); j++; }
      else i++;                                 // a hint letter left out: the saved text shows only its own letters
    }
    flush();
    return out;
  }

  function doneView(node, card) {               // built once, then its words follow each save (its Edit stays)
    const view = node.querySelector(".done-view");
    if (!view) return;
    if (!view.firstChild) {
      view.appendChild(el("p", { "class": "saved" }));
      view.appendChild(el("p", { "class": "changed muted" }, "marked: the letters changed from the hint"));
      view.appendChild(el("p", { "class": "saved-time muted" }));
      view.appendChild(actionRow("Edit", "opens this card again; a new save is a new record, the earlier one is kept",
                                 () => {
        node.dataset.editing = "1";
        const input = node._inputs && node._inputs.text;
        const saved = node._saved || {};
        if (input && saved.answer) {
          input.value = saved.text;
          node._ctx.origin = "typed";
        }
        if (input) input.focus();
      }));
    }
    const saved = node._saved || {};
    const hint = card.hint && card.hint.text;
    const line = view.querySelector(".saved");
    line.textContent = "";
    if (saved.answer && hint && saved.text !== undefined) line.appendChild(changes(hint, saved.text));
    else line.appendChild(el("span", { "class": "saved-text", lang: "ka" }, saved.text || ""));
    view.querySelector(".changed").hidden = !(saved.answer && hint && saved.text !== hint);
    view.querySelector(".saved-time").textContent =
      saved.at ? "saved " + new Date(saved.at).toLocaleString() : "saved before this desk";
    if (card.status === "check" && !saved.at) {   // a cut check nobody saved: not a save (review of release 39)
      line.textContent = "a check to make only if the box looks wrong";
      view.querySelector(".saved-time").textContent = "";
    }
  }

  function searchText(card, node) {             // what the search box matches: names and every text on the card
    const saved = (node && node._saved) || {};
    return [card.title, card.line, card.place, placeText(card), card.hint && card.hint.text,
            card.answer && card.answer.text, card.prefill && card.prefill.text, card.done_what, saved.text,
            card.langcheck && card.langcheck.proposed]
      .concat((card.candidates || []).map((c) => c.text))
      .filter((t) => typeof t === "string" && t).join("\n").normalize("NFC");
  }

  // --- The hint and the prefill --------------------------------------------------------------------------------------
  function hintBlock(card) {
    const h = card.hint;
    if (!h) return null;
    const p = el("p", { "class": "hint" });
    if (h.status) { p.textContent = "hint: " + h.status; return p; }
    const who = h.model || ("the model " + String(h.model_sha256 || "").slice(0, 12));
    p.appendChild(el("span", { "class": "by" }, "hint by " + who + ": "));
    p.appendChild(el("span", { "class": "read", lang: "ka" }, h.text));
    return p;
  }

  function prefillWords(card) {
    const pf = card.prefill;
    if (pf.source === "owner") return "filled in from your earlier text (" + (pf.note || "typed on an earlier picture") + ")";
    const who = (card.hint && card.hint.model) || ("the model " + String(pf.model_sha256 || "").slice(0, 12));
    return "filled in from the hint by " + who + ": check it against the picture";
  }

  // --- The cut fix: a box over the line's page region -------------------------------------------------------------------
  // The corners' order on the picture: indices of top-left, top-right, bottom-right, bottom-left (clockwise from the
  // corner with the smallest x + y, as cuts.clockwise orders them). The sides, the edge handles and the step buttons act
  // through it, so an outline stored in another order moves the right sides; a save keeps the card's own order
  // (release 36 review, finding 8).
  function ordered(corners) {
    const cx = corners.reduce((a, p) => a + p[0], 0) / 4, cy = corners.reduce((a, p) => a + p[1], 0) / 4;
    const round = [0, 1, 2, 3].sort((a, b) => Math.atan2(corners[a][1] - cy, corners[a][0] - cx) -
                                              Math.atan2(corners[b][1] - cy, corners[b][0] - cx));
    let first = 0;
    for (let i = 1; i < 4; i++) {
      const p = corners[round[i]], q = corners[round[first]];
      if (p[0] + p[1] < q[0] + q[1] || (p[0] + p[1] === q[0] + q[1] && p[1] < q[1])) first = i;
    }
    return round.slice(first).concat(round.slice(0, first));
  }

  function geometry(corners) {                          // tl, tr, br, bl: along the baseline and its normal
    const u = [corners[1][0] - corners[0][0], corners[1][1] - corners[0][1]];
    const n = Math.hypot(u[0], u[1]) || 1;
    const along = [u[0] / n, u[1] / n];
    const up = [along[1], -along[0]];
    const d = [corners[3][0] - corners[0][0], corners[3][1] - corners[0][1]];
    const height = Math.abs(d[0] * up[0] + d[1] * up[1]) || 4;
    return { along: along, up: up, step: Math.max(1, Math.round(height / 4)) };
  }

  function cutBox(card, ctx) {
    const f = card.frame;
    const cut = { now: card.corners.map((p) => p.slice()) };
    ctx.corners = () => cut.now.map((p) => [Math.round(p[0]), Math.round(p[1])]);
    const o = ordered(card.corners);                    // tl, tr, br, bl as indices of the card's corners
    const SIDES = { top: [o[0], o[1]], right: [o[1], o[2]], bottom: [o[2], o[3]], left: [o[3], o[0]] };
    const g = geometry(o.map((i) => card.corners[i]));
    const fig = el("figure", { "class": "cutbox" });
    const stage = el("div", { "class": "stage" });
    const img = el("img", { "class": "region", src: card.region, alt: "the line in its page: " + card.title });
    stage.appendChild(img);
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("class", "drag");
    svg.setAttribute("preserveAspectRatio", "none");
    const outline = document.createElementNS(SVG, "polygon");
    outline.setAttribute("class", "outline");
    svg.appendChild(outline);
    const handles = {};
    for (const name of ["top", "right", "bottom", "left", "0", "1", "2", "3"]) {
      const h = document.createElementNS(SVG, "circle");
      h.setAttribute("class", "handle " + (name.length === 1 ? "corner" : "edge"));
      h.setAttribute("data-handle", name);
      svg.appendChild(h);
      handles[name] = h;
    }
    stage.appendChild(svg);
    fig.appendChild(stage);
    fig.appendChild(el("figcaption", {}, "The line in its page: the red box is exactly what the model reads. Drag a " +
                                          "corner, or the middle of a side."));
    const toPicture = (p) => [(p[0] - f.left) * f.scale, (p[1] - f.top) * f.scale];
    // The region picture may reach past the page (a grey pad, release 39 fix): a corner stays on the picture and on the
    // page, widened only as far as the card's stored corners already lie
    const pageSize = card.page_size;
    const lo = pageSize ? [Math.min(0, ...card.corners.map((p) => p[0])), Math.min(0, ...card.corners.map((p) => p[1]))]
                        : null;
    const hi = pageSize ? [Math.max(pageSize[0], ...card.corners.map((p) => p[0])),
                           Math.max(pageSize[1], ...card.corners.map((p) => p[1]))] : null;
    const inside = (p) => {
      let q = p;
      if (img.naturalWidth) {
        const right = f.left + (img.naturalWidth - 1) / f.scale, bottom = f.top + (img.naturalHeight - 1) / f.scale;
        q = [Math.min(Math.max(q[0], f.left), right), Math.min(Math.max(q[1], f.top), bottom)];
      }
      if (lo) q = [Math.min(Math.max(q[0], lo[0]), hi[0]), Math.min(Math.max(q[1], lo[1]), hi[1])];
      return q;
    };
    const perCss = () => {                             // picture pixels per CSS pixel, as shown now (the region has no
      const shown = img.getBoundingClientRect().width;  // border: its box is its picture, finding 4)
      return shown > 0 && img.naturalWidth ? img.naturalWidth / shown : 1;
    };
    function draw() {
      const pts = [0, 1, 2, 3].map((i) => toPicture(cut.now[i]));
      outline.setAttribute("points", pts.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" "));
      const r = HANDLE * perCss();
      for (let i = 0; i < 4; i++) {
        handles[String(i)].setAttribute("cx", pts[i][0]);
        handles[String(i)].setAttribute("cy", pts[i][1]);
        handles[String(i)].setAttribute("r", r);
      }
      for (const [side, [a, b]] of Object.entries(SIDES)) {
        handles[side].setAttribute("cx", (pts[a][0] + pts[b][0]) / 2);
        handles[side].setAttribute("cy", (pts[a][1] + pts[b][1]) / 2);
        handles[side].setAttribute("r", r * 0.8);
      }
    }
    const caption = fig.querySelector("figcaption");
    const shadePad = () => {                           // the part of the picture outside the page, shaded and said
      if (!pageSize || svg.querySelector(".offpage")) return;
      const w = img.naturalWidth, h = img.naturalHeight;
      const a = toPicture([0, 0]), b = toPicture(pageSize);
      const x0 = Math.max(0, a[0]), y0 = Math.max(0, a[1]), x1 = Math.min(w, b[0]), y1 = Math.min(h, b[1]);
      if (x0 <= 0 && y0 <= 0 && x1 >= w && y1 >= h) return;
      const pad = document.createElementNS(SVG, "path");
      pad.setAttribute("class", "offpage");
      pad.setAttribute("fill-rule", "evenodd");
      pad.setAttribute("fill", "rgb(0,0,0)");
      pad.setAttribute("fill-opacity", "0.35");
      pad.setAttribute("pointer-events", "none");
      pad.setAttribute("d", "M0 0H" + w + "V" + h + "H0Z M" + x0 + " " + y0 + "H" + x1 + "V" + y1 + "H" + x0 + "Z");
      svg.insertBefore(pad, outline);
      caption.textContent += " The shaded part is outside the page; a corner stays on the page.";
    };
    const shown = () => { svg.setAttribute("viewBox", "0 0 " + img.naturalWidth + " " + img.naturalHeight); shadePad();
                          draw(); };
    if (img.complete && img.naturalWidth) shown();
    img.addEventListener("load", shown);
    window.addEventListener("resize", draw);
    // Handles overlap on a thin line (a line ~13 CSS pixels tall under handles of radius 14): the browser gives the
    // press to the topmost circle, so the press goes to the handle whose drawn centre is nearest instead, corners
    // before edges on a tie. A handle pressed at its centre is always the one dragged, and it moves exactly its own
    // corners (real desk, 2026-12-12).
    const nearest = (e, fallback) => {
      let best = fallback, bestD = Infinity;
      for (const name of ["0", "1", "2", "3", "top", "right", "bottom", "left"]) {
        const r = handles[name].getBoundingClientRect();
        const d = Math.hypot(e.clientX - (r.left + r.width / 2), e.clientY - (r.top + r.height / 2));
        if (d <= r.width / 2 && d < bestD) { best = name; bestD = d; }
      }
      return best;
    };
    let start = null;                                  // one drag at a time over this box
    for (const [name, h] of Object.entries(handles)) {
      h.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        h.setPointerCapture(e.pointerId);
        const grabbed = nearest(e, name);
        start = { x: e.clientX, y: e.clientY, at: JSON.parse(JSON.stringify(cut.now)), k: perCss() / f.scale,
                  which: grabbed.length === 1 ? [Number(grabbed)] : SIDES[grabbed], pointer: e.pointerId };
      });
      h.addEventListener("pointermove", (e) => {
        if (!start || e.pointerId !== start.pointer) return;
        const dx = (e.clientX - start.x) * start.k, dy = (e.clientY - start.y) * start.k;
        for (const i of start.which) cut.now[i] = inside([start.at[i][0] + dx, start.at[i][1] + dy]);
        draw();
      });
      const end = (e) => { if (start && e.pointerId === start.pointer) start = null; };
      h.addEventListener("pointerup", end);
      h.addEventListener("pointercancel", end);
      h.addEventListener("lostpointercapture", end);
    }
    // the old desk's step buttons: a quarter of the line's height at a time, along the line and across it
    const steps = el("div", { "class": "steps" });
    const step = (which, dir, sign) => () => {
      const v = g[dir];
      for (const i of which) cut.now[i] = inside([cut.now[i][0] + sign * g.step * v[0], cut.now[i][1] + sign * g.step * v[1]]);
      draw();
    };
    const rows = [["Top", [["Taller ↑", SIDES.top, "up", 1], ["Shorter ↓", SIDES.top, "up", -1]]],
                  ["Bottom", [["Taller ↓", SIDES.bottom, "up", -1], ["Shorter ↑", SIDES.bottom, "up", 1]]],
                  ["Start", [["Longer ←", SIDES.left, "along", -1], ["Shorter →", SIDES.left, "along", 1]]],
                  ["End", [["Longer →", SIDES.right, "along", 1], ["Shorter ←", SIDES.right, "along", -1]]]];
    for (const [side, buttons] of rows) {
      const row = el("div", { "class": "step-row" });
      row.appendChild(el("span", { "class": "muted" }, side + ":"));
      for (const [words, which, dir, sign] of buttons) {
        const b = el("button", { type: "button", "class": "small", "aria-label": side + ": " + words }, words);
        b.addEventListener("click", step(which, dir, sign));
        row.appendChild(b);
      }
      steps.appendChild(row);
    }
    const undo = el("button", { type: "button", "class": "small", "aria-label": "Undo all moves" }, "Undo all moves");
    undo.addEventListener("click", () => { cut.now = card.corners.map((p) => p.slice()); draw(); });
    steps.appendChild(undo);
    fig.appendChild(steps);
    return fig;
  }

  // --- Pick the variant -----------------------------------------------------------------------------------------------
  function candidates(card, kind, ctx, node) {
    const box = el("div", { "class": "candidates" });
    const per = kind.buttons.find((b) => b.per_candidate);
    const picks = [];
    for (const c of card.candidates || []) {
      const one = el("div", { "class": "candidate" });
      if (c.picture) one.appendChild(el("img", { src: c.picture, alt: "candidate " + c.name }));
      if (c.text !== undefined && c.text !== null) one.appendChild(el("p", { "class": "reading", lang: "ka" }, c.text));
      one.appendChild(el("p", { "class": "muted" }, "reading " + c.name + (c.by ? ", by " + c.by : "")));
      let pick = null;
      const row = actionRow(per.label + " " + c.name, per.says, async () => {
        if (["done", "all"].includes(root.dataset.side) && isDone(node) && !node.dataset.editing) return;   // inert until Edit
        ctx.choice = c.name;
        if (await save(card, per, ctx, node)) {          // pressed only once the store kept the pick (finding 3)
          for (const b of picks) b.setAttribute("aria-pressed", String(b === pick));
        }
      }, { "data-choice": c.name, "aria-pressed": "false" });
      pick = row.querySelector("button");
      picks.push(pick);
      one.appendChild(row);
      box.appendChild(one);
    }
    return box;
  }

  // --- A card ----------------------------------------------------------------------------------------------------------
  const TYPED = ["text", "tag", "value"];

  function typed(kind, name) {
    return kind.buttons.some((b) => b.writes.fields.includes(name) && !(b.writes.value && name in b.writes.value));
  }

  function firstRow(form) {                   // the first field or button row of a form, kept after the rows put first
    return [...form.children].find((c) => !c.dataset.first) || null;
  }

  function render(card) {
    const kind = data.kinds[card.kind];
    if (!kind) return null;                                   // a card the page cannot render: the render test says so
    const node = el("section", { "class": "card", "data-card": card.id, "data-kind": card.kind,
                                 "data-status": card.status || "open", "data-task": card.task || "",
                                 "data-section": card.section || "" });
    const inputs = {};
    const ctx = { value: (name) => (inputs[name] ? inputs[name].value : ""), corners: () => null, choice: null,
                  // the text a reading save starts from: the hint's prefill, else typed (the owner's earlier text too)
                  origin: card.prefill && card.prefill.source !== "owner" ? "hint" : "typed" };
    node._inputs = inputs;
    node._ctx = ctx;
    if (card.status !== "message" && card.section) {
      node.appendChild(el("p", { "class": "section-label", "data-section": card.section || "" }, card.section));
    }
    node.appendChild(el("h3", { tabindex: "-1" }, card.title));
    node.appendChild(el("p", { "class": "place" }, placeText(card)));
    node.appendChild(el("p", { "class": "ask" }, kind.ask));
    if (card.mark) node.appendChild(el("p", { "class": "mark" }, card.mark + " " + card.action));
    if (card.state_text) node.appendChild(el("p", { "class": "state" }, card.state_text));
    if (card.scope) node.appendChild(el("p", { "class": "scope" }, "on the desk: " + card.scope));
    if (card.held_out) node.appendChild(el("p", { "class": "held" }, "held out of the test: " + card.held_out));
    if (card.desk_state === "not yet read") node.appendChild(el("p", { "class": "unread" }, "not yet read"));
    if (card.saved && card.answer) node.appendChild(el("p", { "class": "answer" }, "✓ " + card.answer.text));
    else if (card.done_what) node.appendChild(el("p", { "class": "answer" }, card.done_what));
    if (card.tag_saved) node.appendChild(el("p", { "class": "tag-saved" }, card.tag_saved));
    node.appendChild(el("p", { "class": "saved-now answer", "aria-live": "polite" }));
    if (card.kind === "cutfix") {
      if (card.region) node.appendChild(cutBox(card, ctx));
      if (!card.region && card.no_region) node.appendChild(el("p", { "class": "no-region" }, card.no_region));
      if (card.picture) {
        const fig = el("figure", { "class": "now" });
        fig.appendChild(sheetPicture(card.picture, card.title));
        fig.appendChild(el("figcaption", {}, "What the model reads now"));
        node.appendChild(fig);
      }
    } else if (card.picture) {
      const fig = el("figure", { "class": "line" });
      fig.appendChild(sheetPicture(card.picture, card.title));
      const hint = hintBlock(card);
      if (hint) fig.appendChild(hint);
      node.appendChild(fig);
    }
    const lc = langcheckBlock(card, inputs, ctx);
    if (lc) node.appendChild(lc);
    if (card.kind === "choice") node.appendChild(candidates(card, kind, ctx, node));
    if (card.kind === "document") {                 // the document's own lines on the desk (release 38)
      const pics = el("div", { "class": "docpics" });
      for (const p of card.pictures || []) pics.appendChild(sheetPicture(p, card.title));
      if (card.no_pictures) pics.appendChild(el("p", { "class": "muted no-pictures" }, card.no_pictures));
      node.appendChild(pics);
    }
    const form = el("form", { onsubmit: "return false" });
    for (const name of TYPED) {
      if (!typed(kind, name)) continue;
      const input = el("input", { name: name, autocomplete: "off", autocapitalize: "off", spellcheck: "false" });
      if (name === "text") {
        input.setAttribute("lang", "ka");
        if (card.prefill) input.value = card.prefill.text;
      }
      inputs[name] = input;
      let focused = false;
      input.addEventListener("focus", () => { focused = true; });
      if (name === "text") {
        input.addEventListener("input", () => {        // the text changed: a pending "??" question no longer applies
          for (const box of node.querySelectorAll(".marks-ask")) box.remove();
          ctx.asked = null;
          if (input.value === "") ctx.origin = "typed";    // emptied: what follows is typed
        });
      }
      form.appendChild(fieldRow(kind, name, input));
      if (name === "text" && readsLine(kind)) {      // the old desk's button: the mark at the cursor
        const mark = el("button", { type: "button", "class": "small", "data-insert": DOUBT,
                                    "aria-label": "Type " + DOUBT + " for a letter you cannot read" },
                        DOUBT + " a letter I cannot read");
        // on a phone a tap would move the focus to the button: keep it (and the selection) in the field
        mark.addEventListener("pointerdown", (e) => e.preventDefault());
        mark.addEventListener("click", () => {
          const end = input.value.length;    // a field never focused takes the mark at its end, not its start
          const a = focused ? (input.selectionStart ?? end) : end, b = focused ? (input.selectionEnd ?? a) : end;
          input.value = input.value.slice(0, a) + DOUBT + input.value.slice(b);
          input.focus();
          input.setSelectionRange(a + 1, a + 1);
          input.dispatchEvent(new Event("input", { bubbles: true }));     // as typing would: drops a stale question
        });
        const row = el("div", { "class": "act" });
        row.appendChild(mark);
        form.appendChild(row);
      }
      if (name === "text" && card.prefill) form.appendChild(el("p", { "class": "prefill muted" }, prefillWords(card)));
    }
    const note = el("textarea", { "class": "note", name: "note" });
    inputs.note = note;
    form.appendChild(fieldRow(kind, "note", note));
    for (const button of kind.buttons) {
      if (button.per_candidate) continue;
      if (button.writes.fields.includes("corners") && !card.region) continue;    // no place on its page: the note only
      const go = async () => {
        const picking = button.writes.value && "choice" in button.writes.value;
        if (picking) ctx.choice = button.writes.value.choice;
        if (await save(card, button, ctx, node) && picking) {
          for (const b of node.querySelectorAll("button[data-choice]")) b.setAttribute("aria-pressed", "false");
        }
      };
      const row = actionRow(button.label, button.says, async () => {
        ctx.marks = null;
        if (button.writes.collection === "answers" && ASKS.test(ctx.value("text"))) {
          ctx.asked = ctx.value("text");     // the text the question is about, kept at Save
          askMarks(node, form, async (choice) => {
            if (ctx.value("text") !== ctx.asked) { ctx.asked = null; return; }    // edited since: ask again at Save
            ctx.marks = choice;
            try { await go(); } finally { ctx.marks = null; ctx.asked = null; }
          });
          return;
        }
        await go();
      });
      // the question that finishes the card comes first (release 37: the document's script, then its optional tag)
      if (kind.done_by && (button.card || kind.card) === kind.done_by) {
        row.dataset.first = "1";
        form.insertBefore(row, firstRow(form));
      } else form.appendChild(row);
    }
    node.appendChild(form);
    if (card.status !== "message") {
      node.appendChild(el("div", { "class": "done-view" }));
      node._saved = card.answer ? { text: card.answer.text, at: card.saved_at, answer: true }
        : { text: card.done_what || "", at: card.saved_at, answer: false };
      doneView(node, card);
    }
    node.dataset.search = searchText(card, node);
    return node;
  }

  // --- Tasks, sections, one card at a time (release 37); Waiting / Done and the search (release 39) -------------------
  const TASKS = data.tasks || [];               // [task, words on its button, its card kinds]
  const SECTIONS = data.sections || [];         // the sections with cards, in the page's order (Messages apart)
  const SIDES = [["waiting", "Waiting"], ["done", "Done"], ["all", "All"]];
  const nodes = {};                             // card id -> its node
  const inSection = (node, section) => section === "All" || node.dataset.section === section;
  const isDone = (node) => node.dataset.status === "done" || node.dataset.status === "check";
  const taskOf = (task) => TASKS.find((t) => t[0] === task) || [task, "", []];
  const address = () => new URLSearchParams(location.hash.replace(/^#/, "")).toString();
  const savedAt = (id) => (nodes[id] && nodes[id]._saved && nodes[id]._saved.at) || "";
  const newestFirst = (a, b) => (savedAt(b.id) > savedAt(a.id)) - (savedAt(b.id) < savedAt(a.id));
  const byId = Object.fromEntries(data.cards.map((c) => [c.id, c]));
  const LINE_RANK = (() => {                    // line order (release 40): section in the page's order, then the
    const rank = {};                            // group (document) by name, then the chip, as the build numbers chips
    const key = (c) => [SECTIONS.indexOf(c.section), String(c.group), Number(c.chip) || 0];
    const sorted = data.cards.slice().sort((a, b) => {
      const x = key(a), y = key(b);
      return x[0] - y[0] || (x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : 0) || x[2] - y[2];
    });
    sorted.forEach((c, i) => { rank[c.id] = i; });
    return rank;
  })();
  const inLineOrder = (a, b) => LINE_RANK[a.id] - LINE_RANK[b.id];

  const nav = {
    ready: false, view: "home", side: "waiting", task: null, section: "All", list: false, query: "", queue: [],
    index: 0,
    found(node) {                               // the section and the search (as typed, never case-mapped)
      return inSection(node, nav.section) && (!nav.query || (node.dataset.search || "").includes(nav.query));
    },
    onSide(node, which) {
      const side = which || nav.side;
      return side === "all" ? node.dataset.status !== "message" : side === "done" ? isDone(node) : node.dataset.status === "open";
    },
    count(task, side) {                         // the task's cards on a side, as they stand on the page now
      return Object.values(nodes).filter((n) => n.dataset.task === task && nav.onSide(n, side) && nav.found(n)).length;
    },
    perSection(task) {                          // release 40: the task's count in each section on this side
      const out = [];
      for (const section of SECTIONS) {
        const n = Object.values(nodes).filter((node) => node.dataset.task === task && node.dataset.section === section &&
          nav.onSide(node) && (!nav.query || (node.dataset.search || "").includes(nav.query))).length;
        if (n) out.push(section + " " + n);
      }
      return out.join(" · ");
    },
    sideCount(side) {
      return Object.values(nodes).filter((n) => n.dataset.status !== "message" && nav.onSide(n, side) && nav.found(n))
        .length;
    },
    home() {                                    // the home screen's switch, buttons and counts
      const sides = document.getElementById("sides");
      sides.textContent = "";
      for (const [side, words] of SIDES) {
        const b = el("button", { type: "button", "class": "side", "data-side": side,
                                 "aria-pressed": String(side === nav.side) });
        b.appendChild(el("span", { "class": "words" }, words + " "));
        b.appendChild(el("span", { "class": "n" }, String(nav.sideCount(side))));
        b.addEventListener("click", () => nav.go({ view: "home", side: side }));
        sides.appendChild(b);
      }
      const sections = document.getElementById("sections");
      sections.textContent = "";
      for (const name of ["All"].concat(SECTIONS)) {
        const b = el("button", { type: "button", "class": "small", "data-section": name,
                                 "aria-pressed": String(name === nav.section) }, name);
        b.addEventListener("click", () => nav.go({ view: "home", section: name }));
        sections.appendChild(b);
      }
      const tasks = document.getElementById("tasks");
      tasks.textContent = "";
      for (const [task, words] of TASKS) {
        const messages = task === "messages";
        const n = messages ? null : nav.count(task);
        const live = messages || n > 0;           // a task with none on this side shows 0 and is not a button
        const item = el(live ? "button" : "span", live ? { type: "button", "class": "task" } : { "class": "task none" });
        item.dataset.task = task;
        const label = el("span", { "class": "label" });
        label.appendChild(el("span", { "class": "words" }, words));
        const per = messages || nav.section !== "All" ? "" : nav.perSection(task);
        if (per) label.appendChild(el("span", { "class": "per-section" }, per));
        item.appendChild(label);
        if (!messages) item.appendChild(el("span", { "class": "n" }, String(n)));
        if (live) item.addEventListener("click", () => nav.go({ view: "task", task: task, list: false }));
        tasks.appendChild(item);
      }
    },
    open() {                                    // the task's cards on this side: Waiting in the build's order (section
      const kinds = taskOf(nav.task)[2];        // → group → chip), Done newest save first
      const queue = data.cards.filter((c) => kinds.includes(c.kind) && nodes[c.id] &&
        (nav.task === "messages" || nav.onSide(nodes[c.id])) && nav.found(nodes[c.id]));
      if (nav.side === "all") {                 // release 40: waiting and labelled together, in line order
        queue.sort(inLineOrder);
        gather(queue.map((c) => c.id));
      } else restore();
      if (nav.side === "done") {
        queue.sort(newestFirst);
        const list = parts.done.querySelector(".cards");    // the list view shows the page's order: newest first too
        for (const c of queue) if (nodes[c.id].parentNode === list) list.appendChild(nodes[c.id]);   // a cut check
                                                // stays beside its line's card (review of release 39)
      }
      nav.queue = queue.map((c) => c.id);
      nav.index = 0;
    },
    current() { return nav.queue[nav.index]; },
    finished(node) {                            // a save finished this card: open the task's next open card (after
      if (nav.view !== "task" || nav.side === "done" || nav.list || node.dataset.card !== nav.current()) return;
      const open = (i) => nodes[nav.queue[i]].dataset.status === "open";            // the last, a skipped one)
      let next = nav.index + 1;
      while (next < nav.queue.length && !open(next)) next += 1;
      if (next >= nav.queue.length) {
        next = nav.queue.findIndex((id, i) => open(i));
        if (next < 0) next = nav.queue.length;   // none left open: "All done in this task"
      }
      nav.index = next;
      nav.show();
      nav.focus();
    },
    isOpen(i) { return i >= 0 && i < nav.queue.length && nav.onSide(nodes[nav.queue[i]]); },
    target(by) {                                // the card ‹ (-1) or Skip › (+1) opens: the nearest one still on this
      let i = nav.index + by;                   // side; Skip past the last wraps to the first other than this
      while (i >= 0 && i < nav.queue.length && !nav.isOpen(i)) i += by;
      if (by > 0 && i >= nav.queue.length) i = nav.queue.findIndex((id, k) => k !== nav.index && nav.isOpen(k));
      return i >= 0 && i < nav.queue.length ? i : null;
    },
    jump(id) {                                  // release 40: a line button opens its card (on All if not on this side)
      let i = nav.queue.indexOf(id);
      if (i < 0 && nav.side !== "all" && nodes[id] && nav.found(nodes[id])) {     // review M1: a failed tap changes nothing
        nav.go({ side: "all" });
        i = nav.queue.indexOf(id);
      }
      if (i < 0) return;
      nav.index = i;
      nav.show();
      nav.focus();
    },
    lines() {                                   // release 40: the task's lines in the shown card's section, 1..N
      const row = document.getElementById("lines");
      row.textContent = "";
      const single = nav.view === "task" && !nav.list && nav.task !== "messages";
      const shown = single ? byId[nav.current()] : null;
      const kinds = taskOf(nav.task)[2];
      const section = !shown ? null : nav.section === "All" ? shown.section : nav.section;
      const ids = !shown ? [] : data.cards.filter((c) => nodes[c.id] && kinds.includes(c.kind) &&
          c.status !== "message" && c.section === section && (!nav.query ||
          (nodes[c.id].dataset.search || "").includes(nav.query))).sort(inLineOrder).map((c) => c.id);
      row.hidden = ids.length < 2;
      if (row.hidden) return;
      const labelled = ids.filter((id) => nodes[id].dataset.status === "done").length;
      const checks = ids.filter((id) => nodes[id].dataset.status === "check").length;
      row.appendChild(el("p", { "class": "lines-title" }, section + " · " + labelled + " ✓ of " + ids.length +
                         (checks ? ", " + checks + " · (a check only if the box looks wrong)" : "") +
                         " (✓ labelled; tap a number to open it)"));
      const strip = el("div", { "class": "strip" });
      let current = null;
      ids.forEach((id, i) => {
        const b = el("button", { type: "button", "class": "small line", "data-line": id }, String(i + 1));
        if (isDone(nodes[id])) b.dataset.labelled = "1";
        if (b.dataset.labelled && nodes[id].dataset.status === "check") b.dataset.labelled = "check";   // review L3
        const mark = { "1": " ✓", check: " ·" }[b.dataset.labelled] || "";
        if (mark) b.appendChild(document.createTextNode(mark));
        b.setAttribute("aria-label", "Line " + (i + 1) + ", " + byId[id].title + ({ "1": ", labelled",
          check: ", a check only if the box looks wrong" }[b.dataset.labelled] || ", waiting"));
        if (id === shown.id) { b.setAttribute("aria-current", "true"); current = b; }
        b.addEventListener("click", () => nav.jump(id));
        strip.appendChild(b);
      });
      row.appendChild(strip);
      if (current) strip.scrollTop = current.offsetTop - (strip.clientHeight - current.offsetHeight) / 2;   // its own box
    },
    step(by) {                                  // ‹ / Skip ›: another card of the task, nothing saved
      const i = nav.target(by);
      if (i === null) return;
      nav.index = i;
      nav.show();
      nav.focus();
    },
    focus() {                                   // the new card's heading takes the focus (and the page its top)
      window.scrollTo(0, 0);
      const node = nodes[nav.current()];
      const heading = node && node.querySelector("h3");
      if (heading) heading.focus({ preventScroll: true });
    },
    show() {
      const view = nav.view, single = view === "task" && !nav.list && nav.task !== "messages";
      root.dataset.view = view;
      root.dataset.side = view === "all" ? "" : nav.side;
      if (!(view === "task" && nav.side === "all")) restore();
      document.getElementById("home").hidden = view !== "home";
      document.getElementById("bar").hidden = view !== "task";
      document.getElementById("find").hidden = view === "all";
      document.getElementById("all-head").hidden = view !== "all";
      for (const h of root.querySelectorAll(".part > h2")) h.hidden = view !== "all";
      const queued = new Set(nav.queue);
      for (const [id, node] of Object.entries(nodes)) {
        node.hidden = !(view === "all" || (view === "task" && (single ? id === nav.current() : queued.has(id))));
      }
      const words = taskOf(nav.task)[1] + (nav.side === "done" ? " · Done" : nav.side === "all" ? " · All" : "");
      document.getElementById("task-title").textContent = words + (nav.section === "All" ? "" : " · " + nav.section);
      const position = document.getElementById("position");
      position.hidden = !(single && nav.current());
      position.textContent = single && nav.current() ? (nav.index + 1) + " of " + nav.queue.length : "";
      const prev = document.getElementById("prev"), skip = document.getElementById("skip");
      prev.hidden = skip.hidden = !(single && nav.current());
      prev.disabled = nav.target(-1) === null;
      skip.disabled = nav.target(1) === null;
      const sw = document.getElementById("list-switch");
      sw.hidden = view !== "task" || nav.task === "messages";
      sw.textContent = nav.list ? "One at a time" : "List";
      const end = document.getElementById("end");
      end.hidden = !(single && !nav.current());
      end.textContent = nav.side === "done" ? "No more done cards in this task. Tap ‹ Tasks for the others."
        : "All done in this task. Tap ‹ Tasks for the others.";
      nav.lines();
      if (view === "home") nav.home();
    },
    hash() {
      const view = nav.view, side = nav.side === "waiting" ? {} : { side: nav.side };
      const p = view === "task"
        ? Object.assign({ task: nav.task, section: nav.section }, side, nav.list ? { list: "1" } : {})
        : view === "home" ? Object.assign(nav.section === "All" ? {} : { section: nav.section }, side)
        : { view: view, section: nav.section };
      return new URLSearchParams(p).toString();
    },
    go(next, fromAddress) {
      const before = [nav.view, nav.task, nav.section, nav.list, nav.side, nav.query];
      Object.assign(nav, next);
      const now = [nav.view, nav.task, nav.section, nav.list, nav.side, nav.query];
      if (nav.view === "task" && (before[0] !== "task" || now.some((v, i) => i > 0 && v !== before[i]))) nav.open();
      nav.show();
      if (!fromAddress && address() !== nav.hash()) {
        try { location.hash = nav.hash(); } catch (e) { /* the host keeps the address: the page still works */ }
      }
    },
    fromAddress() {                             // the view the page address names (a reload keeps the choice)
      const p = new URLSearchParams(location.hash.replace(/^#/, ""));
      const section = SECTIONS.includes(p.get("section")) ? p.get("section") : "All";
      const side = p.get("side") === "done" || p.get("view") === "done" ? "done"     // #view=done: before 39
        : p.get("side") === "all" ? "all" : "waiting";
      const task = p.get("task");
      if (task && TASKS.some((t) => t[0] === task)) {
        return { view: "task", task: task, section: section, side: side, list: p.get("list") === "1" };
      }
      if (p.get("view") === "all") return { view: "all", section: section, side: side };
      return { view: "home", section: section, side: side };
    },
  };

  // --- The page --------------------------------------------------------------------------------------------------------
  const root = document.getElementById("desk");
  root.appendChild(el("p", { "class": "counts" },
    "needs your action: " + data.counts["needs your action"] + "; not yet read: " + data.counts["not yet read"] +
    ((data.counts.top || []).length ? "; " + data.counts.top.join("; ") : "")));
  const find = el("div", { id: "find", "class": "find" });
  const search = el("input", { id: "search", type: "search", autocomplete: "off", autocapitalize: "off",
                               spellcheck: "false", "aria-label": "Search: a line's name or a text on its card",
                               placeholder: "Search: a line's name or text" });
  search.addEventListener("input", () => nav.go({ query: search.value.normalize("NFC").trim() }, true));
  find.appendChild(search);
  root.appendChild(find);
  const home = el("section", { id: "home", "class": "home" });
  home.appendChild(el("div", { id: "sides", "class": "sides", role: "group", "aria-label": "Waiting or done" }));
  home.appendChild(el("h2", {}, "Tasks"));
  home.appendChild(el("div", { id: "sections", "class": "sections", role: "group", "aria-label": "Section" }));
  home.appendChild(el("div", { id: "tasks", "class": "tasks" }));
  const more = el("div", { "class": "act" });
  const showAll = el("button", { type: "button", id: "show-all", "class": "small" }, "All cards in one list");
  showAll.addEventListener("click", () => nav.go({ view: "all" }));
  more.appendChild(showAll);
  home.appendChild(more);
  root.appendChild(home);
  const bar = el("div", { id: "bar", "class": "bar" });
  const back = el("button", { type: "button", id: "back", "class": "small" }, "‹ Tasks");
  back.addEventListener("click", () => nav.go({ view: "home", list: false }));
  bar.appendChild(back);
  bar.appendChild(el("span", { id: "task-title", "class": "task-title" }));
  bar.appendChild(el("span", { id: "position", "class": "position", "aria-live": "polite" }));
  const prev = el("button", { type: "button", id: "prev", "class": "small", "aria-label": "The card before" }, "‹");
  prev.addEventListener("click", () => nav.step(-1));
  bar.appendChild(prev);
  const skip = el("button", { type: "button", id: "skip", "class": "small", "aria-label": "Skip this card" }, "Skip ›");
  skip.addEventListener("click", () => nav.step(1));
  bar.appendChild(skip);
  const listSwitch = el("button", { type: "button", id: "list-switch", "class": "small" }, "List");
  listSwitch.addEventListener("click", () => nav.go({ list: !nav.list }));
  bar.appendChild(listSwitch);
  root.appendChild(bar);
  root.appendChild(el("div", { id: "lines", "class": "lines", role: "group", "aria-label": "The lines of this section",
                               hidden: "" }));
  root.appendChild(el("p", { id: "end", "class": "end" }, "All done in this task. Tap ‹ Tasks for the others."));
  const head = el("div", { id: "all-head" });
  const tallies = el("div", { id: "tally", "class": "tally" });
  for (const [status, words] of [["open", "to do"], ["done", "done"], ["check", "cut checks, only if a box looks wrong"]]) {
    const chip = el("span", { "class": "chip " + status, "data-tally": status });
    chip.appendChild(el("span", { "class": "n" }, "0"));
    chip.appendChild(document.createTextNode(" " + words));
    tallies.appendChild(chip);
  }
  head.appendChild(tallies);
  head.appendChild(el("p", { id: "by-kind", "class": "muted" }));
  root.appendChild(head);
  for (const part of ["open", "done", "messages"]) {
    const section = el("section", { "class": "part", "data-part": part });
    section.appendChild(el("h2", {}, PART_TITLES[part]));
    section.appendChild(el("div", { "class": "cards" }));
    parts[part] = section;
    root.appendChild(section);
  }
  parts.all = el("section", { "class": "part", "data-part": "all" });   // the All side's list (release 40): no heading
  parts.all.appendChild(el("div", { "class": "cards" }));
  root.appendChild(parts.all);
  for (const card of data.cards) {
    const node = render(card);
    if (node) {
      nodes[card.id] = node;
      parts[card.part || "open"].querySelector(".cards").appendChild(node);
    }
  }
  tally();
  nav.ready = true;
  nav.go(nav.fromAddress(), true);
  window.addEventListener("hashchange", () => {   // the browser's back and forward: the view the address names
    if (address() !== nav.hash()) nav.go(nav.fromAddress(), true);
  });
  window.__deskReady = true;
})();
