(() => {
  const API_BASE = window.location.protocol === "file:" ? "http://127.0.0.1:5000" : "";
  const GRADES = ["O", "A+", "A", "B+", "B", "C", "U"];
  const DEFAULT_GRADE_POINTS = { O: 10, "A+": 9, A: 8, "B+": 7, B: 6, C: 5, U: 0 };

  const state = {
    editingId: null,
    deleteTargetId: null,
    settings: {
      credit_mode: "manual",
      auto_credit_value: "3",
      grade_mode: "auto",
      grade_points: { ...DEFAULT_GRADE_POINTS },
      institution_name: "Student Academic Portal",
      theme: "light",
    },
    subjects: [],
    records: [],
  };

  // DOM Helpers
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function showToast(message, type = "info") {
    const container = $("#toastContainer");
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3500);
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    state.settings.theme = theme;
  }

  // Navigation
  function navigateTo(page) {
    $$(".page").forEach((p) => p.classList.remove("active"));
    $(`#page-${page}`).classList.add("active");

    $$(".nav-item, .bottom-nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.page === page);
    });

    const titles = {
      calculator: "CGPA Calculator",
      history: "Student History",
      settings: "Settings",
    };
    $("#pageTitle").textContent = titles[page] || "CGPA Calculator";

    if (page === "history") {
      loadHistory();
    } else if (page === "settings") {
      renderSettingsForm();
    }
  }

  // Subject Row Management
  function createDefaultSubject() {
    const defaultCredit =
      state.settings.credit_mode === "auto"
        ? parseFloat(state.settings.auto_credit_value) || 3
        : 3;
    return { subject_name: "", credits: defaultCredit, grade: "O" };
  }

  function renderSubjects() {
    const tbody = $("#subjectsBody");
    tbody.innerHTML = "";
    const isAuto = state.settings.credit_mode === "auto";

    state.subjects.forEach((subj, index) => {
      const gp = state.settings.grade_points[subj.grade] ?? DEFAULT_GRADE_POINTS[subj.grade] ?? 0;
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${index + 1}</td>
        <td>
          <input type="text" class="subj-name" data-idx="${index}" placeholder="e.g., Data Structures" value="${escapeHtml(subj.subject_name)}" />
        </td>
        <td>
          <input type="number" class="subj-credits" data-idx="${index}" min="0.5" max="20" step="0.5" value="${subj.credits}" ${isAuto ? "readonly" : ""} />
        </td>
        <td>
          <select class="subj-grade" data-idx="${index}">
            ${GRADES.map((g) => `<option value="${g}" ${subj.grade === g ? "selected" : ""}>${g}</option>`).join("")}
          </select>
        </td>
        <td><span class="gp-pill">${gp}</span></td>
        <td>
          <button type="button" class="btn btn-ghost btn-sm remove-subj-btn" data-idx="${index}" title="Remove subject" ${state.subjects.length <= 1 ? "disabled" : ""}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
          </button>
        </td>
      `;
      tbody.appendChild(tr);
    });

    updateLiveCalculations();
  }

  function updateLiveCalculations() {
    let totalCredits = 0;
    let totalWeighted = 0;

    state.subjects.forEach((s) => {
      const cr = parseFloat(s.credits);
      const gp = parseFloat(state.settings.grade_points[s.grade] ?? DEFAULT_GRADE_POINTS[s.grade] ?? 0);
      if (!isNaN(cr) && cr > 0) {
        totalCredits += cr;
        totalWeighted += cr * gp;
      }
    });

    const gpa = totalCredits > 0 ? totalWeighted / totalCredits : 0;
    $("#liveGpa").textContent = gpa.toFixed(2);
    $("#liveCgpa").textContent = gpa.toFixed(2);
    $("#liveCredits").textContent = Number.isInteger(totalCredits) ? totalCredits : totalCredits.toFixed(1);
    $("#liveSubjectsCount").textContent = `${state.subjects.length} subject${state.subjects.length === 1 ? "" : "s"}`;
    $("#livePercentage").textContent = `${(gpa * 10).toFixed(1)}%`;
  }

  function setCreditMode(mode) {
    state.settings.credit_mode = mode;
    const isAuto = mode === "auto";
    const autoVal = parseFloat(state.settings.auto_credit_value) || 3;
    $("#creditModeSubtitle").textContent = isAuto
      ? `Credit Mode: Auto (${autoVal} credits for all subjects — configured in Settings)`
      : "Credit Mode: Manual (per subject — configured in Settings)";

    if (isAuto) {
      state.subjects.forEach((s) => (s.credits = autoVal));
    }
    renderSubjects();
  }

  // Validation
  function clearErrors() {
    $$(".field-error").forEach((el) => (el.textContent = ""));
    $$(".invalid").forEach((el) => el.classList.remove("invalid"));
  }

  function validateCalculatorForm() {
    clearErrors();
    let valid = true;

    for (let i = 0; i < state.subjects.length; i++) {
      const s = state.subjects[i];
      const cr = parseFloat(s.credits);
      if (isNaN(cr) || cr <= 0 || cr > 20) {
        showToast(`Subject #${i + 1}: Credits must be between 0.5 and 20.`, "error");
        valid = false;
        break;
      }
    }

    return valid;
  }

  async function saveRecord() {
    if (!validateCalculatorForm()) return;

    const payload = {
      student_name: $("#studentName").value.trim(),
      register_number: $("#registerNumber").value.trim(),
      semester: $("#semesterSelect").value.trim(),
      subjects: state.subjects.map((s) => ({
        subject_name: s.subject_name.trim(),
        credits: parseFloat(s.credits),
        grade: s.grade,
      })),
    };

    const isEdit = state.editingId !== null;
    const url = isEdit ? `${API_BASE}/api/records/${state.editingId}` : `${API_BASE}/api/records`;
    const method = isEdit ? "PUT" : "POST";

    try {
      const res = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Failed to save record.", "error");
        return;
      }

      $("#savedModalTitle").textContent = isEdit ? "Record Updated" : "Record Saved";
      $("#savedModalText").textContent = `${data.record.student_name} (${data.record.register_number}) — ${data.record.semester} | GPA: ${data.record.gpa.toFixed(2)} | CGPA: ${data.record.cgpa.toFixed(2)}`;
      $("#savedModal").hidden = false;
      resetCalculatorForm();
    } catch (err) {
      showToast("Network error while saving record.", "error");
    }
  }

  function resetCalculatorForm() {
    state.editingId = null;
    $("#editingBadge").hidden = true;
    $("#saveRecordBtn").textContent = "💾 Calculate & Save";
    $("#studentName").value = "";
    $("#registerNumber").value = "";
    $("#semesterSelect").value = "";
    $("#cgpaHint").textContent = "Current + saved semesters";
    clearErrors();
    state.subjects = [createDefaultSubject(), createDefaultSubject(), createDefaultSubject()];
    renderSubjects();
  }

  // History
  async function loadHistory() {
    const q = $("#historySearch").value.trim();
    const sem = $("#historySemesterFilter").value;
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (sem) params.set("semester", sem);

    try {
      const res = await fetch(`${API_BASE}/api/records?${params.toString()}`);
      const data = await res.json();
      state.records = data.records || [];
      renderHistory();
    } catch (err) {
      showToast("Failed to load history.", "error");
    }
  }

  function renderHistory() {
    const tbody = $("#historyBody");
    tbody.innerHTML = "";
    const emptyEl = $("#historyEmpty");

    $("#histTotalRecords").textContent = state.records.length;
    const uniqueRegs = new Set(state.records.map((r) => r.register_number.toLowerCase()));
    $("#histUniqueStudents").textContent = uniqueRegs.size;
    const avgGpa =
      state.records.length > 0
        ? state.records.reduce((acc, r) => acc + r.gpa, 0) / state.records.length
        : 0;
    $("#histAvgGpa").textContent = avgGpa.toFixed(2);
    $("#histAvgPercent").textContent = `${(avgGpa * 10).toFixed(1)}%`;

    if (state.records.length === 0) {
      emptyEl.hidden = false;
      return;
    }
    emptyEl.hidden = true;

    state.records.forEach((rec) => {
      const pct = (rec.cgpa * 10).toFixed(1);
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${escapeHtml(rec.student_name)}</strong></td>
        <td>${escapeHtml(rec.register_number)}</td>
        <td>${escapeHtml(rec.semester)}</td>
        <td><span class="gp-pill">${rec.gpa.toFixed(2)}</span></td>
        <td><strong>${rec.cgpa.toFixed(2)}</strong></td>
        <td>${pct}%</td>
        <td>${rec.total_credits}</td>
        <td>
          <div class="action-group">
            <button type="button" class="btn btn-secondary btn-sm edit-rec-btn" data-id="${rec.id}">Edit</button>
            <a class="btn btn-secondary btn-sm" href="${API_BASE}/api/export/excel?id=${rec.id}" title="Export Excel">XLSX</a>
            <a class="btn btn-secondary btn-sm" href="${API_BASE}/api/export/pdf?id=${rec.id}" title="Export PDF">PDF</a>
            <button type="button" class="btn btn-danger btn-sm del-rec-btn" data-id="${rec.id}" data-name="${escapeHtml(rec.student_name)}" title="Delete">Delete</button>
          </div>
        </td>
      `;
      tbody.appendChild(tr);
    });
  }

  async function editRecord(id) {
    try {
      const res = await fetch(`${API_BASE}/api/records/${id}`);
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Record not found.", "error");
        return;
      }
      const rec = data.record;
      state.editingId = rec.id;
      $("#editingBadge").hidden = false;
      $("#saveRecordBtn").textContent = "Update Record";
      $("#studentName").value = rec.student_name;
      $("#registerNumber").value = rec.register_number;
      $("#semesterSelect").value = rec.semester;
      state.subjects = rec.subjects.map((s) => ({
        subject_name: s.subject_name,
        credits: s.credits,
        grade: s.grade,
      }));
      navigateTo("calculator");
      renderSubjects();
      $("#liveCgpa").textContent = rec.cgpa.toFixed(2);
    } catch (err) {
      showToast("Failed to load record for editing.", "error");
    }
  }

  // Settings
  async function loadSettings() {
    try {
      const res = await fetch(`${API_BASE}/api/settings`);
      const data = await res.json();
      if (data.settings) {
        state.settings = data.settings;
        applyTheme(state.settings.theme || "light");
        $("#sidebarInstitution").textContent = state.settings.institution_name;
        setCreditMode(state.settings.credit_mode || "manual");
      }
    } catch (err) {
      console.error("Could not load settings", err);
    }
  }

  function renderSettingsForm() {
    $("#settingInstitution").value = state.settings.institution_name || "";
    $("#settingTheme").value = state.settings.theme || "light";
    $("#settingGradeMode").value = state.settings.grade_mode || "auto";

    const grid = $("#gradePointsGrid");
    grid.innerHTML = "";
    const isAutoGrade = $("#settingGradeMode").value === "auto";
    $("#gradeEditWarning").hidden = isAutoGrade;

    GRADES.forEach((g) => {
      const val = isAutoGrade
        ? DEFAULT_GRADE_POINTS[g]
        : state.settings.grade_points[g] ?? DEFAULT_GRADE_POINTS[g];
      const div = document.createElement("div");
      div.className = "grade-card";
      div.innerHTML = `
        <label for="gp-${g}">Grade ${g}</label>
        <input type="number" id="gp-${g}" data-grade="${g}" min="0" max="10" step="0.5" value="${val}" ${isAutoGrade ? "disabled" : ""} />
      `;
      grid.appendChild(div);
    });
  }

  async function saveSettings() {
    const gradeMode = $("#settingGradeMode").value;
    const gradePoints = {};
    GRADES.forEach((g) => {
      const input = $(`#gp-${g}`);
      gradePoints[g] = gradeMode === "auto" ? DEFAULT_GRADE_POINTS[g] : parseFloat(input.value) || 0;
    });

    const payload = {
      institution_name: $("#settingInstitution").value.trim() || "Student Academic Portal",
      theme: $("#settingTheme").value,
      credit_mode: "manual",
      auto_credit_value: 3,
      grade_mode: gradeMode,
      grade_points: gradePoints,
    };

    try {
      const res = await fetch(`${API_BASE}/api/settings`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Failed to save settings.", "error");
        return;
      }
      state.settings = data.settings;
      applyTheme(state.settings.theme);
      $("#sidebarInstitution").textContent = state.settings.institution_name;
      setCreditMode(state.settings.credit_mode);
      showToast("Settings saved!", "success");
    } catch (err) {
      showToast("Network error while saving settings.", "error");
    }
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // Event Listeners
  function bindEvents() {
    $$(".nav-item, .bottom-nav-item").forEach((btn) => {
      btn.addEventListener("click", () => navigateTo(btn.dataset.page));
    });

    const toggleTheme = () => {
      const next = state.settings.theme === "dark" ? "light" : "dark";
      applyTheme(next);
    };
    $("#themeToggleDesktop").addEventListener("click", toggleTheme);
    $("#themeToggleMobile").addEventListener("click", toggleTheme);

    $("#subjectsBody").addEventListener("input", (e) => {
      const idx = parseInt(e.target.dataset.idx, 10);
      if (isNaN(idx)) return;
      if (e.target.classList.contains("subj-name")) {
        state.subjects[idx].subject_name = e.target.value;
      } else if (e.target.classList.contains("subj-credits")) {
        state.subjects[idx].credits = e.target.value;
        updateLiveCalculations();
      }
    });

    $("#subjectsBody").addEventListener("change", (e) => {
      const idx = parseInt(e.target.dataset.idx, 10);
      if (isNaN(idx)) return;
      if (e.target.classList.contains("subj-grade")) {
        state.subjects[idx].grade = e.target.value;
        renderSubjects();
      }
    });

    $("#subjectsBody").addEventListener("click", (e) => {
      const btn = e.target.closest(".remove-subj-btn");
      if (!btn) return;
      const idx = parseInt(btn.dataset.idx, 10);
      if (state.subjects.length > 1) {
        state.subjects.splice(idx, 1);
        renderSubjects();
      }
    });

    $("#addSubjectBtn").addEventListener("click", () => {
      state.subjects.push(createDefaultSubject());
      renderSubjects();
    });

    $("#saveRecordBtn").addEventListener("click", saveRecord);
    $("#resetFormBtn").addEventListener("click", resetCalculatorForm);

    // History events
    $("#historySearch").addEventListener("input", loadHistory);
    $("#historySemesterFilter").addEventListener("change", loadHistory);
    $("#exportAllExcelBtn").addEventListener("click", () => {
      window.location.href = `${API_BASE}/api/export/excel`;
    });
    $("#exportAllPdfBtn").addEventListener("click", () => {
      window.location.href = `${API_BASE}/api/export/pdf`;
    });

    $("#historyBody").addEventListener("click", (e) => {
      const editBtn = e.target.closest(".edit-rec-btn");
      if (editBtn) {
        editRecord(editBtn.dataset.id);
        return;
      }
      const delBtn = e.target.closest(".del-rec-btn");
      if (delBtn) {
        state.deleteTargetId = delBtn.dataset.id;
        $("#deleteModalText").textContent = `Are you sure you want to permanently delete "${delBtn.dataset.name}"?`;
        $("#deleteModal").hidden = false;
      }
    });

    $("#cancelDeleteBtn").addEventListener("click", () => {
      state.deleteTargetId = null;
      $("#deleteModal").hidden = true;
    });

    $("#confirmDeleteBtn").addEventListener("click", async () => {
      if (!state.deleteTargetId) return;
      try {
        const res = await fetch(`${API_BASE}/api/records/${state.deleteTargetId}`, { method: "DELETE" });
        if (res.ok) {
          showToast("Record deleted.", "success");
          loadHistory();
        } else {
          showToast("Failed to delete record.", "error");
        }
      } catch (err) {
        showToast("Network error while deleting.", "error");
      } finally {
        state.deleteTargetId = null;
        $("#deleteModal").hidden = true;
      }
    });

    // Settings events
    $("#settingTheme").addEventListener("change", (e) => {
      applyTheme(e.target.value);
    });
    $("#closeSavedModalBtn").addEventListener("click", () => {
      $("#savedModal").hidden = true;
    });
    $("#savedModal").addEventListener("click", (e) => {
      if (e.target === $("#savedModal")) {
        $("#savedModal").hidden = true;
      }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        $("#savedModal").hidden = true;
        $("#deleteModal").hidden = true;
      }
    });
    $("#settingGradeMode").addEventListener("change", () => {
      state.settings.grade_mode = $("#settingGradeMode").value;
      renderSettingsForm();
    });
    $("#editGradePointsBtn").addEventListener("click", () => {
      state.settings.grade_mode = "manual";
      $("#settingGradeMode").value = "manual";
      renderSettingsForm();
      $("#gradeEditWarning").hidden = false;
    });
    $("#saveSettingsBtn").addEventListener("click", saveSettings);
    $("#resetSettingsBtn").addEventListener("click", () => {
      $("#settingInstitution").value = "Student Academic Portal";
      $("#settingTheme").value = "light";
      $("#settingGradeMode").value = "auto";
      renderSettingsForm();
    });
  }

  // Init
  async function init() {
    bindEvents();
    await loadSettings();
    state.subjects = [createDefaultSubject(), createDefaultSubject(), createDefaultSubject()];
    renderSubjects();
  }

  init();
})();
