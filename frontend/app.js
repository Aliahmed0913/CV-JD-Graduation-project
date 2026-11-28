"use strict";

const SAMPLE_LINKEDIN_URL =
  "https://www.linkedin.com/jobs/search-results/?currentJobId=4492927711&keywords=Back%20End%20Developer%20or%20Python%20Developer%20or%20Software%20Engineer%2C%20hybrid%20or%20remote";

const SAMPLE_LINKEDIN_POST = `About the job
About the Role:
Greenfield Development
Python, AWS & Modern Technologies
AI & LLM Integration
Excellent Culture & Career Progression
Competitive Salary & Excellent Benefits

Exciting Python Application Engineer opportunity to join an established, growing software business at an exciting stage of its technology development. Join a collaborative engineering team building innovative applications and introducing AI-powered solutions into an established software platform.
You’ll work with modern Python technologies, developing scalable applications and backend services while gaining exposure to cloud infrastructure, APIs and LLM integration. This is an excellent opportunity to work on interesting technical challenges, develop your skills and contribute to the development of new products.
You will collaborate with a highly skilled team of engineers using modern development practices, including Agile, CI/CD and test automation, within an open and supportive engineering environment.
The ideal candidate will have a strong foundation in Python development, experience building applications and a genuine interest in AI and cloud technologies. The business offers a competitive salary, excellent benefits and the opportunity to develop your career within a growing, technology-focused organization.
Role / opportunity:
Python Software Engineering role with opportunities for progression
Build and develop modern, scalable applications
Work with Python, AWS and modern development frameworks
Exposure to LLMs, AI integration and emerging technologies
Work on greenfield development and exciting new projects
Agile, DevOps, Test Automation and CI/CD
Collaborative environment with a highly skilled engineering team
Excellent learning, development and career progression opportunities

Skills / experience:
Professional Python development experience
Experience building applications using Python
Experience with FastAPI, Flask, Django or similar frameworks
Exposure to or experience working with LLMs and AI technologies
Understanding of APIs, databases and SQL
Interest in cloud technologies, ideally AWS
Strong problem-solving skills and a passion for software engineering
Must hold an Irish/EU passport or Stamp 4 permission to work in Ireland. No visa sponsorship available.

Package:
Competitive base salary, dependent on experience
Employer PRSA contributions
Paid maternity and paternity leave
Permanent health insurance (illness and income protection)
Death in service benefit
Education and professional development support
Employee Assistance Programme (EAP)
Employee referral bonus
Bike to Work Scheme
TaxSaver commuter tickets (Train, Luas & Bus)
Permanent opportunity
Dublin, Ireland – Hybrid working

For more information contact Gabriel Ellis in confidence on 016498531 or gabriel.ellis@archer.ie
… more
Benefits found in job post

Paid paternity leave, Medical insurance`;

const state = {
  lastJdJson: null,
  lastCvJson: null,
  lastPipelineJson: null,
};

function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function downloadJson(data, filename) {
  if (!data) return;
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

async function apiRequest(url, options = {}) {
  const started = performance.now();
  const response = await fetch(url, options);
  const elapsedMs = Math.round(performance.now() - started);
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = { detail: await response.text() };
  }
  if (!response.ok) {
    const errMsg =
      payload?.error?.message ||
      (Array.isArray(payload?.detail)
        ? payload.detail.map((d) => `${d.loc?.join(".")}: ${d.msg}`).join("\n")
        : payload?.detail) ||
      `HTTP ${response.status}`;
    const details = payload?.error?.details
      ? `\nDetails: ${JSON.stringify(payload.error.details, null, 2)}`
      : "";
    throw new Error(`${errMsg}${details}`);
  }
  return { data: payload, elapsedMs, status: response.status };
}

/* Health Check */
async function checkHealth() {
  const pill = document.getElementById("api-status-pill");
  const statusText = document.getElementById("api-status-text");
  const ocrChip = document.getElementById("ocr-status-chip");
  pill.className = "status-pill status-loading";
  statusText.textContent = "Checking...";

  try {
    const { data, elapsedMs } = await apiRequest("/api/v1/health");
    pill.className = "status-pill status-ok";
    statusText.textContent = `API Online v${data.version} (${elapsedMs}ms)`;
    ocrChip.textContent = data.ocr_available
      ? `OCR: ${data.ocr_engine} ready`
      : "OCR: unavailable";
  } catch (err) {
    pill.className = "status-pill status-err";
    statusText.textContent = "API Offline";
    ocrChip.textContent = err.message;
  }
}

/* Navigation & View Switchers */
function setupTabs() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => {
        b.classList.remove("active");
        b.setAttribute("aria-selected", "false");
      });
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      btn.setAttribute("aria-selected", "true");
      document.getElementById(btn.dataset.tab).classList.add("active");
    });
  });

  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".mode-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const isFile = btn.dataset.jdMode === "file";
      document.getElementById("jd-url-form").classList.toggle("hidden", isFile);
      document.getElementById("jd-file-form").classList.toggle("hidden", !isFile);
    });
  });

  document.querySelectorAll(".view-pills").forEach((group) => {
    const prefix = group.dataset.viewer;
    group.querySelectorAll(".pill-btn").forEach((pill) => {
      pill.addEventListener("click", () => {
        group.querySelectorAll(".pill-btn").forEach((p) => p.classList.remove("active"));
        pill.classList.add("active");
        const targetPane = `${prefix}-${pill.dataset.view}`;
        const wrapper = document.getElementById(`${prefix}-result-wrapper`);
        wrapper.querySelectorAll("[data-pane]").forEach((pane) => {
          pane.classList.toggle("hidden", pane.dataset.pane !== targetPane);
        });
      });
    });
  });
}

function setupDropzonesAndCopy() {
  document.querySelectorAll("[data-dropzone]").forEach((zone) => {
    const input = document.getElementById(zone.dataset.dropzone);
    const titleEl = zone.querySelector(".dropzone-title");
    input.addEventListener("change", () => {
      if (input.files?.[0]) {
        const file = input.files[0];
        const sizeKb = (file.size / 1024).toFixed(1);
        titleEl.textContent = `Selected: ${file.name} (${sizeKb} KB)`;
      }
    });
    zone.addEventListener("dragover", (e) => {
      e.preventDefault();
      zone.classList.add("dragover");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
    zone.addEventListener("drop", () => zone.classList.remove("dragover"));
  });

  document.querySelectorAll("[data-copy-target]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = document.getElementById(btn.dataset.copyTarget);
      if (!target) return;
      await navigator.clipboard.writeText(target.textContent || "");
      const original = btn.textContent;
      btn.textContent = "Copied!";
      setTimeout(() => {
        btn.textContent = original;
      }, 1400);
    });
  });
}

/* Renderers */
function renderWarnings(warnings = []) {
  if (!warnings.length) return "";
  return `<div class="alert alert-warning">${warnings.map((w) => esc(w)).join("\n")}</div>`;
}

function renderJdVisual(payload) {
  const jd = payload.structured_jd;
  const info = jd.job_information;
  const src = payload.source;
  const reqSkills = jd.skills.required || [];
  const prefSkills = jd.skills.preferred || [];
  const softSkills = jd.additional_requirements?.soft_skills || [];
  const otherReqs = jd.additional_requirements?.other_requirements || [];
  const benefits = payload.benefits || [];
  const responsibilities = jd.responsibilities || [];
  const contact = payload.contact || {};

  const contactLine = [contact.name, contact.email, contact.phone].filter(Boolean).join(" • ");

  return `
    ${renderWarnings(jd.extraction_metadata?.extraction_warnings)}
    <div class="stats-grid">
      <div class="stat-box">
        <div class="stat-label">Job Title</div>
        <div class="stat-value">${esc(info.job_title || "Not stated")}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Platform / Job ID</div>
        <div class="stat-value">${esc(src.platform || "text")}${src.external_job_id ? ` (#${esc(src.external_job_id)})` : ""}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Location &amp; Mode</div>
        <div class="stat-value">${esc([info.location, info.work_arrangement].filter(Boolean).join(" • ") || "Not stated")}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Employment Type</div>
        <div class="stat-value">${esc(info.employment_type || "Not stated")}</div>
      </div>
    </div>

    ${
      src.canonical_url
        ? `<div class="section-block"><h3>Source URL</h3><p><a href="${esc(src.canonical_url)}" target="_blank" rel="noopener" style="color:var(--accent)">${esc(src.canonical_url)}</a> (${src.fetched_live ? "Fetched Live" : "Parsed via Supplied Text/HTML"})</p></div>`
        : ""
    }

    ${
      jd.job_summary
        ? `<div class="section-block"><h3>Job Summary</h3><p>${esc(jd.job_summary)}</p></div>`
        : ""
    }

    <div class="section-block">
      <h3>Required Skills (${reqSkills.length}) &amp; Preferred Skills (${prefSkills.length})</h3>
      <div class="badge-list">
        ${reqSkills.map((s) => `<span class="badge badge-req" title="${esc(s.evidence)}">${esc(s.name)}</span>`).join("")}
        ${prefSkills.map((s) => `<span class="badge badge-pref" title="${esc(s.evidence)}">${esc(s.name)} (preferred)</span>`).join("")}
        ${!reqSkills.length && !prefSkills.length ? `<span class="meta-line">No explicit skill requirements detected.</span>` : ""}
      </div>
    </div>

    ${
      responsibilities.length
        ? `<div class="section-block"><h3>Responsibilities (${responsibilities.length})</h3><ul class="clean-list">${responsibilities.map((r) => `<li>${esc(r.task)}</li>`).join("")}</ul></div>`
        : ""
    }

    ${
      otherReqs.length || softSkills.length
        ? `<div class="section-block">
            <h3>Additional &amp; Eligibility Requirements</h3>
            ${softSkills.length ? `<div class="badge-list" style="margin-bottom:0.55rem">${softSkills.map((s) => `<span class="badge">${esc(s)}</span>`).join("")}</div>` : ""}
            ${otherReqs.length ? `<ul class="clean-list">${otherReqs.map((o) => `<li>${esc(o)}</li>`).join("")}</ul>` : ""}
          </div>`
        : ""
    }

    ${
      benefits.length
        ? `<div class="section-block"><h3>Package &amp; Benefits (${benefits.length})</h3><div class="badge-list">${benefits.map((b) => `<span class="badge">${esc(b)}</span>`).join("")}</div></div>`
        : ""
    }

    ${
      contactLine
        ? `<div class="section-block"><h3>Recruiter Contact</h3><p>${esc(contactLine)}</p></div>`
        : ""
    }
  `;
}

function renderDocVisual(data) {
  const modeBadge = data.ocr_applied
    ? `<span class="badge badge-warn">OCR Applied (${esc(data.ocr_engine)})</span>`
    : `<span class="badge badge-req">100% Native Text</span>`;

  return `
    ${renderWarnings(data.warnings)}
    <div class="stats-grid">
      <div class="stat-box">
        <div class="stat-label">Filename</div>
        <div class="stat-value">${esc(data.filename)} (.${esc(data.file_format)})</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Extraction Mode</div>
        <div class="stat-value">${modeBadge}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Pages Processed</div>
        <div class="stat-value">${data.pages_processed ?? "N/A (Word stream)"}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Words / Chars</div>
        <div class="stat-value">${data.word_count} words (${data.character_count} chars)</div>
      </div>
    </div>

    <div class="section-block">
      <h3>Per-Page Breakdown (${data.pages.length})</h3>
      ${data.pages
        .map(
          (p) => `
          <div class="timeline-item">
            <div class="timeline-head">
              <span>Page / Section ${p.page_number}</span>
              <span class="badge ${p.extraction_method === "native" ? "badge-req" : "badge-warn"}">${esc(p.extraction_method.toUpperCase())} &bull; ${p.character_count} chars</span>
            </div>
            <pre class="code-block" style="margin-top:0.45rem;max-height:200px;border-radius:8px">${esc(p.text || "(empty)")}</pre>
          </div>`
        )
        .join("")}
    </div>
  `;
}

function renderCvVisual(payload) {
  const doc = payload.document;
  const cv = payload.structured_cv;
  const p = cv.personal_information;
  const c = cv.career_information;

  return `
    ${renderWarnings(cv.extraction_metadata?.extraction_warnings)}
    <div class="stats-grid">
      <div class="stat-box">
        <div class="stat-label">Candidate</div>
        <div class="stat-value">${esc(p.full_name || "Unknown")}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Role &amp; Seniority</div>
        <div class="stat-value">${esc([c.current_job_title, c.seniority_level].filter(Boolean).join(" • ") || "Not stated")}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Experience</div>
        <div class="stat-value">${c.total_experience_years != null ? `${c.total_experience_years} yrs` : "Not stated"}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Document Mode</div>
        <div class="stat-value">${doc.ocr_applied ? `OCR (${esc(doc.ocr_engine)})` : "Native Text"}</div>
      </div>
    </div>

    <div class="section-block">
      <h3>Contact &amp; Links</h3>
      <p>${esc([p.email, p.phone, p.location, p.linkedin_url, p.github_url].filter(Boolean).join("  |  ") || "No contact fields detected")}</p>
    </div>

    ${
      cv.professional_summary
        ? `<div class="section-block"><h3>Professional Summary</h3><p>${esc(cv.professional_summary)}</p></div>`
        : ""
    }

    <div class="section-block">
      <h3>Extracted Skills (${cv.skills.length})</h3>
      <div class="badge-list">
        ${cv.skills.map((s) => `<span class="badge badge-req" title="${esc(s.category)}: ${esc(s.evidence)}">${esc(s.name)}</span>`).join("") || `<span class="meta-line">No skills detected</span>`}
      </div>
    </div>

    ${
      cv.work_experience.length
        ? `<div class="section-block">
            <h3>Work Experience (${cv.work_experience.length})</h3>
            ${cv.work_experience
              .map(
                (w) => `
              <div class="timeline-item">
                <div class="timeline-head">
                  <span>${esc(w.job_title || "Role")} ${w.company ? `@ ${esc(w.company)}` : ""}</span>
                  <span>${esc([w.start_date, w.end_date].filter(Boolean).join(" - "))}</span>
                </div>
                <div class="timeline-sub">${esc(w.location || "")}</div>
                ${w.responsibilities.length ? `<ul class="clean-list">${w.responsibilities.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>` : ""}
              </div>`
              )
              .join("")}
          </div>`
        : ""
    }

    ${
      cv.education.length
        ? `<div class="section-block">
            <h3>Education (${cv.education.length})</h3>
            ${cv.education
              .map(
                (e) => `
              <div class="timeline-item">
                <div class="timeline-head">
                  <span>${esc([e.degree, e.field_of_study].filter(Boolean).join(" in ") || e.education_level || "Education")}</span>
                  <span>${esc([e.start_date, e.end_date].filter(Boolean).join(" - "))}</span>
                </div>
                <div class="timeline-sub">${esc([e.institution, e.grade ? `Grade: ${e.grade}` : null].filter(Boolean).join(" • "))}</div>
              </div>`
              )
              .join("")}
          </div>`
        : ""
    }
  `;
}

function renderPipelineVisual(data) {
  const cv = data.cv.structured_cv;
  const jd = data.jd.structured_jd;

  const cvSkillSet = new Set((cv.skills || []).map((s) => (s.name || "").toLowerCase()));
  const reqSkills = jd.skills.required || [];
  const prefSkills = jd.skills.preferred || [];

  const matchedReq = reqSkills.filter((s) => cvSkillSet.has((s.name || "").toLowerCase()));
  const missingReq = reqSkills.filter((s) => !cvSkillSet.has((s.name || "").toLowerCase()));
  const matchedPref = prefSkills.filter((s) => cvSkillSet.has((s.name || "").toLowerCase()));

  const matchPct = reqSkills.length ? Math.round((matchedReq.length / reqSkills.length) * 100) : 100;

  return `
    <div class="stats-grid">
      <div class="stat-box">
        <div class="stat-label">Candidate</div>
        <div class="stat-value">${esc(cv.personal_information.full_name || data.cv.document.filename)}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Target Role</div>
        <div class="stat-value">${esc(jd.job_information.job_title || "Job Description")}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Required Skill Overlap</div>
        <div class="stat-value">${matchedReq.length} / ${reqSkills.length} (${matchPct}%)</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">CV Extraction Mode</div>
        <div class="stat-value">${data.cv.document.ocr_applied ? "OCR Fallback" : "Native Text"}</div>
      </div>
    </div>

    <div class="section-block">
      <h3>Matched Required Skills (${matchedReq.length})</h3>
      <div class="badge-list">
        ${matchedReq.map((s) => `<span class="badge badge-req">${esc(s.name)}</span>`).join("") || `<span class="meta-line">None</span>`}
      </div>
    </div>

    <div class="section-block">
      <h3>Missing Required Skills (${missingReq.length})</h3>
      <div class="badge-list">
        ${missingReq.map((s) => `<span class="badge badge-miss">${esc(s.name)}</span>`).join("") || `<span class="meta-line">None — all required skills present!</span>`}
      </div>
    </div>

    <div class="section-block">
      <h3>Matched Preferred Skills (${matchedPref.length})</h3>
      <div class="badge-list">
        ${matchedPref.map((s) => `<span class="badge badge-pref">${esc(s.name)}</span>`).join("") || `<span class="meta-line">None</span>`}
      </div>
    </div>
  `;
}

/* Form Handlers */
function setupForms() {
  // Sample loaders
  document.getElementById("load-sample-jd-btn").addEventListener("click", () => {
    document.querySelector('[data-jd-mode="url-text"]').click();
    document.getElementById("jd-url-input").value = SAMPLE_LINKEDIN_URL;
    document.getElementById("jd-text-input").value = SAMPLE_LINKEDIN_POST;
  });

  document.getElementById("jd-clear-btn").addEventListener("click", () => {
    document.getElementById("jd-url-input").value = "";
    document.getElementById("jd-text-input").value = "";
    document.getElementById("jd-html-input").value = "";
  });

  document.getElementById("pipeline-sample-jd-btn").addEventListener("click", () => {
    document.getElementById("pipeline-jd-url").value = SAMPLE_LINKEDIN_URL;
    document.getElementById("pipeline-jd-text").value = SAMPLE_LINKEDIN_POST;
  });

  // 1a. JD URL/Text/HTML Submit
  document.getElementById("jd-url-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("jd-submit-btn");
    const errBox = document.getElementById("jd-error-box");
    errBox.classList.add("hidden");
    btn.disabled = true;
    btn.textContent = "Extracting...";

    const body = {};
    const urlVal = document.getElementById("jd-url-input").value.trim();
    const textVal = document.getElementById("jd-text-input").value.trim();
    const htmlVal = document.getElementById("jd-html-input").value.trim();
    if (urlVal) body.url = urlVal;
    if (textVal) body.text = textVal;
    if (htmlVal) body.html = htmlVal;

    try {
      const { data, elapsedMs } = await apiRequest("/api/v1/jd/extract", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      state.lastJdJson = data;
      document.getElementById("jd-empty-state").classList.add("hidden");
      document.getElementById("jd-result-wrapper").classList.remove("hidden");
      document.getElementById("jd-response-meta").textContent =
        `200 OK in ${elapsedMs}ms • Source: ${data.source.platform || data.source.source_type}`;
      document.getElementById("jd-visual-pane").innerHTML = renderJdVisual(data);
      document.getElementById("jd-raw-text-pre").textContent = data.raw_text;
      document.getElementById("jd-json-pre").textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Extract Job Description";
    }
  });

  // 1b. JD File Upload Submit
  document.getElementById("jd-file-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("jd-file-input");
    const errBox = document.getElementById("jd-error-box");
    errBox.classList.add("hidden");
    if (!fileInput.files?.[0]) {
      errBox.textContent = "Please choose a PDF or Word document first.";
      errBox.classList.remove("hidden");
      return;
    }

    const forceOcr = document.getElementById("jd-force-ocr").checked;
    const formData = new FormData();
    formData.append("file", fileInput.files[0]);

    try {
      const { data, elapsedMs } = await apiRequest(
        `/api/v1/jd/extract-file?force_ocr=${forceOcr}`,
        { method: "POST", body: formData }
      );
      state.lastJdJson = data;
      document.getElementById("jd-empty-state").classList.add("hidden");
      document.getElementById("jd-result-wrapper").classList.remove("hidden");
      document.getElementById("jd-response-meta").textContent = `200 OK in ${elapsedMs}ms • File extracted`;
      document.getElementById("jd-visual-pane").innerHTML = renderJdVisual(data);
      document.getElementById("jd-raw-text-pre").textContent = data.raw_text;
      document.getElementById("jd-json-pre").textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    }
  });

  // 2. Document Text + OCR Submit
  document.getElementById("doc-extract-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("doc-file-input");
    const btn = document.getElementById("doc-submit-btn");
    const errBox = document.getElementById("doc-error-box");
    errBox.classList.add("hidden");
    if (!fileInput.files?.[0]) {
      errBox.textContent = "Please select a .pdf, .docx, or .doc file.";
      errBox.classList.remove("hidden");
      return;
    }

    btn.disabled = true;
    btn.textContent = "Processing Document...";
    const forceOcr = document.getElementById("doc-force-ocr").checked;
    const formData = new FormData();
    formData.append("file", fileInput.files[0]);

    try {
      const { data, elapsedMs } = await apiRequest(
        `/api/v1/documents/extract-text?force_ocr=${forceOcr}`,
        { method: "POST", body: formData }
      );
      document.getElementById("doc-empty-state").classList.add("hidden");
      document.getElementById("doc-result-wrapper").classList.remove("hidden");
      document.getElementById("doc-response-meta").textContent =
        `200 OK in ${elapsedMs}ms • ${data.ocr_applied ? `OCR (${data.ocr_engine})` : "Native Text"}`;
      document.getElementById("doc-visual-pane").innerHTML = renderDocVisual(data);
      document.getElementById("doc-json-pre").textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Extract Text";
    }
  });

  // 3. CV Structured Extraction Submit
  document.getElementById("cv-extract-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("cv-file-input");
    const btn = document.getElementById("cv-submit-btn");
    const errBox = document.getElementById("cv-error-box");
    errBox.classList.add("hidden");
    if (!fileInput.files?.[0]) {
      errBox.textContent = "Please select a candidate CV (.pdf, .docx, .doc).";
      errBox.classList.remove("hidden");
      return;
    }

    btn.disabled = true;
    btn.textContent = "Extracting CV...";
    const forceOcr = document.getElementById("cv-force-ocr").checked;
    const formData = new FormData();
    formData.append("file", fileInput.files[0]);

    try {
      const { data, elapsedMs } = await apiRequest(
        `/api/v1/cv/extract?force_ocr=${forceOcr}`,
        { method: "POST", body: formData }
      );
      state.lastCvJson = data;
      document.getElementById("cv-empty-state").classList.add("hidden");
      document.getElementById("cv-result-wrapper").classList.remove("hidden");
      document.getElementById("cv-response-meta").textContent =
        `200 OK in ${elapsedMs}ms • ${data.structured_cv.skills.length} skills extracted`;
      document.getElementById("cv-visual-pane").innerHTML = renderCvVisual(data);
      document.getElementById("cv-raw-text-pre").textContent = data.raw_text;
      document.getElementById("cv-json-pre").textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Extract Structured CV";
    }
  });

  // 4. Combined Pipeline Submit
  document.getElementById("pipeline-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("pipeline-cv-input");
    const btn = document.getElementById("pipeline-submit-btn");
    const errBox = document.getElementById("pipeline-error-box");
    errBox.classList.add("hidden");
    if (!fileInput.files?.[0]) {
      errBox.textContent = "Please upload a Candidate CV file.";
      errBox.classList.remove("hidden");
      return;
    }

    btn.disabled = true;
    btn.textContent = "Running Pipeline...";
    const formData = new FormData();
    formData.append("cv_file", fileInput.files[0]);
    formData.append("force_ocr", String(document.getElementById("pipeline-force-ocr").checked));
    const urlVal = document.getElementById("pipeline-jd-url").value.trim();
    const textVal = document.getElementById("pipeline-jd-text").value.trim();
    if (urlVal) formData.append("jd_url", urlVal);
    if (textVal) formData.append("jd_text", textVal);

    try {
      const { data, elapsedMs } = await apiRequest("/api/v1/extractions/cv-jd", {
        method: "POST",
        body: formData,
      });
      state.lastPipelineJson = data;
      document.getElementById("pipeline-empty-state").classList.add("hidden");
      document.getElementById("pipeline-result-wrapper").classList.remove("hidden");
      document.getElementById("pipeline-response-meta").textContent = `200 OK in ${elapsedMs}ms`;
      document.getElementById("pipeline-visual-pane").innerHTML = renderPipelineVisual(data);
      document.getElementById("pipeline-json-pre").textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Combined Extraction";
    }
  });

  // Download buttons
  document.getElementById("jd-download-json-btn").addEventListener("click", () =>
    downloadJson(state.lastJdJson, "jd_extracted.json")
  );
  document.getElementById("cv-download-json-btn").addEventListener("click", () =>
    downloadJson(state.lastCvJson, "cv_extracted.json")
  );
  document.getElementById("pipeline-download-json-btn").addEventListener("click", () =>
    downloadJson(state.lastPipelineJson, "cv_jd_pipeline.json")
  );
  document.getElementById("refresh-health-btn").addEventListener("click", checkHealth);
}

document.addEventListener("DOMContentLoaded", () => {
  setupTabs();
  setupDropzonesAndCopy();
  setupForms();
  checkHealth();
});
