// TalentAI Frontend Controller

function showToast(message, type = "success") {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

function scoreClass(val) {
  if (val >= 80) return "score-high";
  if (val >= 60) return "score-mid";
  return "score-low";
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Mobile Nav Toggle
document.getElementById("navToggle")?.addEventListener("click", () => {
  document.getElementById("navLinks")?.classList.toggle("open");
});

// Generic Tab Switcher
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const parent = btn.closest(".card") || document;
    const target = btn.dataset.tab;
    parent.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    parent.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    parent.querySelector(`[data-panel="${target}"]`)?.classList.add("active");
  });
});

// Logout
document.getElementById("logoutBtn")?.addEventListener("click", async () => {
  await fetch("/api/auth/logout", { method: "POST" });
  window.location.href = "/";
});

// Auth Forms & Demo Login
async function performLogin(email, password) {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.error || "Sign in failed", "error");
    return;
  }
  showToast(`Signed in as ${data.user.name}`);
  window.location.href = "/";
}

document.getElementById("loginForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const email = document.getElementById("loginEmail").value;
  const password = document.getElementById("loginPassword").value;
  await performLogin(email, password);
});

document.getElementById("registerForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("regName").value;
  const email = document.getElementById("regEmail").value;
  const password = document.getElementById("regPassword").value;
  const res = await fetch("/api/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, email, password }),
  });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.error || "Registration failed", "error");
    return;
  }
  showToast("Account created! Redirecting...");
  window.location.href = "/";
});

document.querySelectorAll(".demo-login-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    await performLogin(btn.dataset.email, btn.dataset.pass);
  });
});

// ---------------------------------------------------------------------------
// Pipeline Dashboard (index.html when signed in)
// ---------------------------------------------------------------------------

async function loadAnalytics() {
  const kpiTotal = document.getElementById("kpiTotal");
  if (!kpiTotal) return;

  const res = await fetch("/api/analytics");
  if (!res.ok) return;
  const data = await res.json();

  kpiTotal.textContent = data.total_candidates;
  document.getElementById("kpiAvgScore").textContent = `${data.average_score}/100`;
  document.getElementById("kpiHighTalent").textContent = data.high_talent_count;
  document.getElementById("kpiShortlisted").textContent = data.shortlisted_count;

  const skillsEl = document.getElementById("topSkillsChart");
  if (data.top_skills.length === 0) {
    skillsEl.innerHTML = '<p class="muted">No skills extracted yet.</p>';
  } else {
    const maxCount = Math.max(...data.top_skills.map((s) => s.count), 1);
    skillsEl.innerHTML = data.top_skills
      .map(
        (s) => `
      <div class="skill-bar-row">
        <span>${escapeHtml(s.skill)}</span>
        <div class="progress-track">
          <div class="progress-fill" style="width:${Math.round((s.count / maxCount) * 100)}%"></div>
        </div>
        <strong>${s.count}</strong>
      </div>`
      )
      .join("");
  }

  const statusEl = document.getElementById("statusBreakdown");
  statusEl.innerHTML = Object.entries(data.status_counts)
    .map(
      ([st, cnt]) => `
    <div class="status-box">
      <strong>${cnt}</strong>
      <span>${escapeHtml(st)}</span>
    </div>`
    )
    .join("");
}

async function loadCandidates() {
  const tbody = document.getElementById("candidatesTbody");
  if (!tbody) return;

  const params = new URLSearchParams();
  const search = document.getElementById("searchInput")?.value.trim();
  const status = document.getElementById("statusFilter")?.value;
  const skill = document.getElementById("skillFilter")?.value;
  const minScore = document.getElementById("minScoreFilter")?.value;

  if (search) params.set("search", search);
  if (status) params.set("status", status);
  if (skill) params.set("skill", skill);
  if (minScore) params.set("min_score", minScore);

  const res = await fetch(`/api/candidates?${params.toString()}`);
  if (!res.ok) {
    tbody.innerHTML = '<tr><td colspan="7" class="empty-cell">Failed to load candidates.</td></tr>';
    return;
  }
  const data = await res.json();
  if (!data.candidates.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="empty-cell">No candidates match the current filters.</td></tr>';
    return;
  }

  const isAdmin = window.TALENTAI_USER?.role === "admin";
  const statuses = window.TALENTAI_STATUSES || ["New", "In Review", "Shortlisted", "Interviewing", "Rejected"];

  tbody.innerHTML = data.candidates
    .map((c) => {
      const sc = c.scores || {};
      const skillsHtml = (c.skills || [])
        .slice(0, 4)
        .map((s) => `<span class="chip chip-primary">${escapeHtml(s)}</span>`)
        .join("");
      const extraSkills = c.skills && c.skills.length > 4 ? `<span class="chip chip-muted">+${c.skills.length - 4}</span>` : "";

      const statusCell = isAdmin
        ? `<select class="status-select" data-id="${escapeHtml(c.candidate_id)}">
            ${statuses.map((st) => `<option value="${st}" ${c.status === st ? "selected" : ""}>${st}</option>`).join("")}
           </select>`
        : `<span class="chip chip-muted">${escapeHtml(c.status)}</span>`;

      return `
      <tr>
        <td>
          <strong><a href="/candidates/${escapeHtml(c.candidate_id)}" style="color:inherit;text-decoration:none;">${escapeHtml(c.candidate_name)}</a></strong>
          <div class="muted" style="font-size:0.8rem;">${escapeHtml(c.email)}</div>
        </td>
        <td>${escapeHtml(c.job_role)}</td>
        <td><div class="chip-wrap">${skillsHtml}${extraSkills}</div></td>
        <td><span class="score-pill ${scoreClass(sc.overall || 0)}">${sc.overall || 0}/100</span></td>
        <td class="mini-4d">I:${sc.impact} B:${sc.brevity} S:${sc.style} SS:${sc.soft_skills}</td>
        <td>${statusCell}</td>
        <td>
          <div style="display:flex;gap:6px;">
            <a href="/candidates/${escapeHtml(c.candidate_id)}" class="btn btn-outline btn-xs">View</a>
            <button type="button" class="btn btn-danger btn-xs delete-cand-btn" data-id="${escapeHtml(c.candidate_id)}">Delete</button>
          </div>
        </td>
      </tr>`;
    })
    .join("");

  // Bind status updates
  tbody.querySelectorAll(".status-select").forEach((sel) => {
    sel.addEventListener("change", async () => {
      const id = sel.dataset.id;
      const resPatch = await fetch(`/api/candidates/${id}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: sel.value }),
      });
      const out = await resPatch.json();
      if (!resPatch.ok) {
        showToast(out.error || "Status update failed", "error");
        return;
      }
      showToast(`${out.message} (SNS: ${out.sns_event.sns_status})`);
      loadAnalytics();
    });
  });

  // Bind delete buttons
  tbody.querySelectorAll(".delete-cand-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("Delete this candidate record?")) return;
      const resDel = await fetch(`/api/candidates/${btn.dataset.id}`, { method: "DELETE" });
      if (!resDel.ok) {
        showToast("Could not delete record", "error");
        return;
      }
      showToast("Candidate record deleted");
      loadCandidates();
      loadAnalytics();
    });
  });
}

if (document.getElementById("candidatesTbody")) {
  loadAnalytics();
  loadCandidates();
  ["searchInput", "statusFilter", "skillFilter", "minScoreFilter"].forEach((id) => {
    const el = document.getElementById(id);
    el?.addEventListener(id === "searchInput" ? "input" : "change", loadCandidates);
  });
}

document.getElementById("exportCsvBtn")?.addEventListener("click", () => {
  window.location.href = "/api/candidates/export";
  showToast("Exporting pipeline CSV report...");
});

// ---------------------------------------------------------------------------
// Resume Upload Studio (upload.html)
// ---------------------------------------------------------------------------

const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("resumeFile");
const dropzoneLabel = document.getElementById("dropzoneLabel");

if (dropzone && fileInput) {
  fileInput.addEventListener("change", () => {
    if (fileInput.files.length) {
      dropzoneLabel.innerHTML = `Selected: <strong>${escapeHtml(fileInput.files[0].name)}</strong>`;
    }
  });
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files.length) {
      fileInput.files = e.dataTransfer.files;
      dropzoneLabel.innerHTML = `Selected: <strong>${escapeHtml(e.dataTransfer.files[0].name)}</strong>`;
    }
  });
}

document.getElementById("fillSampleResumeBtn")?.addEventListener("click", () => {
  document.getElementById("resumeText").value = `Maya Lin
maya.lin@cloudarchitect.io | +1 (206) 555-0194

SUMMARY
Senior Cloud & Backend Engineer with 6+ years building scalable distributed systems on AWS.

EXPERIENCE
- Architected event-driven microservices with Python, Flask, DynamoDB, and Docker, reducing API latency by 38%.
- Automated infrastructure provisioning using Terraform and CI/CD pipelines across Kubernetes clusters.
- Led a cross-functional team of 5 engineers, mentoring junior developers in Agile sprints and stakeholder demos.
- Improved PostgreSQL and REST API throughput by 45% for 250,000+ monthly active users.

SKILLS
Python, AWS, Docker, Kubernetes, Terraform, DynamoDB, Flask, PostgreSQL, REST API, CI/CD, Git, Linux, SQL

EDUCATION
B.S. in Computer Science, University of Washington`;
});

document.getElementById("resumeUploadForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("submitResumeBtn");
  btn.disabled = true;
  btn.textContent = "Extracting & Scoring...";

  const formData = new FormData();
  formData.append("job_role", document.getElementById("jobRole").value);
  if (fileInput?.files?.length) {
    formData.append("resume_file", fileInput.files[0]);
  }
  const pasted = document.getElementById("resumeText")?.value || "";
  if (pasted.trim()) {
    formData.append("resume_text", pasted);
  }

  try {
    const res = await fetch("/api/candidates/upload", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || "Upload failed", "error");
      return;
    }

    const c = data.candidate;
    const sc = c.scores;
    document.getElementById("uploadEmptyState")?.classList.add("hidden");
    const resultEl = document.getElementById("uploadResultContent");
    resultEl.classList.remove("hidden");
    resultEl.innerHTML = `
      <div class="detail-header">
        <div>
          <h2>${escapeHtml(c.candidate_name)}</h2>
          <p class="muted">${escapeHtml(c.email)} &bull; ${escapeHtml(c.phone)}</p>
        </div>
        <div class="overall-badge ${scoreClass(sc.overall)}">
          <span>Overall</span>
          <strong>${sc.overall}</strong>
        </div>
      </div>
      <p class="muted"><strong>SNS Event:</strong> ${escapeHtml(data.sns_event.event_type)} (${escapeHtml(data.sns_event.sns_status)})</p>
      <div class="dim-block"><div class="dim-row"><strong>Impact</strong><span>${sc.impact}/100</span></div><div class="progress-track"><div class="progress-fill" style="width:${sc.impact}%"></div></div></div>
      <div class="dim-block"><div class="dim-row"><strong>Style</strong><span>${sc.style}/100</span></div><div class="progress-track"><div class="progress-fill" style="width:${sc.style}%"></div></div></div>
      <div class="dim-block"><div class="dim-row"><strong>Soft Skills</strong><span>${sc.soft_skills}/100</span></div><div class="progress-track"><div class="progress-fill" style="width:${sc.soft_skills}%"></div></div></div>
      <div class="dim-block"><div class="dim-row"><strong>Brevity</strong><span>${sc.brevity}/100</span></div><div class="progress-track"><div class="progress-fill" style="width:${sc.brevity}%"></div></div></div>
      <h4>Matched Skills (${c.skills.length}/24)</h4>
      <div class="chip-wrap" style="margin-bottom:14px;">
        ${c.skills.map((s) => `<span class="chip chip-primary">${escapeHtml(s)}</span>`).join("") || '<span class="muted">None detected</span>'}
      </div>
      <a href="/candidates/${escapeHtml(c.candidate_id)}" class="btn btn-outline btn-sm">Open Full Candidate Report</a>
    `;
    showToast("Resume parsed & scored!");
  } finally {
    btn.disabled = false;
    btn.textContent = "Extract, Parse & Score Resume";
  }
});

// Candidate Detail Status Updater
document.getElementById("detailStatusSelect")?.addEventListener("change", async (e) => {
  const id = e.target.dataset.id;
  const res = await fetch(`/api/candidates/${id}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: e.target.value }),
  });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.error || "Failed to update status", "error");
    return;
  }
  document.getElementById("detailStatusText").textContent = e.target.value;
  showToast(`Status updated to ${e.target.value}`);
});

// ---------------------------------------------------------------------------
// SNS & Activity Logs (activity.html)
// ---------------------------------------------------------------------------

async function loadActivityLogs() {
  const tbody = document.getElementById("activityTbody");
  if (!tbody) return;
  const res = await fetch("/api/activity");
  if (!res.ok) return;
  const data = await res.json();
  if (!data.logs.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="empty-cell">No activity logs yet.</td></tr>';
    return;
  }
  tbody.innerHTML = data.logs
    .map(
      (l) => `
    <tr>
      <td style="white-space:nowrap;font-size:0.82rem;">${escapeHtml(l.timestamp.replace("T", " ").slice(0, 19))} UTC</td>
      <td><span class="chip chip-primary">${escapeHtml(l.event_type)}</span></td>
      <td>${escapeHtml(l.summary)}</td>
      <td>${escapeHtml(l.actor_email)}</td>
      <td><span class="chip chip-muted">${escapeHtml(l.sns_status)}</span></td>
      <td style="font-family:monospace;font-size:0.8rem;">${escapeHtml(l.sns_message_id)}</td>
    </tr>`
    )
    .join("");
}

if (document.getElementById("activityTbody")) {
  loadActivityLogs();
  document.getElementById("refreshActivityBtn")?.addEventListener("click", loadActivityLogs);
}
