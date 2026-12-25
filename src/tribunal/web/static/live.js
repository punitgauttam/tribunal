// Live progress for one run via Server-Sent Events (spec §7.1 step 3).
(function () {
  const list = document.getElementById("progress");
  if (!list) return;
  const runId = list.dataset.run;
  const started = Number(list.dataset.started);
  const elapsed = document.getElementById("elapsed");
  const state = document.getElementById("run-state");
  let finished = false;
  const roleStarted = {}; // role id -> ms timestamp when it started running

  function fmt(seconds) {
    const s = Math.max(0, Math.floor(seconds));
    return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  }

  function tick() {
    const now = Date.now();
    elapsed.textContent = fmt((now - started) / 1000);
    Object.keys(roleStarted).forEach(function (id) {
      const row = document.getElementById("role-" + id);
      if (!row || row.dataset.status !== "running") return;
      const t = row.querySelector(".role-time");
      if (t) t.textContent = fmt((now - roleStarted[id]) / 1000);
    });
  }
  const timer = setInterval(tick, 1000);
  tick();

  // `startedAt` is the server's start time of the role (ISO); a page opened mid-run still counts from it.
  function setRole(id, status, reason, startedAt) {
    const row = document.getElementById("role-" + id);
    if (!row) return;
    if (status === "running" && !roleStarted[id]) {
      const t0 = Date.parse(startedAt || "");
      roleStarted[id] = isNaN(t0) ? Date.now() : t0;
    }
    row.dataset.status = status;
    row.querySelector(".status").textContent = status;
    row.querySelector(".reason").textContent = reason || "";
    // A running role's time counts up; once it ends, tick() skips it, so the last time shown stays.
    const t = row.querySelector(".role-time");
    if (t && status === "running") t.textContent = fmt((Date.now() - roleStarted[id]) / 1000);
  }

  const source = new EventSource("/runs/" + encodeURIComponent(runId) + "/events");
  const fallback = document.getElementById("fallback");
  source.onopen = function () { fallback.hidden = true; };
  source.onmessage = function (msg) {
    fallback.hidden = true;
    const ev = JSON.parse(msg.data);
    if (ev.type === "role") setRole(ev.role, ev.status, ev.reason, ev.started_at);
    if (ev.type === "done") {
      finished = true;
      source.close();
      clearInterval(timer);
      tick(); // render final elapsed times, then stop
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
