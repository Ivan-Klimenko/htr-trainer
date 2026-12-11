// The desk page's store (release 31): shipped in the package and published as built, never added by hand.
// Every save is added to "<collection>_log" first (a log that only grows), then set as the current record of
// "<collection>" (doc id: the key, URI-encoded); each record is {kind, collection, key, at, fields}, the shape the
// ledger's export reader takes. A store that is absent, throws or refuses says NOT SAVED on the page; "unavailable" is
// retried once, never twice. A failure stays on the page until the owner dismisses it (a later good save does not hide
// it). A store given before this file (the render and save tests' recorder) is left as it is.
(function () {
  "use strict";
  if (window.deskStore) return;
  const banner = document.getElementById("store-state");
  const failures = [];
  let saves = 0, base = ["connecting", "Connecting to the store…"];
  function show() {
    if (!banner) return;
    let state = base[0], text = base[1];
    if (failures.length) {
      state = "failed";
      text = "NOT SAVED: " + failures.map((f) => f.key + " (" + f.code + ")").join("; ") +
             ". Save these again; if it repeats, write it in a note or tell Claude.";
    }
    banner.dataset.state = state;
    banner.className = "store-state " + state;
    banner.textContent = text;
    if (failures.length) {
      const b = document.createElement("button");
      b.type = "button"; b.id = "store-dismiss"; b.textContent = "I have seen this";
      b.addEventListener("click", () => { failures.length = 0; show(); });
      banner.appendChild(document.createTextNode(" "));
      banner.appendChild(b);
    }
  }
  function say(state, text) { base = [state, text]; show(); }
  show();
  let dbPromise = null;
  function db() {
    if (!dbPromise) {
      let asked = null;
      try {                                   // a use() that throws at once is a store that is not there
        asked = (window.claude && typeof window.claude.use === "function") ? window.claude.use("db") : null;
      } catch (e) { asked = null; }
      dbPromise = Promise.resolve(asked).catch(() => null);
    }
    return dbPromise;
  }
  db().then((found) => {
    if (found) say("connected", "Connected to the store: your saves are kept.");
    else say("absent", "Not connected to the store: nothing you save here is kept (NOT SAVED). " +
                       "Open this page signed in at claude.ai.");
  });
  async function once(write) {
    try { return await write(); }
    catch (e) {
      if (e && e.code === "unavailable") {               // retried once; a second "unavailable" fails
        await new Promise((r) => setTimeout(r, 300 + Math.random() * 300));
        return await write();
      }
      throw e;
    }
  }
  function failed(save, e) {
    failures.push({ key: save.key, code: (e && e.code) || (e && e.message) || "error" });
    show();
    throw e;
  }
  async function connected(save) {
    const found = await db();
    if (!found) failed(save, { code: "not connected to its store" });
    return found;
  }
  window.deskStore = {
    log: async (save) => {
      say("saving", "Saving " + save.key + "…");
      const found = await connected(save);
      try { await once(() => found.collection(save.collection + "_log").add(save)); }
      catch (e) { failed(save, e); }
    },
    current: async (save) => {
      const found = await connected(save);
      try { await once(() => found.collection(save.collection).doc(encodeURIComponent(save.key)).set(save)); }
      catch (e) { failed(save, e); }
      saves += 1;
      say("saved", "Saved: " + save.key + " (" + saves + " this visit).");
    },
  };
})();
