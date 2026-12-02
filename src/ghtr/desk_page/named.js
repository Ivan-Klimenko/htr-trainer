// The desk for named lines. Every card names its line by the line's whole id; every save is ONE record
// {kind, collection, key, at, fields} handed to the store's record() and never changed: the page keeps no other state.
// The store is the one the publisher provides as window.deskStore = {record: async (save) => ..., list: async () => [...]};
// without one, saves are kept in the page only (window.__deskSaves) and the page says so.
(function () {
  "use strict";
  const data = JSON.parse(document.getElementById("desk-data").textContent);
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

  async function save(card, collection, fields, said) {
    const record = { kind: card.kind, collection: collection, key: card.key, at: new Date().toISOString(),
                     fields: fields };
    await (store.record ? store.record(record) : store.current(record));
    said.textContent = "saved: " + collection + " " + new Date().toLocaleTimeString();
  }

  function frame(card) {
    const wrap = el("div", { "class": "frame" });
    const img = el("img", { src: card.picture, alt: card.line });
    wrap.appendChild(img);
    const box = el("div", { "class": "box", "data-box": JSON.stringify(card.box) });
    img.addEventListener("load", () => {
      const s = img.clientWidth / img.naturalWidth || 1;
      box.style.left = card.box[0] * s + "px"; box.style.top = card.box[1] * s + "px";
      box.style.width = (card.box[2] - card.box[0]) * s + "px"; box.style.height = (card.box[3] - card.box[1]) * s + "px";
    });
    wrap.appendChild(box);
    return wrap;
  }

  function render(card) {
    const node = el("section", { "class": "card", "data-card": card.id, "data-kind": card.kind });
    node.appendChild(el("h3", {}, card.line));
    node.appendChild(el("p", { "class": "reason" }, card.reason));
    node.appendChild(frame(card));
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
      const text = el("input", { name: "text", value: card.text || "" });
      if (card.frame) {                                  // the box in the picture's pixels -> the page's pixels
        const corners = el("input", { name: "box", value: JSON.stringify(card.box) });
        form.appendChild(corners);
        const f = card.frame;
        button("Save cut", "cuts", () => ({
          box: JSON.parse(corners.value).map((v, i) => Math.round(v / f.scale + (i % 2 ? f.top : f.left))),
          on_cut: card.cut }));
      }
      form.appendChild(text);
      button("Save text", "answers", () => ({ text: text.value, cut: card.cut }));
    } else {
      for (const option of card.options) {
        const fields = () => {
          const f = { question: card.question_name, choice: option.name, on_cut: card.cut };
          if (card.candidates) f.candidates = card.candidates.map((c) => c.line_id);
          return f;
        };
        button(option.name, "choices", fields);
      }
    }
    const note = el("textarea", { "class": "note", name: "note" });
    form.appendChild(note);
    button("Save note", "notes", () => ({ note: note.value }));
    node.appendChild(form);
    node.appendChild(said);
    return node;
  }

  const root = document.getElementById("desk");
  if (!window.deskStore) root.appendChild(el("p", { "class": "no-store" }, "not connected to a store: saves stay on this page"));
  for (const card of data.cards) root.appendChild(render(card));
  window.__deskReady = true;
})();
