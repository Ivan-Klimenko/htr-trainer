// The desk for named lines. Every card names its line by the line's whole id; every save is ONE record
// {kind, collection, key, at, fields} handed to the store's record() and never changed: the page keeps no other state.
// The store is the one the publisher provides as window.deskStore = {record: async (save) => ..., list: async () => [...]};
// without one, saves are kept in the page only (window.__deskSaves) and the page says so.
// A cut is the line's own frame, four corners in the page's pixels: the side buttons move a side's two corners by a
// quarter of the frame's height (top and bottom along the frame's normal, left and right along its baseline); the
// outline is drawn as a polygon; the save is fields.corners, whole page pixels, no box and no unit.
(function () {
  "use strict";
  const data = JSON.parse(document.getElementById("desk-data").textContent);
  const SVG = "http://www.w3.org/2000/svg";
  const local = [];
  const store = window.deskStore || {
    record: async (save) => { local.push(save); window.__deskSaves = local; },
    list: async () => local.slice(),
  };

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  async function save(card, collection, fields, said, words) {
    // every save names the hints' version the page was built with (null when it named none)
    const record = { kind: card.kind, collection: collection, key: card.key, at: new Date().toISOString(),
                     fields: Object.assign({}, fields, { hint_v: data.hint_v === undefined ? null : data.hint_v }) };
    await store.record(record);
    said.textContent = words || ("saved: " + collection);
  }

  // --- the frame: four corners, the step, the moves -------------------------------------------------------------
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
  const add = (a, b, k) => [a[0] + k * b[0], a[1] + k * b[1]];
  const unit = (v) => { const n = Math.hypot(v[0], v[1]) || 1; return [v[0] / n, v[1] / n]; };

  function geometry(corners) {                          // tl, tr, br, bl
    const u = unit(sub(corners[1], corners[0]));        // along the baseline
    const up = [u[1], -u[0]];                           // the frame's normal, away from the line on the top side
    const d = sub(corners[3], corners[0]);
    const height = Math.abs(d[0] * up[0] + d[1] * up[1]);
    return { u: u, up: up, step: Math.round(height / 4) };
  }

  const MOVES = {                                       // side: [corner indices, direction, sign for "out"]
    top: [[0, 1], "up", 1], bottom: [[2, 3], "up", -1], left: [[0, 3], "u", -1], right: [[1, 2], "u", 1],
  };

  function points(card, corners, size) {                 // the polygon in the picture's pixels
    if (!corners) return "0,0 " + size[0] + ",0 " + size[0] + "," + size[1] + " 0," + size[1];
    const f = card.frame;
    return corners.map((p) => ((p[0] - f.left) * f.scale).toFixed(1) + "," + ((p[1] - f.top) * f.scale).toFixed(1))
      .join(" ");
  }

  function picture(card, src, withOutline) {
    const wrap = el("div", { "class": "frame" });
    const img = el("img", { src: src, alt: card.line });
    wrap.appendChild(img);
    if (!withOutline) return { wrap: wrap };
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("class", "overlay");
    svg.setAttribute("preserveAspectRatio", "none");
    const polygon = document.createElementNS(SVG, "polygon");
    polygon.setAttribute("class", "outline");
    svg.appendChild(polygon);
    wrap.appendChild(svg);
    const state = { size: [1, 1] };
    const draw = (corners) => polygon.setAttribute("points", points(card, corners, state.size));
    img.addEventListener("load", () => {
      state.size = [img.naturalWidth, img.naturalHeight];
      svg.setAttribute("viewBox", "0 0 " + img.naturalWidth + " " + img.naturalHeight);
      if (!card.corners) draw(null);
    });
    return { wrap: wrap, draw: draw };
  }

  function cutControls(card, form, draw, said) {
    const original = card.corners.map((p) => p.slice());
    let corners = original.map((p) => p.slice());
    const g = geometry(original);
    const rounded = (cs) => cs.map((p) => [Math.round(p[0]), Math.round(p[1])]);
    const same = () => JSON.stringify(rounded(corners)) === JSON.stringify(rounded(original));
    const saveCut = el("button", { type: "button", "data-label": "Save cut" }, "Save cut");
    const refresh = () => { draw(corners); saveCut.disabled = same(); };
    for (const side of ["top", "bottom", "left", "right"]) {
      for (const way of ["out", "in"]) {
        const label = side + ": " + way;
        const b = el("button", { type: "button", "data-label": label }, label);
        b.addEventListener("click", () => {
          const [which, dir, outSign] = MOVES[side];
          const k = (way === "out" ? outSign : -outSign) * g.step;
          for (const i of which) corners[i] = add(corners[i], g[dir], k);
          refresh();
        });
        form.appendChild(b);
      }
    }
    const back = el("button", { type: "button", "data-label": "back to the cutter's box" }, "back to the cutter's box");
    back.addEventListener("click", () => { corners = original.map((p) => p.slice()); refresh(); });
    form.appendChild(back);
    saveCut.addEventListener("click", () => save(card, "cuts", { corners: rounded(corners), on_cut: card.cut }, said,
                                                 data.saved_words));
    form.appendChild(saveCut);
    refresh();
  }

  function render(card) {
    const node = el("section", { "class": "card", "data-card": card.id, "data-kind": card.kind });
    node.appendChild(el("h3", {}, card.line));
    if (card.why) node.appendChild(el("p", { "class": "why" }, card.why));
    node.appendChild(el("p", { "class": "reason" }, card.reason));
    let draw = null;
    if (card.pictures) {                                 // two pictures, one under the other, labelled
      card.pictures.forEach((p, i) => {
        const fig = el("figure", {});
        const made = picture(card, p.picture, i === 0);
        if (i === 0) { draw = made.draw; }
        fig.appendChild(made.wrap);
        fig.appendChild(el("figcaption", {}, p.label));
        node.appendChild(fig);
      });
    } else {
      const made = picture(card, card.picture, true);
      draw = made.draw;
      node.appendChild(made.wrap);
    }
    if (card.corners) draw(card.corners);
    node.appendChild(el("p", { "class": "text" }, card.text === null || card.text === undefined
      ? "no text yet" : "text: " + card.text));
    if (card.question) node.appendChild(el("p", { "class": "question" }, card.question));
    for (const c of card.candidates || []) node.appendChild(el("p", { "class": "candidate" }, c.line || c.line_id));
    node.appendChild(el("p", { "class": "on-save" }, "when you save: " + card.on_save));
    const said = el("p", { "class": "saved" });
    const form = el("form", { onsubmit: "return false" });
    const button = (label, collection, fields) => {
      const b = el("button", { type: "button", "data-label": label }, label);
      b.addEventListener("click", () => save(card, collection, fields(), said));
      form.appendChild(b);
    };
    if (card.kind === "cut fix") {
      if (card.corners) cutControls(card, form, draw, said);
      // a suggested text (a machine's reading) only fills the field; it is the owner's text once they press Save text,
      // and the save keeps the suggestion it was shown apart from what was saved
      const suggested = card.suggested_text === undefined ? null : card.suggested_text;
      // a line with the owner's text keeps it in the field; the suggestion stands beside it and goes into the field only
      // when "use this" is pressed (which saves nothing and is not typing); without the owner's text it fills the field
      const owned = card.text !== null && card.text !== undefined;
      const text = el("input", { name: "text", value: owned ? card.text : (suggested !== null ? suggested : "") });
      let edited = false;
      text.addEventListener("input", () => { edited = true; });
      form.appendChild(text);
      if (owned && suggested !== null) {
        const beside = el("p", { "class": "suggested" }, "Suggested: " + suggested + " ");
        const use = el("button", { type: "button", "data-label": "use this" }, "use this");
        use.addEventListener("click", () => { text.value = suggested; });
        beside.appendChild(use);
        form.appendChild(beside);
      }
      for (const reading of card.readings || []) form.appendChild(readingLine(reading, "reading", "mark", null));
      if (card.not_in_dictionary) {
        form.appendChild(readingLine({ label: "not in the dictionary", text: card.dictionary_text,
                                       marks: card.not_in_dictionary }, "dictionary", "not-in-dictionary",
                                     "not in the dictionary"));
      }
      button("Save text", "answers", () => {
        const f = { text: text.value, cut: card.cut, edited: edited,
                    suggestion_used: suggested !== null && text.value === suggested };
        if (suggested !== null) f.suggested_text = suggested;
        return f;
      });
    } else {
      for (const option of card.options) {
        button(option.name, "choices", () => {
          const f = { question: card.question_name, choice: option.name, on_cut: card.cut };
          if (card.candidates) f.candidates = card.candidates.map((c) => c.line_id);
          return f;
        });
      }
    }
    const note = el("textarea", { "class": "note", name: "note" });
    form.appendChild(note);
    button("Save note", "notes", () => ({ note: note.value }));
    node.appendChild(form);
    node.appendChild(said);
    return node;
  }

  // a reading with its marked spans: <p class="reading"><span class="reader">main</span> text with <mark>s</p>
  function readingLine(reading, cls, markClass, title) {
    const node = el("p", { "class": cls, "data-reader": reading.reader || "" });
    node.appendChild(el("span", { "class": "reader" }, reading.label));
    node.appendChild(document.createTextNode(" "));
    const spans = (reading.marks || []).slice().sort((a, b) => a[0] - b[0]);
    let at = 0;
    for (const [start, end] of spans) {
      if (start > at) node.appendChild(document.createTextNode(reading.text.slice(at, start)));
      const attrs = markClass === "mark" ? {} : { "class": markClass, title: title };
      node.appendChild(el("mark", attrs, reading.text.slice(start, end)));
      at = end;
    }
    if (at < reading.text.length) node.appendChild(document.createTextNode(reading.text.slice(at)));
    return node;
  }

  function groupHeading(id) {
    const g = data.groups[id];
    const node = el("section", { "class": "group", "data-group": id });
    node.appendChild(el("h2", {}, g.title));
    node.appendChild(el("img", { src: g.old_picture, alt: g.title }));
    node.appendChild(el("p", { "class": "instruction" }, g.instruction));
    return node;
  }

  const root = document.getElementById("desk");
  if (!window.deskStore) root.appendChild(el("p", { "class": "no-store" }, "not connected to a store: saves stay on this page"));
  const shown = new Set();
  for (const card of data.cards) {
    if (card.group && !shown.has(card.group)) { shown.add(card.group); root.appendChild(groupHeading(card.group)); }
    root.appendChild(render(card));
  }
  window.__deskReady = true;
})();
