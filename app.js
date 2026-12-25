const STORAGE_KEY = 'oe1_ay2026_27_allocations_v1';

const BRANCHES = [
  { code: 'AIDS', label: 'CSE - Artificial and Data Science Engineering' },
  { code: 'Civil', label: 'Civil Engineering' },
  { code: 'Chem', label: 'Chemical Engineering' },
  { code: 'CSE', label: 'Computer Science and Engineering' },
  { code: 'ECE', label: 'Electrical and Computer Engineering' },
  { code: 'ECS', label: 'Electronics and Computer Science Engineering' },
  { code: 'E&TC', label: 'Electronics and Telecommunication Engineering' },
  { code: 'Instru', label: 'Instrumentation and Control Engineering' },
  { code: 'Mech', label: 'Mechanical Engineering' }
];

const ELECTIVES = [
  {
    id: 'prompt-engineering',
    name: 'Prompt Engineering',
    matrixTitle: 'Prompt Engineering',
    matrixTag: 'AIDS',
    hostBranch: 'AIDS',
    department: 'CSE - Artificial and Data Science Engineering',
    intake: 75,
    invalidBranches: ['AIDS'],
    invalidMdm: 'Artificial Intelligence'
  },
  {
    id: 'disaster-management',
    name: 'Disaster Management',
    matrixTitle: 'Disaster Management',
    matrixTag: 'Civil',
    hostBranch: 'Civil',
    department: 'Civil Engineering',
    intake: 150,
    invalidBranches: ['Civil'],
    invalidMdm: null
  },
  {
    id: 'ai-process-industry',
    name: 'Introduction to AI in Process Industry',
    matrixTitle: 'Intro to AI in Process Industry',
    matrixTag: 'Chem',
    hostBranch: 'Chem',
    department: 'Chemical Engineering',
    intake: 75,
    invalidBranches: [],
    invalidMdm: null
  },
  {
    id: 'information-security',
    name: 'Information Security',
    matrixTitle: 'Information Security',
    matrixTag: 'CSE',
    hostBranch: 'CSE',
    department: 'Computer Science and Engineering',
    intake: 150,
    invalidBranches: ['CSE'],
    invalidMdm: 'Cyber Security'
  },
  {
    id: 'sustainable-power',
    name: 'Sustainable Power Generation',
    matrixTitle: 'Sustainable Power Generation',
    matrixTag: 'ECE',
    hostBranch: 'ECE',
    department: 'Electrical and Computer Engineering',
    intake: 75,
    invalidBranches: ['ECE'],
    invalidMdm: null
  },
  {
    id: 'ipr',
    name: 'Intellectual Property Rights',
    matrixTitle: 'Intellectual Property Rights',
    matrixTag: 'ECS',
    hostBranch: 'ECS',
    department: 'Electronics and Computer Science Engineering',
    intake: 150,
    invalidBranches: [],
    invalidMdm: null
  },
  {
    id: 'digital-marketing',
    name: 'Digital Marketing',
    matrixTitle: 'Digital Marketing',
    matrixTag: 'EnTC',
    hostBranch: 'E&TC',
    department: 'Electronics and Telecommunication Engineering',
    intake: 75,
    invalidBranches: [],
    invalidMdm: null
  },
  {
    id: 'industrial-economics',
    name: 'Industrial Economics',
    matrixTitle: 'Industrial Economics',
    matrixTag: 'Instru',
    hostBranch: 'Instru',
    department: 'Instrumentation and Control Engineering',
    intake: 75,
    invalidBranches: ['Instru'],
    invalidMdm: null
  },
  {
    id: 'industrial-safety',
    name: 'Industrial Safety',
    matrixTitle: 'Industrial Safety',
    matrixTag: 'Mech',
    hostBranch: 'Mech',
    department: 'Mechanical Engineering',
    intake: 150,
    invalidBranches: ['Mech'],
    invalidMdm: null
  }
];

const SAMPLE_STUDENTS = [
  { id: '2026CSE001', name: 'Ananya Deshmukh', branch: 'CSE', mdm: 'None', electiveId: 'prompt-engineering' },
  { id: '2026AIDS014', name: 'Rohan Joshi', branch: 'AIDS', mdm: 'None', electiveId: 'information-security' },
  { id: '2026MECH022', name: 'Sneha Patil', branch: 'Mech', mdm: 'Artificial Intelligence', electiveId: 'disaster-management' },
  { id: '2026CHEM008', name: 'Kabir Verma', branch: 'Chem', mdm: 'None', electiveId: 'ai-process-industry' },
  { id: '2026ENTC019', name: 'Meera Nair', branch: 'E&TC', mdm: 'Cyber Security', electiveId: 'digital-marketing' },
  { id: '2026ECS031', name: 'Siddharth Rao', branch: 'ECS', mdm: 'None', electiveId: 'ipr' }
];

const state = {
  selectedBranch: 'AIDS',
  selectedMdm: 'None',
  filterMode: 'all',
  matrixHighlightBranch: 'AIDS',
  rosterQuery: '',
  allocations: loadAllocations()
};

function loadAllocations() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveAllocations() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state.allocations));
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function checkEligibility(elective, branchCode, mdm) {
  const branchRestricted = elective.invalidBranches.includes(branchCode);
  const mdmRestricted = Boolean(elective.invalidMdm && mdm === elective.invalidMdm);
  const valid = !branchRestricted && !mdmRestricted;

  const reasons = [];
  if (branchRestricted) {
    reasons.push(`Not valid for ${branchCode} home branch`);
  }
  if (mdmRestricted) {
    reasons.push(`Not valid for ${elective.invalidMdm} MDM`);
  }

  let reasonText = 'Eligible for your branch & MDM';
  if (reasons.length > 0) {
    reasonText = reasons.join(' & ');
  } else if (elective.invalidBranches.length === 0 && !elective.invalidMdm) {
    reasonText = 'Open to all 9 branches';
  }

  return { valid, branchRestricted, mdmRestricted, reasonText };
}

function getAllocationCounts() {
  const counts = Object.fromEntries(ELECTIVES.map((e) => [e.id, 0]));
  for (const item of state.allocations) {
    if (counts[item.electiveId] !== undefined) {
      counts[item.electiveId] += 1;
    }
  }
  return counts;
}

function showToast(message, type = 'success') {
  const banner = document.getElementById('toast-banner');
  banner.textContent = message;
  banner.className = `toast-banner ${type}`;
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    banner.classList.add('hidden');
  }, 4200);
}

function populateSelects() {
  const branchSelect = document.getElementById('branch-select');
  const matrixSelect = document.getElementById('matrix-branch-highlight');

  const branchOptions = BRANCHES.map(
    (b) => `<option value="${escapeHtml(b.code)}">${escapeHtml(b.code)} — ${escapeHtml(b.label)}</option>`
  ).join('');

  branchSelect.innerHTML = branchOptions;
  branchSelect.value = state.selectedBranch;

  matrixSelect.innerHTML = `<option value="">None</option>` + branchOptions;
  matrixSelect.value = state.matrixHighlightBranch;
}

function renderKpis() {
  const totalIntake = ELECTIVES.reduce((sum, e) => sum + e.intake, 0);
  const totalAllocated = state.allocations.length;
  const remaining = Math.max(0, totalIntake - totalAllocated);

  document.getElementById('kpi-electives').textContent = String(ELECTIVES.length);
  document.getElementById('kpi-intake').textContent = String(totalIntake);
  document.getElementById('kpi-allocated').textContent = String(totalAllocated);
  document.getElementById('kpi-remaining').textContent = String(remaining);
}

function renderProfileSummary() {
  const container = document.getElementById('profile-summary');
  const validCount = ELECTIVES.filter(
    (e) => checkEligibility(e, state.selectedBranch, state.selectedMdm).valid
  ).length;
  const invalidCount = ELECTIVES.length - validCount;

  container.innerHTML = `
    <div class="summary-stat-row">
      <span>Selected Branch</span>
      <strong>${escapeHtml(state.selectedBranch)}</strong>
    </div>
    <div class="summary-stat-row">
      <span>MDM Track</span>
      <strong>${escapeHtml(state.selectedMdm === 'None' ? 'None / Other' : state.selectedMdm)}</strong>
    </div>
    <div class="summary-stat-row">
      <span>Eligible Electives</span>
      <span class="badge badge-valid">✓ ${validCount} Valid</span>
    </div>
    <div class="summary-stat-row">
      <span>Restricted Electives</span>
      <span class="badge badge-invalid">✗ ${invalidCount} Not Valid</span>
    </div>
  `;
}

function renderElectives() {
  const grid = document.getElementById('electives-grid');
  const counts = getAllocationCounts();
  const subtitle = document.getElementById('courses-subtitle');

  const evaluated = ELECTIVES.map((elective) => ({
    elective,
    eligibility: checkEligibility(elective, state.selectedBranch, state.selectedMdm),
    allocated: counts[elective.id] || 0
  }));

  const filtered = evaluated.filter((item) => {
    if (state.filterMode === 'valid') return item.eligibility.valid;
    if (state.filterMode === 'invalid') return !item.eligibility.valid;
    return true;
  });

  subtitle.textContent = `Showing ${filtered.length} of ${ELECTIVES.length} electives for ${state.selectedBranch} (${
    state.selectedMdm === 'None' ? 'No conflicting MDM' : `${state.selectedMdm} MDM`
  })`;

  if (filtered.length === 0) {
    grid.innerHTML = `<div class="card empty-state">No electives match the current filter.</div>`;
    return;
  }

  grid.innerHTML = filtered
    .map(({ elective, eligibility, allocated }) => {
      const remaining = Math.max(0, elective.intake - allocated);
      const pct = Math.min(100, Math.round((allocated / elective.intake) * 100));
      const isFull = remaining === 0;
      const canEnroll = eligibility.valid && !isFull;

      const mdmBadge = elective.invalidMdm
        ? `<span class="badge badge-mdm">MDM Restriction: ${escapeHtml(elective.invalidMdm)}</span>`
        : `<span class="badge badge-neutral">No MDM Restriction</span>`;

      return `
        <article class="elective-card ${eligibility.valid ? 'is-valid' : 'is-invalid'}">
          <div class="elective-card-top">
            <span class="dept-tag">Host: ${escapeHtml(elective.matrixTag)}</span>
            <span class="badge ${eligibility.valid ? 'badge-valid' : 'badge-invalid'}">
              ${eligibility.valid ? '✓ Valid' : '✗ Not Valid'}
            </span>
          </div>

          <div>
            <h3 class="elective-title">${escapeHtml(elective.name)}</h3>
            <p class="elective-dept">${escapeHtml(elective.department)}</p>
          </div>

          <div class="reason-box ${eligibility.valid ? 'valid' : 'invalid'}">
            ${escapeHtml(eligibility.reasonText)}
          </div>

          <div>${mdmBadge}</div>

          <div class="seat-meter">
            <div class="seat-meter-labels">
              <span>Seats: <strong>${remaining}</strong> / ${elective.intake} left</span>
              <span>${pct}% filled</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill ${isFull ? 'full' : ''}" style="width: ${pct}%"></div>
            </div>
          </div>

          <div class="elective-card-footer">
            <span class="muted">Intake: <strong>${elective.intake}</strong></span>
            <button
              type="button"
              class="btn btn-primary btn-sm enroll-btn"
              data-elective-id="${escapeHtml(elective.id)}"
              ${canEnroll ? '' : 'disabled'}
            >
              ${isFull ? 'Intake Full' : eligibility.valid ? 'Allocate Seat' : 'Restricted'}
            </button>
          </div>
        </article>
      `;
    })
    .join('');
}

function renderMatrix() {
  const headRow = document.getElementById('matrix-head-row');
  const body = document.getElementById('matrix-body');
  const highlight = state.matrixHighlightBranch;

  headRow.innerHTML =
    `<th>Open Elective ↓ / Branch →</th>` +
    BRANCHES.map(
      (b) =>
        `<th class="${highlight === b.code ? 'col-highlight' : ''}">${escapeHtml(b.code)}</th>`
    ).join('') +
    `<th>Invalid for MDM</th>`;

  body.innerHTML = ELECTIVES.map((elective) => {
    const branchCells = BRANCHES.map((branch) => {
      const isValid = !elective.invalidBranches.includes(branch.code);
      const isHighlighted = highlight === branch.code ? 'col-highlight' : '';
      return `
        <td
          class="matrix-cell ${isValid ? 'cell-valid' : 'cell-invalid'} ${isHighlighted}"
          data-elective-id="${escapeHtml(elective.id)}"
          data-branch-code="${escapeHtml(branch.code)}"
          title="Click for ${escapeHtml(branch.code)} × ${escapeHtml(elective.name)} details"
        >
          ${isValid ? '✓' : '✗'}
        </td>
      `;
    }).join('');

    const mdmCell = elective.invalidMdm
      ? `<span class="badge badge-invalid">${escapeHtml(elective.invalidMdm)} ✗</span>`
      : `<span class="muted">—</span>`;

    return `
      <tr>
        <td class="course-col">
          ${escapeHtml(elective.matrixTitle)}
          <span class="matrix-sub">(${escapeHtml(elective.matrixTag)}) • Intake ${elective.intake}</span>
        </td>
        ${branchCells}
        <td>${mdmCell}</td>
      </tr>
    `;
  }).join('');
}

function renderIntakeTable() {
  const tbody = document.getElementById('intake-body');
  const totalRow = document.getElementById('intake-total-row');
  const counts = getAllocationCounts();

  let totalIntake = 0;
  let totalAllocated = 0;

  tbody.innerHTML = ELECTIVES.map((e) => {
    const allocated = counts[e.id] || 0;
    const remaining = Math.max(0, e.intake - allocated);
    const pct = Math.min(100, Math.round((allocated / e.intake) * 100));

    totalIntake += e.intake;
    totalAllocated += allocated;

    return `
      <tr>
        <td>${escapeHtml(e.department)}</td>
        <td><strong>${escapeHtml(e.name)}</strong></td>
        <td><span class="dept-tag">${escapeHtml(e.matrixTag)}</span></td>
        <td class="num">${e.intake}</td>
        <td class="num">${allocated}</td>
        <td class="num"><strong>${remaining}</strong></td>
        <td style="min-width: 140px;">
          <div class="progress-track">
            <div class="progress-fill ${remaining === 0 ? 'full' : ''}" style="width: ${pct}%"></div>
          </div>
        </td>
        <td>
          ${
            e.invalidMdm
              ? `<span class="badge badge-invalid">${escapeHtml(e.invalidMdm)} ✗</span>`
              : '<span class="muted">—</span>'
          }
        </td>
      </tr>
    `;
  }).join('');

  totalRow.innerHTML = `
    <td colspan="3">Total across ${ELECTIVES.length} Departments</td>
    <td class="num">${totalIntake}</td>
    <td class="num">${totalAllocated}</td>
    <td class="num">${totalIntake - totalAllocated}</td>
    <td colspan="2"></td>
  `;
}

function renderRoster() {
  const tbody = document.getElementById('roster-body');
  const q = state.rosterQuery.trim().toLowerCase();
  const electiveById = Object.fromEntries(ELECTIVES.map((e) => [e.id, e]));

  const rows = state.allocations.filter((entry) => {
    if (!q) return true;
    const elective = electiveById[entry.electiveId];
    const haystack = [
      entry.id,
      entry.name,
      entry.branch,
      entry.mdm,
      elective ? elective.name : '',
      elective ? elective.department : ''
    ]
      .join(' ')
      .toLowerCase();
    return haystack.includes(q);
  });

  if (rows.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="7" class="empty-state">
          ${
            state.allocations.length === 0
              ? 'No student allocations yet. Allocate a seat from Eligibility & Registration or click "Load Sample Students".'
              : 'No allocations match your search.'
          }
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = rows
    .map((entry) => {
      const elective = electiveById[entry.electiveId];
      return `
        <tr>
          <td><code>${escapeHtml(entry.id)}</code></td>
          <td><strong>${escapeHtml(entry.name)}</strong></td>
          <td>${escapeHtml(entry.branch)}</td>
          <td>${escapeHtml(entry.mdm === 'None' ? '—' : entry.mdm)}</td>
          <td>${escapeHtml(elective ? elective.name : entry.electiveId)}</td>
          <td>${escapeHtml(elective ? elective.matrixTag : '—')}</td>
          <td class="num">
            <button
              type="button"
              class="btn btn-danger-outline btn-sm remove-allocation-btn"
              data-student-id="${escapeHtml(entry.id)}"
            >
              Remove
            </button>
          </td>
        </tr>
      `;
    })
    .join('');
}

function renderAll() {
  renderKpis();
  renderProfileSummary();
  renderElectives();
  renderMatrix();
  renderIntakeTable();
  renderRoster();
}

function handleEnroll(electiveId) {
  const nameInput = document.getElementById('student-name');
  const idInput = document.getElementById('student-id');
  const name = nameInput.value.trim();
  const studentId = idInput.value.trim().toUpperCase();

  if (!name || !studentId) {
    showToast('Please enter both Student Name and PRN / Roll Number before allocating.', 'error');
    if (!name) nameInput.focus();
    else idInput.focus();
    return;
  }

  const elective = ELECTIVES.find((e) => e.id === electiveId);
  if (!elective) return;

  const eligibility = checkEligibility(elective, state.selectedBranch, state.selectedMdm);
  if (!eligibility.valid) {
    showToast(`Allocation blocked: ${eligibility.reasonText}.`, 'error');
    return;
  }

  const counts = getAllocationCounts();
  if ((counts[elective.id] || 0) >= elective.intake) {
    showToast(`Allocation blocked: ${elective.name} has reached its intake of ${elective.intake}.`, 'error');
    return;
  }

  const duplicate = state.allocations.find((a) => a.id.toUpperCase() === studentId);
  if (duplicate) {
    showToast(`PRN / Roll No ${studentId} is already allocated. Remove existing allocation first.`, 'error');
    return;
  }

  state.allocations.unshift({
    id: studentId,
    name,
    branch: state.selectedBranch,
    mdm: state.selectedMdm,
    electiveId: elective.id
  });
  saveAllocations();

  nameInput.value = '';
  idInput.value = '';
  renderAll();
  showToast(`Allocated ${name} (${studentId}) to ${elective.name}.`, 'success');
}

function exportCsv() {
  if (state.allocations.length === 0) {
    showToast('No allocations available to export.', 'error');
    return;
  }

  const electiveById = Object.fromEntries(ELECTIVES.map((e) => [e.id, e]));
  const csvCell = (val) => `"${String(val ?? '').replace(/"/g, '""')}"`;

  const header = ['PRN / Roll No', 'Student Name', 'Branch', 'MDM', 'Allocated Elective', 'Host Department'];
  const lines = [
    header.map(csvCell).join(','),
    ...state.allocations.map((a) => {
      const e = electiveById[a.electiveId];
      return [
        a.id,
        a.name,
        a.branch,
        a.mdm === 'None' ? 'None' : a.mdm,
        e ? e.name : a.electiveId,
        e ? e.department : ''
      ]
        .map(csvCell)
        .join(',');
    })
  ];

  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'open-elective-1-ay-2026-27-allocations.csv';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function bindEvents() {
  // Tabs
  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.dataset.tab;
      document.querySelectorAll('.tab-btn').forEach((b) => {
        const active = b === btn;
        b.classList.toggle('active', active);
        b.setAttribute('aria-selected', String(active));
      });
      document.querySelectorAll('.tab-panel').forEach((panel) => {
        panel.classList.toggle('active', panel.id === `tab-${target}`);
      });
    });
  });

  // Branch & MDM filters
  document.getElementById('branch-select').addEventListener('change', (e) => {
    state.selectedBranch = e.target.value;
    state.matrixHighlightBranch = e.target.value;
    document.getElementById('matrix-branch-highlight').value = e.target.value;
    renderAll();
  });

  document.getElementById('mdm-select').addEventListener('change', (e) => {
    state.selectedMdm = e.target.value;
    renderAll();
  });

  document.getElementById('reset-filter-btn').addEventListener('click', () => {
    document.getElementById('student-name').value = '';
    document.getElementById('student-id').value = '';
    state.selectedBranch = 'AIDS';
    state.selectedMdm = 'None';
    state.filterMode = 'all';
    state.matrixHighlightBranch = 'AIDS';
    document.getElementById('branch-select').value = 'AIDS';
    document.getElementById('mdm-select').value = 'None';
    document.getElementById('matrix-branch-highlight').value = 'AIDS';
    document.querySelectorAll('.chip').forEach((c) => c.classList.toggle('active', c.dataset.filter === 'all'));
    renderAll();
  });

  // Filter chips
  document.querySelectorAll('.chip').forEach((chip) => {
    chip.addEventListener('click', () => {
      state.filterMode = chip.dataset.filter;
      document.querySelectorAll('.chip').forEach((c) => c.classList.toggle('active', c === chip));
      renderElectives();
    });
  });

  // Enroll button delegation
  document.getElementById('electives-grid').addEventListener('click', (e) => {
    const btn = e.target.closest('.enroll-btn');
    if (btn && !btn.disabled) {
      handleEnroll(btn.dataset.electiveId);
    }
  });

  // Matrix branch highlight & cell inspector
  document.getElementById('matrix-branch-highlight').addEventListener('change', (e) => {
    state.matrixHighlightBranch = e.target.value;
    renderMatrix();
  });

  document.getElementById('matrix-body').addEventListener('click', (e) => {
    const cell = e.target.closest('.matrix-cell');
    if (!cell) return;
    const elective = ELECTIVES.find((el) => el.id === cell.dataset.electiveId);
    const branch = BRANCHES.find((b) => b.code === cell.dataset.branchCode);
    if (!elective || !branch) return;

    const branchValid = !elective.invalidBranches.includes(branch.code);
    const mdmNote = elective.invalidMdm
      ? `Additionally invalid for students pursuing the <strong>${escapeHtml(elective.invalidMdm)}</strong> MDM.`
      : 'No MDM restriction applies to this elective.';

    document.getElementById('matrix-inspector').innerHTML = `
      <strong>${escapeHtml(branch.code)} (${escapeHtml(branch.label)})</strong> ×
      <strong>${escapeHtml(elective.name)}</strong>:
      <span class="badge ${branchValid ? 'badge-valid' : 'badge-invalid'}">
        ${branchValid ? '✓ Valid' : '✗ Not Valid'}
      </span>
      — ${
        branchValid
          ? `${escapeHtml(branch.code)} students may opt for this elective (Intake: ${elective.intake}).`
          : `${escapeHtml(branch.code)} home-branch students cannot opt for their own department's elective.`
      }
      ${mdmNote}
    `;
  });

  // Roster actions
  document.getElementById('roster-search').addEventListener('input', (e) => {
    state.rosterQuery = e.target.value;
    renderRoster();
  });

  document.getElementById('roster-body').addEventListener('click', (e) => {
    const btn = e.target.closest('.remove-allocation-btn');
    if (!btn) return;
    const id = btn.dataset.studentId;
    state.allocations = state.allocations.filter((a) => a.id !== id);
    saveAllocations();
    renderAll();
  });

  document.getElementById('seed-demo-btn').addEventListener('click', () => {
    const existingIds = new Set(state.allocations.map((a) => a.id));
    let added = 0;
    for (const s of SAMPLE_STUDENTS) {
      if (!existingIds.has(s.id)) {
        state.allocations.push({ ...s });
        added += 1;
      }
    }
    saveAllocations();
    renderAll();
    showToast(added > 0 ? `Loaded ${added} sample student allocations.` : 'Sample students are already loaded.');
  });

  document.getElementById('export-csv-btn').addEventListener('click', exportCsv);

  document.getElementById('clear-allocations-btn').addEventListener('click', () => {
    state.allocations = [];
    saveAllocations();
    renderAll();
  });
}

document.addEventListener('DOMContentLoaded', () => {
  populateSelects();
  bindEvents();
  renderAll();
});
