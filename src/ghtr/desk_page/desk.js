// The desk page (release 36: the full page). It renders every card of the built desk from the data embedded in the
// page and saves through one function: first to the log that only grows, then to the current record. Every card asks
// in plain words, labels every field and says beside each button what it writes. Open cards come first, done ones
// after, with tallies at the top; a card saved here moves to done and shows what was saved. The cut fix is a box drawn
// over the line's page region: its corners and edges are dragged by mouse or touch (pointer events), and "Save cut"
// writes four corners in whole page pixels with the cut they were made on. A choice card shows the candidates side by
// side; one tap picks and the save names the choice.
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
    const record = { kind: card.kind, collection: button.writes.collection, key: card.card + "/" + card.about,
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

  // -> true when the store kept the save. A failed save never looks kept: the card goes back to open (also one that
  // was done) and says NOT SAVED (release 36 review, finding 3).
  async function save(card, button, ctx, node) {
    try {
      const record = await saveRecord(card, button, ctx);
      node.dataset.saved = record.at;
      delete node.dataset.failed;
      node.querySelector(".saved-now").textContent = said(record, button);
      if (record.collection !== "notes" && card.status !== "message") moveToDone(node);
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

  function moveToDone(node) {
    node.dataset.status = "done";
    const list = parts.done.querySelector(".cards");
    list.insertBefore(node, list.firstChild);
    tally();
  }

  function moveToOpen(node) {
    if (node.dataset.status === "open") return;
    node.dataset.status = "open";
    const list = parts.open.querySelector(".cards");
    list.insertBefore(node, list.firstChild);
    tally();
  }

  function tally() {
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
    const inside = (p) => {                            // a corner stays on the region's picture, so on the page
      if (!img.naturalWidth) return p;
      const right = f.left + (img.naturalWidth - 1) / f.scale, bottom = f.top + (img.naturalHeight - 1) / f.scale;
      return [Math.min(Math.max(p[0], f.left), right), Math.min(Math.max(p[1], f.top), bottom)];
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
    const shown = () => { svg.setAttribute("viewBox", "0 0 " + img.naturalWidth + " " + img.naturalHeight); draw(); };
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

  function render(card) {
    const kind = data.kinds[card.kind];
    if (!kind) return null;                                   // a card the page cannot render: the render test says so
    const node = el("section", { "class": "card", "data-card": card.id, "data-kind": card.kind,
                                 "data-status": card.status || "open" });
    const inputs = {};
    const ctx = { value: (name) => (inputs[name] ? inputs[name].value : ""), corners: () => null, choice: null };
    node.appendChild(el("h3", {}, card.title));
    node.appendChild(el("p", { "class": "place" }, placeText(card)));
    node.appendChild(el("p", { "class": "ask" }, kind.ask));
    if (card.mark) node.appendChild(el("p", { "class": "mark" }, card.mark + " " + card.action));
    if (card.state_text) node.appendChild(el("p", { "class": "state" }, card.state_text));
    if (card.scope) node.appendChild(el("p", { "class": "scope" }, "on the desk: " + card.scope));
    if (card.held_out) node.appendChild(el("p", { "class": "held" }, "held out of the test: " + card.held_out));
    if (card.desk_state === "not yet read") node.appendChild(el("p", { "class": "unread" }, "not yet read"));
    if (card.saved && card.answer) node.appendChild(el("p", { "class": "answer" }, "✓ " + card.answer.text));
    else if (card.done_what) node.appendChild(el("p", { "class": "answer" }, card.done_what));
    node.appendChild(el("p", { "class": "saved-now answer", "aria-live": "polite" }));
    if (card.kind === "cutfix") {
      if (card.region) node.appendChild(cutBox(card, ctx));
      if (!card.region && card.no_region) node.appendChild(el("p", { "class": "no-region" }, card.no_region));
      if (card.picture) {
        const fig = el("figure", { "class": "now" });
        fig.appendChild(el("img", { src: card.picture, alt: card.title }));
        fig.appendChild(el("figcaption", {}, "What the model reads now"));
        node.appendChild(fig);
      }
    } else if (card.picture) {
      const fig = el("figure", { "class": "line" });
      fig.appendChild(el("img", { src: card.picture, alt: card.title }));
      const hint = hintBlock(card);
      if (hint) fig.appendChild(hint);
      node.appendChild(fig);
    }
    if (card.kind === "choice") node.appendChild(candidates(card, kind, ctx, node));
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
      form.appendChild(actionRow(button.label, button.says, async () => {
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
      }));
    }
    node.appendChild(form);
    return node;
  }

  // --- The page --------------------------------------------------------------------------------------------------------
  const root = document.getElementById("desk");
  root.appendChild(el("p", { "class": "counts" },
    "needs your action: " + data.counts["needs your action"] + "; not yet read: " + data.counts["not yet read"] +
    ((data.counts.top || []).length ? "; " + data.counts.top.join("; ") : "")));
  const tallies = el("div", { id: "tally", "class": "tally" });
  for (const [status, words] of [["open", "to do"], ["done", "done"], ["check", "cut checks, only if a box looks wrong"]]) {
    const chip = el("span", { "class": "chip " + status, "data-tally": status });
    chip.appendChild(el("span", { "class": "n" }, "0"));
    chip.appendChild(document.createTextNode(" " + words));
    tallies.appendChild(chip);
  }
  root.appendChild(tallies);
  root.appendChild(el("p", { id: "by-kind", "class": "muted" }));
  for (const part of ["open", "done", "messages"]) {
    const section = el("section", { "class": "part", "data-part": part });
    section.appendChild(el("h2", {}, PART_TITLES[part]));
    section.appendChild(el("div", { "class": "cards" }));
    parts[part] = section;
    root.appendChild(section);
  }
  for (const card of data.cards) {
    const node = render(card);
    if (node) parts[card.part || "open"].querySelector(".cards").appendChild(node);
  }
  tally();
  window.__deskReady = true;
})();
