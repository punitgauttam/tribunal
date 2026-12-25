// Live progress for one run via Server-Sent Events (spec §7.1 step 3).
(function () {
  const list = document.getElementById("progress");
  if (!list) return;
  const runId = list.dataset.run;
  const started = Number(list.dataset.started);
  const elapsed = document.getElementById("elapsed");
  const state = document.getElementById("run-state");
  let finished = false;

  function tick() {
    const s = Math.max(0, Math.floor((Date.now() - started) / 1000));
    elapsed.textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  }
  const timer = setInterval(tick, 1000);
  tick();

  function setRole(id, status, reason) {
    const row = document.getElementById("role-" + id);
    if (!row) return;
    row.dataset.status = status;
    row.querySelector(".status").textContent = status;
    row.querySelector(".reason").textContent = reason || "";
  }

  const source = new EventSource("/runs/" + encodeURIComponent(runId) + "/events");
  const fallback = document.getElementById("fallback");
  source.onopen = function () { fallback.hidden = true; };
  source.onmessage = function (msg) {
    fallback.hidden = true;
    const ev = JSON.parse(msg.data);
    if (ev.type === "role") setRole(ev.role, ev.status, ev.reason);
    if (ev.type === "done") {
      finished = true;
      source.close();
      clearInterval(timer);
      state.textContent = "ended: " + ev.status;
      state.className = "state-" + String(ev.status).toLowerCase();
      setTimeout(function () { window.location.href = "/runs/" + encodeURIComponent(runId); }, 900);
    }
  };
  // The browser retries a dropped connection by itself (readyState CONNECTING); say so instead of looking frozen.
  source.onerror = function () {
    if (!finished) fallback.hidden = false;
  };
})();
