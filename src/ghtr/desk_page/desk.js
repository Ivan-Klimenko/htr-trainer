// The desk page (level 1: the minimal template). It renders every card of the built desk from the data embedded in
// the page and saves through one function: first to the log that only grows, then to the current record.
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

  async function save(card, button, form) {
    const box = form.closest(".card");
    try {
      await saveRecord(card, button, form);
      if (box) { box.dataset.saved = new Date().toISOString(); delete box.dataset.failed; }
    } catch (e) {
      if (box) { box.dataset.failed = (e && (e.code || e.message)) || "error"; delete box.dataset.saved; }
    }
  }

  async function saveRecord(card, button, form) {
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
    if (card.scope) box.appendChild(el("p", { "class": "scope" }, "on the desk: " + card.scope));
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
    "needs your action: " + data.counts["needs your action"] + "; not yet read: " + data.counts["not yet read"] +
    (data.counts["not on the desk text"] ? "; " + data.counts["not on the desk text"] : "")));
  for (const card of data.cards) {
    const node = render(card);
    if (node) root.appendChild(node);
  }
  window.__deskReady = true;
})();
