// The desk page's store (release 31): shipped in the package and published as built, never added by hand.
// Every save is added to "<collection>_log" first (a log that only grows), then set as the current record of
// "<collection>" (doc id: the key, URI-encoded); each record is {kind, collection, key, at, fields}, the shape the
// ledger's export reader takes. A store that is absent or refuses says NOT SAVED on the page; "unavailable" is retried
// once. A store given before this file (the render and save tests' recorder) is left as it is.
(function () {
  "use strict";
  if (window.deskStore) return;
  const banner = document.getElementById("store-state");
  let saves = 0;
  function say(state, text) {
    if (!banner) return;
    banner.dataset.state = state;
    banner.className = "store-state " + state;
    banner.textContent = text;
  }
  say("connecting", "Connecting to the store…");
  let dbPromise = null;
  function db() {
    if (!dbPromise) {
      dbPromise = (window.claude && typeof window.claude.use === "function")
        ? Promise.resolve(window.claude.use("db")).catch(() => null) : Promise.resolve(null);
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
      if (e && e.code === "unavailable") {
        await new Promise((r) => setTimeout(r, 300 + Math.random() * 300));
        return await write();
      }
      throw e;
    }
  }
  async function connected() {
    const found = await db();
    if (!found) {
      say("failed", "NOT SAVED: this page is not connected to its store. Open it signed in at claude.ai and save again.");
      throw new Error("no store");
    }
    return found;
  }
  function failed(e, save) {
    say("failed", "NOT SAVED (" + ((e && e.code) || "error") + "): " + save.key +
                  " was not kept. Try once more; if it repeats, write it in a note or tell Claude.");
    throw e;
  }
  window.deskStore = {
    log: async (save) => {
      say("saving", "Saving " + save.key + "…");
      const found = await connected();
      try { await once(() => found.collection(save.collection + "_log").add(save)); }
      catch (e) { failed(e, save); }
    },
    current: async (save) => {
      const found = await connected();
      try { await once(() => found.collection(save.collection).doc(encodeURIComponent(save.key)).set(save)); }
      catch (e) { failed(e, save); }
      saves += 1;
      say("saved", "Saved: " + save.key + " (" + saves + " this visit).");
    },
  };
})();
