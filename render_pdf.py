<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Free P-Card Compliance Audit | P-Card Solutions</title>
<meta name="description" content="Upload a South Carolina P-Card reconciliation packet and get a free compliance checklist and PDF report in about a minute. No account needed.">
<link rel="icon" href="/static/logo.png">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Sora:wght@600;800&display=swap">
<link rel="stylesheet" href="/static/style.css">
</head>
<body>

<header class="topbar">
  <div class="container">
    <a class="brand" href="/">
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 140" width="257" height="50" role="img" aria-label="P-Card Solutions, Auditing &amp; Consulting">
        <defs>
          <linearGradient id="pcardCard" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stop-color="#1f74d6"/>
            <stop offset="1" stop-color="#0b2545"/>
          </linearGradient>
        </defs>
        <g transform="translate(0 23) scale(1.5)">
          <rect x="2" y="4" width="74" height="47" rx="6" fill="url(#pcardCard)"/>
          <rect x="10" y="15" width="12" height="9.5" rx="2" fill="#e5b746"/>
          <path d="M10 19.75 H22 M16 15 V24.5 M13 15 V19.75 M19 19.75 V24.5" stroke="#c0912a" stroke-width="0.8" fill="none"/>
          <path d="M27.5 16.5 A4.5 4.5 0 0 1 27.5 23 M30.5 14.5 A7.5 7.5 0 0 1 30.5 25 M33.5 12.5 A10.5 10.5 0 0 1 33.5 27" fill="none" stroke="#ffffff" stroke-width="1.5" stroke-linecap="round" opacity="0.85"/>
          <g fill="#ffffff" opacity="0.9">
            <rect x="10" y="33" width="10" height="2.6" rx="1.3"/>
            <rect x="23" y="33" width="10" height="2.6" rx="1.3"/>
            <rect x="36" y="33" width="10" height="2.6" rx="1.3"/>
            <rect x="49" y="33" width="10" height="2.6" rx="1.3"/>
          </g>
          <rect x="10" y="41" width="20" height="2.2" rx="1.1" fill="#ffffff" opacity="0.55"/>
          <circle cx="73" cy="47" r="12.5" fill="#1e8a56" stroke="#ffffff" stroke-width="3.2"/>
          <path d="M66.8 47.2 L71 51.3 L79.2 42.8" fill="none" stroke="#ffffff" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>
        </g>
        <text x="162" y="76" font-family="Sora, 'Arial Black', Arial, sans-serif" font-weight="800" font-size="46" fill="#0b2545" textLength="548" lengthAdjust="spacingAndGlyphs">P-CARD SOLUTIONS</text>
        <text x="164" y="110" font-family="Sora, Arial, sans-serif" font-weight="600" font-size="13" fill="#1a6fd1" textLength="286" lengthAdjust="spacing">AUDITING &amp; CONSULTING</text>
        <rect x="468" y="104.5" width="242" height="2" fill="#0b2545"/>
      </svg>
    </a>
    <nav class="nav">
      <a href="#how">How it works</a>
      <a href="#checks">What we check</a>
      <a href="#privacy">Privacy</a>
    </nav>
  </div>
</header>

<main>
  <section class="hero">
    <div class="container">
      <div>
        <div class="eyebrow">Free P-Card audit tool</div>
        <h1>Check a P-Card reconciliation packet in about a minute.</h1>
        <p class="lede">Upload the monthly statement, receipts and forms. You get a compliance score, a line-by-line checklist and a PDF report you can file with the packet.</p>
        <ul class="points">
          <li><span class="check"><svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2"><path d="M2.5 6.2l2.3 2.3 4.7-5"/></svg></span><div><b>Free, no account needed</b><span>Up to {{PER_DAY}} audits a day.</span></div></li>
          <li><span class="check"><svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2"><path d="M2.5 6.2l2.3 2.3 4.7-5"/></svg></span><div><b>Your documents are never stored</b><span>Files are read once and discarded.</span></div></li>
          <li><span class="check"><svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2"><path d="M2.5 6.2l2.3 2.3 4.7-5"/></svg></span><div><b>Built on South Carolina P-Card policy</b><span>Transaction limits, blocked MCCs, split purchases, signatures and more.</span></div></li>
        </ul>
      </div>

      <div class="card upload" id="uploadCard">
        <!-- choose files -->
        <div id="pickView">
          <h2>Upload your packet</h2>
          <p class="hint">Add every document for the month, in any order.</p>
          <div id="dropzone" class="dropzone" role="button" tabindex="0" aria-label="Choose files to upload">
            <div class="icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a1 1 0 001 1h14a1 1 0 001-1v-3"/></svg></div>
            <div class="line1">Drag files here or <u>browse</u></div>
            <div class="line2">PDF, PNG or JPG &middot; up to {{MAX_PAGES}} pages</div>
          </div>
          <input type="file" id="fileInput" multiple accept="application/pdf,image/png,image/jpeg">
          <ul id="fileList" class="files"></ul>
          <div id="pickError" class="alert hidden" role="alert"></div>
          <button id="runBtn" class="btn btn-primary btn-block" type="button" disabled>Run free audit</button>
          <div class="fine">Statement, receipts, STLO form, unblock email, certification form</div>
        </div>

        <!-- working -->
        <div id="workView" class="progress hidden" aria-live="polite">
          <h2>Auditing your packet</h2>
          <ul class="steps" id="steps">
            <li><span class="dot"></span>Reading your documents</li>
            <li><span class="dot"></span>Matching receipts to transactions</li>
            <li><span class="dot"></span>Checking limits, MCC codes and signatures</li>
            <li><span class="dot"></span>Scoring the checklist</li>
          </ul>
          <div class="fine">This usually takes 30 to 90 seconds. Keep this page open.</div>
        </div>
      </div>
    </div>
  </section>

  <!-- results -->
  <section id="results" class="results hidden">
    <div class="container">
      <div class="results-head">
        <div>
          <h2>Audit results</h2>
          <div class="meta" id="resultsMeta"></div>
        </div>
        <div class="actions">
          <button id="pdfBtn" class="btn btn-primary" type="button"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v12M7 11l5 5 5-5M5 20h14"/></svg>Download PDF report</button>
          <button id="againBtn" class="btn btn-ghost" type="button">Audit another packet</button>
        </div>
      </div>
      <div id="pdfError" class="alert hidden" role="alert" style="margin:-6px 0 16px;"></div>
      <div class="summary">
        <div class="card score" id="scoreCard"></div>
        <div class="stats" id="stats"></div>
      </div>
      <div class="card checklist" id="checklist"></div>
      <p class="disclaimer">This is an automated review to help with reconciliation, not an official audit determination. Confirm each finding against the source documents and your agency's P-Card policy.</p>
    </div>
  </section>

  <section class="section" id="how">
    <div class="container">
      <h2>How it works</h2>
      <p class="intro">The AI only reads the documents. Every pass or fail decision comes from fixed rules, so the same packet always gets the same result.</p>
      <div class="how">
        <div class="card"><div class="num">1</div><h3>Upload the packet</h3><p>Add the statement, receipts and any forms. They can be scans or photos, in any order.</p></div>
        <div class="card"><div class="num">2</div><h3>AI reads each document</h3><p>It works out which file is which and pulls out each transaction, receipt, MCC code and signature.</p></div>
        <div class="card"><div class="num">3</div><h3>Rules score the checklist</h3><p>Each item is checked against state P-Card rules. You get the score, the findings and a PDF report.</p></div>
      </div>
    </div>
  </section>

  <section class="section" id="checks">
    <div class="container">
      <h2>What we check</h2>
      <p class="intro">Nine checks drawn from the South Carolina State P-Card Policy.</p>
      <div class="checks">
        <div class="card"><span class="code">A</span><h3>Documentation</h3><p>Every transaction has a matching, itemized receipt.</p></div>
        <div class="card"><span class="code">E1</span><h3>Transaction limit</h3><p>Nothing over $2,500 without a signed STLO form.</p></div>
        <div class="card"><span class="code">E5</span><h3>Restricted lodging</h3><p>No charges with a restricted-lodging MCC.</p></div>
        <div class="card"><span class="code">E10</span><h3>Blocked MCCs</h3><p>No blocked merchant codes without an unblock request.</p></div>
        <div class="card"><span class="code">F</span><h3>Split purchases</h3><p>No same-day, same-vendor charges that add up past $2,500.</p></div>
        <div class="card"><span class="code">H</span><h3>Cardholder signature</h3><p>Signed on the Monthly Certification Form.</p></div>
        <div class="card"><span class="code">I</span><h3>Approver signature</h3><p>Supervisor or approver signed the certification.</p></div>
        <div class="card"><span class="code">J</span><h3>Liaison signature</h3><p>P-Card liaison signed the certification.</p></div>
        <div class="card"><span class="code">K</span><h3>Business purpose</h3><p>Each receipt explains why the purchase was made.</p></div>
      </div>
    </div>
  </section>

  <section class="section" id="privacy">
    <div class="container">
      <div class="card privacy">
        <div class="shield"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v6c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V6l7-3z"/><path d="M9 12l2 2 4-4"/></svg></div>
        <div>
          <h3>Your documents stay private</h3>
          <p>Uploaded files are held in memory only while the audit runs, then discarded. Nothing is saved to disk or kept on our servers, and there is no account to tie the audit to you.</p>
          <p>To read the documents, the files are sent securely to Anthropic's Claude AI, which does not use them to train its models.</p>
        </div>
      </div>
    </div>
  </section>
</main>

<footer>
  <div class="container">
    <div>&copy; <span id="year"></span> P-Card Solutions</div>
    <div class="legal">P-Card Solutions is an independent tool and is not affiliated with the State of South Carolina. Results are an automated review and are not an official audit determination.</div>
  </div>
</footer>

<script>
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ICON_OK = '<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M2.5 6.2l2.3 2.3 4.7-5"/></svg>';
const ICON_X = '<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M3 3l6 6M9 3l-6 6"/></svg>';
$("year").textContent = new Date().getFullYear();

let files = [], report = null, stepTimer = null;

/* ---------- files ---------- */
const dz = $("dropzone"), input = $("fileInput");
dz.addEventListener("click", () => input.click());
dz.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } });
dz.addEventListener("dragover", e => { e.preventDefault(); dz.classList.add("drag"); });
dz.addEventListener("dragleave", () => dz.classList.remove("drag"));
dz.addEventListener("drop", e => { e.preventDefault(); dz.classList.remove("drag"); addFiles(e.dataTransfer.files); });
input.addEventListener("change", () => { addFiles(input.files); input.value = ""; });

const OK_TYPES = ["application/pdf", "image/png", "image/jpeg"];
function addFiles(list) {
  hideError("pickError");
  const skipped = [];
  for (const f of list) (OK_TYPES.includes(f.type) ? files.push(f) : skipped.push(f.name));
  if (skipped.length) showError("pickError", "Skipped " + skipped.join(", ") + ". Only PDF, PNG and JPG files can be audited.");
  renderFiles();
}
function sizeLabel(b) { return b < 1048576 ? Math.max(1, Math.round(b / 1024)) + " KB" : (b / 1048576).toFixed(1) + " MB"; }
function renderFiles() {
  $("fileList").innerHTML = files.map((f, i) => `
    <li><span class="ftype">${f.type === "application/pdf" ? "PDF" : "IMG"}</span>
      <span class="fname" title="${esc(f.name)}">${esc(f.name)}</span>
      <span class="fsize">${sizeLabel(f.size)}</span>
      <button type="button" data-i="${i}" aria-label="Remove ${esc(f.name)}">${ICON_X}</button></li>`).join("");
  $("fileList").querySelectorAll("button").forEach(b => b.onclick = () => { files.splice(+b.dataset.i, 1); renderFiles(); });
  $("runBtn").disabled = files.length === 0;
  $("runBtn").textContent = files.length ? `Run free audit (${files.length} file${files.length === 1 ? "" : "s"})` : "Run free audit";
}
function showError(id, msg) { $(id).textContent = msg; $(id).classList.remove("hidden"); }
function hideError(id) { $(id).classList.add("hidden"); }

/* ---------- progress ---------- */
function startSteps() {
  const items = [...$("steps").children];
  items.forEach(li => { li.className = ""; li.querySelector(".dot").innerHTML = ""; });
  let i = 0;
  const advance = () => {
    if (i > 0) { items[i - 1].className = "done"; items[i - 1].querySelector(".dot").innerHTML = ICON_OK; }
    if (i < items.length) items[i].className = "active";
    i++;
  };
  advance();
  const delays = [7000, 12000, 14000];
  const next = () => { if (i < items.length && delays.length) stepTimer = setTimeout(() => { advance(); next(); }, delays.shift()); };
  next();
}
function stopSteps() { clearTimeout(stepTimer); }

/* ---------- run ---------- */
$("runBtn").onclick = async () => {
  hideError("pickError");
  $("pickView").classList.add("hidden"); $("workView").classList.remove("hidden");
  startSteps();
  try {
    const form = new FormData();
    for (const f of files) form.append("files", f, f.name);
    const resp = await fetch("/api/audit", { method: "POST", body: form });
    let data = {};
    try { data = await resp.json(); } catch (_) {}
    if (!resp.ok) throw new Error(data.detail || "The audit couldn't be completed. Please try again.");
    report = data;
    showResults(data);
  } catch (err) {
    $("workView").classList.add("hidden"); $("pickView").classList.remove("hidden");
    showError("pickError", err.message === "Failed to fetch" ? "Connection lost. Check your internet and try again." : err.message);
  } finally {
    stopSteps();
  }
};

/* ---------- results ---------- */
function showResults(r) {
  const s = r.summary, failed = s.total - s.compliant_count;
  const verdict = { pass: "Fully compliant", partial: "Needs attention", fail: "Significant issues" }[s.tier] || "Needs attention";
  const when = new Date(r.generated).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  $("resultsMeta").textContent = `${r.files.length} file${r.files.length === 1 ? "" : "s"} · ${r.pages} page${r.pages === 1 ? "" : "s"} · ${when}`;

  $("scoreCard").className = "card score tier-" + esc(s.tier);
  $("scoreCard").innerHTML = `<div class="ring" style="--p:${Number(s.pct) || 0}"><span>${esc(s.pct)}%</span></div>
    <div><div class="label">Overall compliance</div><div class="verdict">${verdict}</div></div>`;
  $("stats").innerHTML = `
    <div class="card stat good"><div class="n">${s.compliant_count}</div><div class="l">Checks passed</div></div>
    <div class="card stat ${failed ? "bad" : ""}"><div class="n">${failed}</div><div class="l">Checks failed</div></div>
    <div class="card stat"><div class="n">${s.total}</div><div class="l">Total checks</div></div>`;

  $("checklist").innerHTML = `<div class="row head"><div>Item</div><div>Check</div><div>Result</div><div>Findings</div></div>` +
    r.items.map(it => {
      const ok = it.compliant === "Y";
      return `<div class="row ${ok ? "" : "failed"}">
        <div class="code">${esc(it.id)}</div>
        <div class="chk"><div class="title">${esc(it.item)}</div><div class="crit">${esc(it.criteria)}</div></div>
        <div class="res"><span class="pill ${ok ? "pass" : "fail"}">${ok ? ICON_OK + "Pass" : ICON_X + "Fail"}</span></div>
        <div class="find">${esc(it.notes)}</div>
      </div>`;
    }).join("");

  hideError("pdfError");
  $("results").classList.remove("hidden");
  $("workView").classList.add("hidden"); $("pickView").classList.remove("hidden");
  files = []; renderFiles();
  $("results").scrollIntoView({ behavior: "smooth", block: "start" });
}

$("againBtn").onclick = () => {
  $("results").classList.add("hidden"); report = null;
  window.scrollTo({ top: 0, behavior: "smooth" });
};

$("pdfBtn").onclick = async () => {
  if (!report) return;
  const btn = $("pdfBtn"), label = btn.innerHTML;
  btn.disabled = true; btn.textContent = "Preparing PDF...";
  hideError("pdfError");
  try {
    const resp = await fetch("/api/report.pdf", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ report_token: report.report_token }),
    });
    if (!resp.ok) { let d = {}; try { d = await resp.json(); } catch (_) {} throw new Error(d.detail || "The PDF couldn't be created."); }
    const url = URL.createObjectURL(await resp.blob());
    const a = document.createElement("a");
    a.href = url; a.download = "PCard_Audit_Report.pdf";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  } catch (err) {
    showError("pdfError", err.message);
  } finally {
    btn.disabled = false; btn.innerHTML = label;
  }
};
</script>
</body>
</html>
