let scoreChart = null;
const chatHistory = [];

function esc(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

async function safeJson(res) {
  const txt = await res.text();
  try {
    return JSON.parse(txt);
  } catch (_) {
    throw new Error(`Unexpected server response (${res.status}).`);
  }
}

// Guide drawer toggle
const guideDrawer = document.getElementById("guide-drawer");
const toggleGuide = () => guideDrawer.classList.toggle("open");
document.getElementById("toggle-guide-btn").addEventListener("click", toggleGuide);
document.getElementById("guide-quick-btn").addEventListener("click", () => guideDrawer.classList.add("open"));
document.getElementById("close-guide-btn").addEventListener("click", () => guideDrawer.classList.remove("open"));

// Tab switching
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "dashboard") loadProgress();
  });
});

// AI Settings Modal
async function refreshAIStatus() {
  try {
    const res = await fetch("/api/ai-config");
    const st = await safeJson(res);
    const pill = document.getElementById("nav-ai-mode");
    pill.textContent = st.active_mode === "gemini" ? `Gemini (${st.gemini_model})` : "Offline Engine";
    const sel = document.getElementById("cfg-model");
    if (sel && st.gemini_model) sel.value = st.gemini_model;
  } catch (_) {}
}

const aiModal = document.getElementById("ai-modal");
document.getElementById("open-ai-modal").addEventListener("click", () => aiModal.classList.add("open"));
document.getElementById("close-ai-modal").addEventListener("click", () => aiModal.classList.remove("open"));
document.getElementById("ai-config-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const statusEl = document.getElementById("ai-cfg-status");
  try {
    const res = await fetch("/api/ai-config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        gemini_api_key: document.getElementById("cfg-key").value,
        gemini_model: document.getElementById("cfg-model").value,
      }),
    });
    const st = await safeJson(res);
    statusEl.style.display = "block";
    statusEl.className = "alert-box alert-ok";
    statusEl.textContent = `Updated! Active Mode: ${st.active_mode === "gemini" ? `Gemini (${st.gemini_model})` : "Offline Knowledge Engine"}`;
    refreshAIStatus();
  } catch (err) {
    statusEl.style.display = "block";
    statusEl.className = "alert-box alert-danger";
    statusEl.textContent = err.message;
  }
});

// Profile Sample Presets
function applyProfilePreset(cfg) {
  document.getElementById("skin-type").value = cfg.skin_type;
  document.querySelectorAll("#concerns-group input").forEach((el) => {
    el.checked = cfg.concerns.includes(el.value);
  });
  document.getElementById("allergies").value = cfg.allergies;
  document.getElementById("budget-tier").value = cfg.budget_tier;
  document.getElementById("uses-spf").value = String(cfg.uses_spf);
  document.getElementById("sleep-hrs").value = cfg.sleep;
  document.getElementById("water-l").value = cfg.water;
  document.getElementById("stress-lvl").value = cfg.stress;
  document.getElementById("sun-hrs").value = cfg.sun;
}

document.getElementById("preset-oily").addEventListener("click", () =>
  applyProfilePreset({ skin_type: "oily", concerns: ["acne", "oiliness", "pores"], allergies: "salicylates", budget_tier: "budget", uses_spf: false, sleep: 6, water: 1.8, stress: 7, sun: 2.5 })
);
document.getElementById("preset-sensitive").addEventListener("click", () =>
  applyProfilePreset({ skin_type: "sensitive", concerns: ["dryness", "redness"], allergies: "fragrance, sulfates", budget_tier: "mid", uses_spf: true, sleep: 7.5, water: 2.6, stress: 4, sun: 1.0 })
);

// 1. Skin Assessment & Routine Builder
document.getElementById("assess-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("assess-btn");
  const errBox = document.getElementById("assess-error");
  errBox.style.display = "none";

  const concerns = Array.from(document.querySelectorAll("#concerns-group input:checked")).map((el) => el.value);
  const allergies = document.getElementById("allergies").value.split(",").map((s) => s.trim()).filter(Boolean);

  btn.disabled = true;
  btn.textContent = "⏳ Calculating ML Score...";
  try {
    const res = await fetch("/api/assess", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        skin_type: document.getElementById("skin-type").value,
        concerns,
        allergies,
        budget_tier: document.getElementById("budget-tier").value,
        uses_sunscreen: document.getElementById("uses-spf").value === "true",
        sleep_hours: parseFloat(document.getElementById("sleep-hrs").value),
        water_liters: parseFloat(document.getElementById("water-l").value),
        stress_level: parseInt(document.getElementById("stress-lvl").value, 10),
        sun_exposure_hours: parseFloat(document.getElementById("sun-hrs").value),
      }),
    });
    const data = await safeJson(res);
    if (!res.ok) throw new Error(data.error || "Assessment failed.");

    document.getElementById("planner-empty").style.display = "none";
    document.getElementById("planner-results").style.display = "block";
    document.getElementById("res-score").textContent = data.overall_score;
    document.getElementById("res-band").textContent = data.score_band;
    document.getElementById("res-kit-cost").textContent = `₹${data.routine.estimated_kit_inr} (${data.routine.unique_product_count} items)`;
    document.getElementById("res-badges").textContent =
      `✅ Allergy-Safe • Conflict-Free • ${data.routine.within_budget_tier ? "Within Budget" : "Closest Safe Match"}`;

    document.getElementById("sub-hyd").textContent = `${data.sub_scores.hydration}%`;
    document.getElementById("sub-life").textContent = `${data.sub_scores.lifestyle}%`;
    document.getElementById("sub-uv").textContent = `${data.sub_scores.uv_defense}%`;
    document.getElementById("sub-bar").textContent = `${data.sub_scores.barrier}%`;

    const renderSteps = (steps) =>
      steps
        .map((s) => {
          const p = s.product;
          const pInfo = p
            ? `<span class="step-price">₹${p.price_inr}</span><br/><strong>${esc(p.name)}</strong> (${esc(p.brand)})`
            : `<br/><em>No allergy-safe match found in catalog</em>`;
          return `<div class="step-card"><strong>${esc(s.step)}</strong>${pInfo}<div style="font-size:0.8rem; color:var(--muted); margin-top:4px;">${esc(s.note)}</div></div>`;
        })
        .join("");

    document.getElementById("am-steps").innerHTML = renderSteps(data.routine.am);
    document.getElementById("pm-steps").innerHTML = renderSteps(data.routine.pm);
    document.getElementById("res-tips").innerHTML = data.lifestyle_tips.map((t) => `<li style="margin-bottom:5px;">${esc(t)}</li>`).join("");
  } catch (err) {
    errBox.textContent = err.message;
    errBox.style.display = "block";
  } finally {
    btn.disabled = false;
    btn.textContent = "✨ Analyze Skin & Build AM/PM Routine";
  }
});

// 2. Ingredient Checker + Sample Buttons
document.getElementById("ing-sample-conflict").addEventListener("click", () => {
  document.getElementById("ing-text").value = "Niacinamide, Retinol, Salicylic Acid, Parfum, Sodium Lauryl Sulfate";
  document.getElementById("ing-allergies").value = "fragrance";
});
document.getElementById("ing-sample-safe").addEventListener("click", () => {
  document.getElementById("ing-text").value = "Glycerin, Hyaluronic Acid, Ceramides, Panthenol, Centella Asiatica";
  document.getElementById("ing-allergies").value = "fragrance";
});
document.getElementById("ing-sample-unknown").addEventListener("click", () => {
  document.getElementById("ing-text").value = "whatsup dude, random_chemical_xyz";
});

document.getElementById("ing-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("ing-btn");
  const box = document.getElementById("ing-results");
  btn.disabled = true;
  try {
    const res = await fetch("/api/ingredients/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ingredients: document.getElementById("ing-text").value,
        skin_type: document.getElementById("ing-skin").value,
        allergies: document.getElementById("ing-allergies").value,
      }),
    });
    const data = await safeJson(res);
    if (!res.ok) throw new Error(data.error || "Analysis failed.");

    const clsMap = { danger: "alert-danger", warn: "alert-warn", unrecognized: "alert-warn", partial: "alert-info", ok: "alert-ok" };
    const cls = clsMap[data.status] || "alert-info";
    let html = `<div class="alert-box ${cls}">Verdict: ${esc(data.verdict)} (${data.matched_count} recognized, ${data.unrecognized_count} unrecognized)</div>`;

    if (data.status === "unrecognized") {
      html += `<div class="alert-box alert-info">💡 Tip: Paste comma-separated skincare ingredients such as <strong>Niacinamide, Retinol, Salicylic Acid, Ceramides, Hyaluronic Acid, Vitamin C, Glycerin</strong>.</div>`;
    }
    data.allergy_alerts.forEach((a) => (html += `<div class="alert-box alert-danger">🚫 ${esc(a)}</div>`));
    data.conflicts.forEach((c) => (html += `<div class="alert-box alert-warn">⚠️ Conflict: ${esc(c.warning)}</div>`));
    data.comedogenic_alerts.forEach((c) => (html += `<div class="alert-box alert-warn">⚠️ Pore-Clogging Risk: ${esc(c)}</div>`));
    data.irritant_alerts.forEach((c) => (html += `<div class="alert-box alert-warn">⚠️ Sensitivity Note: ${esc(c)}</div>`));

    if (data.unrecognized.length) {
      html += `<div class="alert-box alert-info">❓ Unrecognized / Unverified Items: <strong>${esc(data.unrecognized.join(", "))}</strong> — not in our curated database; verify on the full product label.</div>`;
    }

    if (data.ingredients.length) {
      html += `<table><thead><tr><th>Ingredient</th><th>Category</th><th>Benefits</th><th>Caution</th></tr></thead><tbody>`;
      data.ingredients.forEach((i) => {
        html += `<tr><td><strong>${esc(i.name)}</strong></td><td>${esc(i.category)}</td><td>${esc(i.benefits.join(", "))}</td><td>${esc(i.caution)}</td></tr>`;
      });
      html += `</tbody></table>`;
    }
    box.innerHTML = html;
  } catch (err) {
    box.innerHTML = `<div class="alert-box alert-danger">${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
  }
});

// 3. Virtual Skincare Chat
async function sendChatMessage(msg) {
  const box = document.getElementById("chat-box");
  const btn = document.getElementById("chat-btn");
  const input = document.getElementById("chat-input");

  box.innerHTML += `<div class="msg msg-user">${esc(msg)}</div>`;
  const typingId = `typing-${Date.now()}`;
  box.innerHTML += `<div class="msg msg-ai" id="${typingId}" style="opacity:0.7;">⏳ Thinking...</div>`;
  box.scrollTop = box.scrollHeight;

  btn.disabled = true;
  input.disabled = true;
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg, history: chatHistory.slice(-4) }),
    });
    const data = await safeJson(res);
    document.getElementById(typingId)?.remove();

    if (!res.ok) throw new Error(data.error || "Chat request failed.");
    chatHistory.push({ role: "user", text: msg }, { role: "assistant", text: data.reply });

    const bubbleCls = data.safety_flag ? "msg msg-safety" : "msg msg-ai";
    box.innerHTML += `<div class="${bubbleCls}">${esc(data.reply)}<div style="font-size:0.72rem; opacity:0.72; margin-top:5px;">via ${esc(data.provider)}</div></div>`;
  } catch (err) {
    document.getElementById(typingId)?.remove();
    box.innerHTML += `<div class="msg msg-safety">Error: ${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
    input.disabled = false;
    input.focus();
    box.scrollTop = box.scrollHeight;
  }
}

document.getElementById("chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = document.getElementById("chat-input");
  const msg = input.value.trim();
  if (!msg) return;
  input.value = "";
  sendChatMessage(msg);
});

document.querySelectorAll(".chat-quick").forEach((chip) => {
  chip.addEventListener("click", () => sendChatMessage(chip.dataset.q));
});

document.getElementById("clear-chat-btn").addEventListener("click", () => {
  chatHistory.length = 0;
  document.getElementById("chat-box").innerHTML = `<div class="msg msg-ai">Chat cleared! Ask me any skincare question or click a quick topic above.</div>`;
});

// 4. Daily Check-In & Progress Dashboard
document.getElementById("checkin-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("checkin-btn");
  btn.disabled = true;
  try {
    const res = await fetch("/api/checkin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        am_done: document.getElementById("ck-am").checked,
        pm_done: document.getElementById("ck-pm").checked,
        spf_applied: document.getElementById("ck-spf").checked,
        water_liters: parseFloat(document.getElementById("ck-water").value),
        skin_feeling: document.getElementById("ck-feel").value,
        notes: document.getElementById("ck-notes").value,
      }),
    });
    const data = await safeJson(res);
    if (!res.ok) throw new Error(data.error || "Check-in failed.");
    document.getElementById("ck-notes").value = "";
    loadProgress();
  } catch (err) {
    alert(err.message);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("reset-demo-btn").addEventListener("click", async () => {
  if (!confirm("Clear all saved skin assessments and daily check-ins for a fresh demo?")) return;
  await fetch("/api/progress/reset", { method: "POST" });
  loadProgress();
});

async function loadProgress() {
  try {
    const res = await fetch("/api/progress");
    const data = await safeJson(res);

    document.getElementById("d-score").textContent = data.latest_assessment ? `${data.latest_assessment.overall_score}/100` : "—";
    document.getElementById("d-assess").textContent = data.assessments_count;
    document.getElementById("d-checkins").textContent = data.checkins_count;
    document.getElementById("d-streak").textContent = `${data.active_streak} days`;

    const tbody = document.getElementById("checkin-tbody");
    tbody.innerHTML = data.recent_checkins.length
      ? data.recent_checkins
          .map(
            (c) => `<tr>
              <td>#${c.id}</td>
              <td>${esc((c.created_at || "").replace("T", " ").slice(0, 19))}</td>
              <td>${c.am_done ? "☀️" : "—"} / ${c.pm_done ? "🌙" : "—"} / ${c.spf_applied ? "🛡️" : "—"}</td>
              <td>${c.water_liters}L</td>
              <td>${esc(c.skin_feeling)}</td>
              <td>${esc(c.notes)}</td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="6" style="text-align:center; color:var(--muted);">No check-ins logged yet.</td></tr>`;

    if (typeof Chart !== "undefined") {
      const ctx = document.getElementById("score-chart")?.getContext("2d");
      if (ctx) {
        if (scoreChart) scoreChart.destroy();
        scoreChart = new Chart(ctx, {
          type: "line",
          data: {
            labels: data.score_history.map((_, i) => `Check #${i + 1}`),
            datasets: [{
              label: "Skin Health Score (/100)",
              data: data.score_history.map((a) => a.overall_score),
              borderColor: "#0f766e",
              backgroundColor: "rgba(15, 118, 110, 0.14)",
              fill: true,
              tension: 0.25,
            }],
          },
          options: { responsive: true, maintainAspectRatio: false, scales: { y: { min: 0, max: 100 } } },
        });
      }
    }
  } catch (_) {}
}

document.addEventListener("DOMContentLoaded", () => {
  refreshAIStatus();
});