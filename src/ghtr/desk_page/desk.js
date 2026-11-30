// The desk page (level 1: the minimal template). It renders every card of the built desk from the data embedded in
// the page and saves through one function: first to the log that only grows, then to the current record.
(function () {
  "use strict";
  const data = JSON.parse(document.getElementById("desk-data").textContent);
  const store = window.deskStore || {
    log: async (save) => { (window.__deskLog = window.__deskLog || []).push(save); },
    current: async (save) => { (window.__deskCurrent = window.__deskCurrent || {})[save.collection + ":" + save.key] = save; },
  };

  async function save(card, button, form) {
    const fields = Object.assign({}, button.writes.value || {});
    for (const name of button.writes.fields) {
      if (name in fields) continue;
      const input = form.querySelector('[name="' + name + '"]');
      fields[name] = input ? input.value : (name === "cut" ? card.cut : "");
    }
    const record = { kind: card.kind, collection: button.writes.collection, key: card.card + "/" + card.about,
                     at: new Date().toISOString(), fields: fields };
    await store.log(record);        // every owner save is logged first ...
    await store.current(record);    // ... and only then becomes current
  }

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function render(card) {
    const kind = data.kinds[card.kind];
    if (!kind) return null;                                   // a card the page cannot render: the render test says so
    const box = el("section", { "class": "card", "data-card": card.id, "data-kind": card.kind });
    box.appendChild(el("h3", {}, card.title));
    box.appendChild(el("p", { "class": "place" }, card.place));
    if (card.mark) box.appendChild(el("p", { "class": "mark" }, card.mark + " " + card.action));
    if (card.state_text) box.appendChild(el("p", { "class": "state" }, card.state_text));
    if (card.held_out) box.appendChild(el("p", { "class": "held" }, "held out of the test: " + card.held_out));
    if (card.desk_state === "not yet read") box.appendChild(el("p", { "class": "unread" }, "not yet read"));
    if (card.saved && card.answer) box.appendChild(el("p", { "class": "answer" }, "✓ " + card.answer.text));
    else if (card.saved) box.appendChild(el("p", { "class": "answer" }, "✓ saved"));
    if (card.picture) box.appendChild(el("img", { src: card.picture, alt: card.title }));
    if (card.hint) box.appendChild(el("p", { "class": "hint" },
      card.hint.status ? "hint: " + card.hint.status : "hint: " + card.hint.text));
    const form = el("form", { onsubmit: "return false" });
    const needsText = kind.buttons.some((b) => b.writes.fields.includes("text"));
    if (needsText) form.appendChild(el("input", { name: "text", value: card.prefill ? card.prefill.text : "" }));
    if (kind.buttons.some((b) => b.writes.fields.includes("value"))) form.appendChild(el("input", { name: "value" }));
    if (kind.buttons.some((b) => b.writes.fields.includes("tag"))) form.appendChild(el("input", { name: "tag" }));
    if (kind.buttons.some((b) => b.writes.fields.includes("corners"))) form.appendChild(el("input", { name: "corners" }));
    form.appendChild(el("textarea", { "class": "note", name: "note" }));
    for (const button of kind.buttons) {
      const b = el("button", { type: "button", "data-label": button.label }, button.label);
      b.addEventListener("click", () => save(card, button, form));
      form.appendChild(b);
    }
    box.appendChild(form);
    return box;
  }

  const root = document.getElementById("desk");
  root.appendChild(el("p", { "class": "counts" },
    "needs your action: " + data.counts["needs your action"] + "; not yet read: " + data.counts["not yet read"]));
  for (const card of data.cards) {
    const node = render(card);
    if (node) root.appendChild(node);
  }
  window.__deskReady = true;
})();
