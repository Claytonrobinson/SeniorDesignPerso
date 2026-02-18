const API_BASE = "http://127.0.0.1:5000";

let currentDocId = null;
let chart = null;

/* ---------------------------
   Helpers
--------------------------- */

function setStatus(text) {
  const el = document.getElementById("docStatus");
  if (el) el.textContent = text;
}

function setHealth(text) {
  const el = document.getElementById("healthText");
  if (el) el.textContent = text;
}

function setCount(n) {
  const el = document.getElementById("resultCount");
  if (el) el.textContent = String(n);
}

function escapeRegex(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/* ---------------------------
   Backend health check
--------------------------- */

document.getElementById("healthBtn").addEventListener("click", async () => {
  setHealth("Checking...");
  try {
    const res = await fetch(`${API_BASE}/api/health`);
    const data = await res.json();
    if (!res.ok) {
      setHealth("Backend error");
      return;
    }
    setHealth(`OK • PDFs in /data: ${data.pdfCountInData ?? "?"}`);
  } catch (e) {
    setHealth("Not reachable");
    console.error(e);
  }
});

/* ---------------------------
   Upload PDF
--------------------------- */

document.getElementById("uploadBtn").addEventListener("click", async () => {
  const fileInput = document.getElementById("pdfUpload");

  if (!fileInput.files.length) {
    alert("Please select a PDF first.");
    return;
  }

  const file = fileInput.files[0];
  const formData = new FormData();
  formData.append("file", file);

  setStatus("Uploading...");

  try {
    const response = await fetch(`${API_BASE}/api/upload`, {
      method: "POST",
      body: formData
    });

    const data = await response.json();

    if (!response.ok) {
      setStatus("Upload failed.");
      console.error(data);
      return;
    }

    currentDocId = data.docId;
    setStatus("Uploaded ✅ Ready to search.");

    // auto-switch to uploaded mode when upload succeeds
    document.getElementById("modeUploaded").checked = true;

  } catch (error) {
    setStatus("Server not reachable.");
    console.error(error);
  }
});

/* ---------------------------
   Search (Uploaded OR All)
--------------------------- */

document.getElementById("searchBtn").addEventListener("click", async () => {
  const query = document.getElementById("searchQuery").value.trim();
  const resultsList = document.getElementById("results");
  const dedupe = document.getElementById("dedupe")?.checked ?? true;

  const modeAll = document.getElementById("modeAll").checked;

  setCount(0);

  if (!query) {
    resultsList.innerHTML = `<li class="placeholder">Enter a keyword.</li>`;
    return;
  }

  // If searching uploaded mode, require upload first
  if (!modeAll && !currentDocId) {
    resultsList.innerHTML = `<li class="placeholder">Please upload a PDF first (or switch to “All Papers”).</li>`;
    return;
  }

  resultsList.innerHTML = `<li class="placeholder">Searching...</li>`;

  try {
    let response, data;

    if (modeAll) {
      // Search all PDFs in SD/data
      response = await fetch(`${API_BASE}/api/search_all`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          keyword: query,
          dedupe: dedupe,
          maxResults: 800,
          contextChars: 60
        })
      });
      data = await response.json();
    } else {
      // Search the uploaded PDF
      response = await fetch(`${API_BASE}/api/search`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          docId: currentDocId,
          keyword: query
        })
      });
      data = await response.json();
    }

    if (!response.ok) {
      resultsList.innerHTML = `<li class="placeholder">Error: ${data.error || "Unknown error"}</li>`;
      return;
    }

    const results = data.results || [];
    if (results.length === 0) {
      resultsList.innerHTML = `<li class="placeholder">No matches found.</li>`;
      setCount(0);
      return;
    }

    // Highlight keyword
    const re = new RegExp(escapeRegex(query), "gi");

    resultsList.innerHTML = "";
    setCount(results.length);

    // If modeAll, group by file for readability
    if (modeAll) {
      const grouped = {};
      for (const r of results) {
        const file = r.file || "Unknown.pdf";
        grouped[file] = grouped[file] || [];
        grouped[file].push(r);
      }

      Object.keys(grouped).sort().forEach((file) => {
        const header = document.createElement("li");
        header.className = "result-item";
        header.innerHTML = `<div class="result-meta">${file} • ${grouped[file].length} matches</div>`;
        resultsList.appendChild(header);

        grouped[file].forEach((r) => {
          const li = document.createElement("li");
          li.className = "result-item";
          const safeSnippet = (r.snippet || "").replace(re, (m) => `<mark>${m}</mark>`);
          li.innerHTML = `
            <div class="result-meta">Page ${r.page}</div>
            <div>${safeSnippet}</div>
          `;
          resultsList.appendChild(li);
        });
      });
    } else {
      results.forEach((r) => {
        const li = document.createElement("li");
        li.className = "result-item";
        const safeSnippet = (r.snippet || "").replace(re, (m) => `<mark>${m}</mark>`);
        li.innerHTML = `
          <div class="result-meta">Page ${r.page}</div>
          <div>${safeSnippet}</div>
        `;
        resultsList.appendChild(li);
      });
    }

  } catch (error) {
    resultsList.innerHTML = `<li class="placeholder">Search failed (backend not reachable).</li>`;
    console.error(error);
  }
});

/* ---------------------------
   Mock Optimization chart
--------------------------- */

document.getElementById("optBtn").addEventListener("click", () => {
  const metal = document.getElementById("metal").value || "Ni-Mo";
  const iterations = parseInt(document.getElementById("iterations").value) || 8;

  const labels = [];
  const data = [];
  let yieldValue = 45;

  for (let i = 1; i <= iterations; i++) {
    labels.push("Iter " + i);
    yieldValue += Math.random() * 3;
    data.push(yieldValue.toFixed(2));
  }

  const ctx = document.getElementById("yieldChart").getContext("2d");
  if (chart) chart.destroy();

  chart = new Chart(ctx, {
    type: "line",
    data: {
      labels: labels,
      datasets: [{
        label: `${metal} Yield (%)`,
        data: data,
        tension: 0.3
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false
    }
  });
});

/* ---------------------------
   Horizontal Pan slider
--------------------------- */

window.addEventListener("DOMContentLoaded", () => {
  const viewport = document.getElementById("panViewport");
  const slider = document.getElementById("panSlider");

  if (!viewport || !slider) return;

  function syncSlider() {
    const maxScroll = viewport.scrollWidth - viewport.clientWidth;
    slider.disabled = maxScroll <= 0;
    slider.value = "0";
    viewport.scrollLeft = 0;
  }

  syncSlider();
  window.addEventListener("resize", syncSlider);

  slider.addEventListener("input", () => {
    const maxScroll = viewport.scrollWidth - viewport.clientWidth;
    const pct = Number(slider.value) / 100;
    viewport.scrollLeft = maxScroll * pct;
  });

  viewport.addEventListener("scroll", () => {
    const maxScroll = viewport.scrollWidth - viewport.clientWidth;
    if (maxScroll <= 0) return;
    const pct = (viewport.scrollLeft / maxScroll) * 100;
    slider.value = String(Math.round(pct));
  });
});
