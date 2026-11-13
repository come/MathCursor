// MathCursor: capturing mathematical intent from linear keyboard input.
// Copyright (C) 2026  Côme de Percin
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

// Chargeur du moteur MathCursor compilé en WASM (crate rust/mc-wasm). Parle le
// protocole ligne de `mc_engine::service` : une requête → une réponse JSON.
//
//   MathCursorEngine.load(source)    Promise. Dans une page : démarre le moteur
//                                    dans un Web Worker (source ignorée). Ailleurs
//                                    (Node, tests) : source = octets du .wasm.
//   MathCursorEngine.request(line)   Promise de la réponse analysée (objet)
//
// POURQUOI UN WORKER : la page de l'éditeur d'Anki est servie avec une politique
// `script-src` sans 'wasm-unsafe-eval', qui interdit de compiler du WASM dans la
// page. Un worker suit la politique de SON script, et les fichiers d'add-on
// (/_addons/…) sont servis sans politique. Ce même fichier est donc chargé deux
// fois : par la page (côté client) et comme script du worker (côté moteur).
//
// Un panic du moteur est un trap WASM (RuntimeError) : la requête répond
// « erreur » et le module est ré-instancié, sa mémoire n'étant plus fiable.
(function (root) {
  "use strict";

  var ERROR = '{"start":-1,"decision":"erreur","ranked":[],"hasNote":false}';
  var inWorker = typeof WorkerGlobalScope !== "undefined" && root instanceof WorkerGlobalScope;
  var inPage = typeof document !== "undefined";
  var scriptUrl = inPage && document.currentScript ? document.currentScript.src : null;

  // ── Moteur : instance WASM (worker ou Node) ────────────────────────────────
  var compiled = null;
  var exports = null;
  var starting = null;
  var encoder = new TextEncoder();
  var decoder = new TextDecoder("utf-8");

  function instantiate() {
    starting = WebAssembly.instantiate(compiled, {}).then(function (instance) {
      exports = instance.exports;
    });
    return starting;
  }

  function loadBytes(bytes) {
    return WebAssembly.compile(bytes).then(function (m) { compiled = m; return instantiate(); });
  }

  function handle(line) {
    try {
      var req = encoder.encode(line);
      var ptr = exports.mc_alloc(req.length);
      new Uint8Array(exports.memory.buffer, ptr, req.length).set(req);
      var out = exports.mc_handle(ptr, req.length);
      // La mémoire a pu grandir pendant l'appel : toujours relire memory.buffer.
      var len = new DataView(exports.memory.buffer).getUint32(out, true);
      var text = decoder.decode(new Uint8Array(exports.memory.buffer, out + 4, len));
      exports.mc_free(out, 4 + len);
      return text;
    } catch (e) {
      exports = null;
      instantiate();
      return ERROR;
    }
  }

  // Attend une éventuelle ré-instanciation en cours avant de répondre.
  function handleWhenReady(line) {
    return Promise.resolve(starting).then(function () { return handle(line); });
  }

  // ── Côté worker : sert les requêtes de la page ─────────────────────────────
  if (inWorker) {
    // cache "no-cache" : Anki sert ce fichier avec max-age=3600 ; sans revalidation,
    // une mise à jour de l'add-on garderait l'ancien moteur pendant une heure.
    var booted = fetch(new URL("mc_engine.wasm", root.location.href), { cache: "no-cache" })
      .then(function (r) {
        if (!r.ok) { throw new Error("mc_engine.wasm : HTTP " + r.status); }
        return r.arrayBuffer();
      })
      .then(loadBytes);
    root.onmessage = function (ev) {
      var id = ev.data.id, line = ev.data.line;
      booted
        .then(function () { return handleWhenReady(line); })
        .then(
          function (text) { root.postMessage({ id: id, text: text }); },
          function (e) { root.postMessage({ id: id, error: String(e) }); });
    };
    return;
  }

  // ── Côté page (worker) ou Node (direct) ────────────────────────────────────
  var worker = null;
  var waiting = {};
  var nextId = 0;

  function load(source) {
    if (!inPage) { return loadBytes(source); }
    if (!worker) {
      worker = new Worker(scriptUrl);
      worker.onmessage = function (ev) {
        var done = waiting[ev.data.id];
        delete waiting[ev.data.id];
        if (!done) { return; }
        if (ev.data.error) { done.reject(new Error(ev.data.error)); }
        else { done.resolve(JSON.parse(ev.data.text)); }
      };
    }
    return request("fr\tx").then(function () {});
  }

  function request(line) {
    if (!inPage) {
      return handleWhenReady(line).then(function (text) { return JSON.parse(text); });
    }
    if (!worker) { return Promise.reject(new Error("moteur non chargé")); }
    return new Promise(function (resolve, reject) {
      var id = ++nextId;
      waiting[id] = { resolve: resolve, reject: reject };
      worker.postMessage({ id: id, line: line });
    });
  }

  root.MathCursorEngine = { load: load, request: request };
})(typeof globalThis !== "undefined" ? globalThis : this);

if (typeof module !== "undefined" && module.exports) {
  module.exports = globalThis.MathCursorEngine;
}
