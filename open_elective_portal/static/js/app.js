document.addEventListener("DOMContentLoaded", () => {
  // Mobile sidebar toggle
  const sidebar = document.getElementById("portalSidebar");
  const toggleBtn = document.getElementById("sidebarToggleBtn");
  if (sidebar && toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
    });
  }

  // Student elective confirmation modal population
  const confirmModalEl = document.getElementById("confirmSelectionModal");
  if (confirmModalEl) {
    confirmModalEl.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      document.getElementById("modalElectiveId").value = btn.getAttribute("data-elective-id") || "";
      document.getElementById("modalElectiveTitle").textContent = btn.getAttribute("data-elective-title") || "";
      document.getElementById("modalElectiveDept").textContent = btn.getAttribute("data-elective-dept") || "";
      document.getElementById("modalElectiveSeats").textContent = btn.getAttribute("data-elective-seats") || "";
    });
  }

  // Loading indicator on form submission
  document.querySelectorAll("form[data-loading='true']").forEach((form) => {
    form.addEventListener("submit", () => {
      const submitBtn = form.querySelector("button[type='submit']");
      if (submitBtn) {
        submitBtn.disabled = true;
        const original = submitBtn.innerHTML;
        submitBtn.dataset.originalHtml = original;
        submitBtn.innerHTML =
          '<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Processing...';
      }
    });
  });

  // Admin Edit Department Modal
  const editDeptModal = document.getElementById("editDepartmentModal");
  if (editDeptModal) {
    editDeptModal.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      document.getElementById("editDeptId").value = btn.getAttribute("data-id");
      document.getElementById("editDeptCode").value = btn.getAttribute("data-code");
      document.getElementById("editDeptShort").value = btn.getAttribute("data-short");
      document.getElementById("editDeptName").value = btn.getAttribute("data-name");
    });
  }

  // Admin Edit Elective Modal
  const editElectiveModal = document.getElementById("editElectiveModal");
  if (editElectiveModal) {
    editElectiveModal.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      document.getElementById("editElectiveId").value = btn.getAttribute("data-id");
      document.getElementById("editElectiveCode").value = btn.getAttribute("data-code");
      document.getElementById("editElectiveTitle").value = btn.getAttribute("data-title");
      document.getElementById("editElectiveDept").value = btn.getAttribute("data-dept");
      document.getElementById("editElectiveIntake").value = btn.getAttribute("data-intake");
      const mdmTrackEl = document.getElementById("editElectiveMdmTrack");
      if (mdmTrackEl) {
        mdmTrackEl.value = btn.getAttribute("data-mdm-track") || "None";
      }
      document.getElementById("editElectiveMdm").value = btn.getAttribute("data-mdm") || "";
    });
  }

  // Admin Delete Student Modal
  const deleteStudentModal = document.getElementById("deleteStudentModal");
  if (deleteStudentModal) {
    deleteStudentModal.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      document.getElementById("deleteStudentId").value = btn.getAttribute("data-student-id") || "";
      document.getElementById("deleteStudentName").textContent = btn.getAttribute("data-student-name") || "";
      document.getElementById("deleteStudentRoll").textContent =
        "Roll No: " + (btn.getAttribute("data-student-roll") || "");
    });
  }

  // Eligibility Matrix label live sync
  document.querySelectorAll(".matrix-checkbox").forEach((checkbox) => {
    checkbox.addEventListener("change", () => {
      const label = checkbox.closest("td").querySelector(".matrix-status-text");
      const cell = checkbox.closest("td");
      if (checkbox.checked) {
        label.textContent = "Valid";
        label.className = "matrix-status-text badge badge-valid";
        cell.classList.remove("table-danger");
      } else {
        label.textContent = "Invalid";
        label.className = "matrix-status-text badge badge-invalid";
        cell.classList.add("table-danger");
      }
    });
  });

  // Student dashboard client-side eligibility filter
  const studentFilterBtns = document.querySelectorAll("[data-student-filter]");
  if (studentFilterBtns.length) {
    studentFilterBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-student-filter");
        studentFilterBtns.forEach((b) => b.classList.toggle("active", b === btn));
        document.querySelectorAll("[data-elective-card]").forEach((card) => {
          const isEligible = card.getAttribute("data-eligible") === "1";
          if (mode === "eligible") {
            card.classList.toggle("d-none", !isEligible);
          } else if (mode === "ineligible") {
            card.classList.toggle("d-none", isEligible);
          } else {
            card.classList.remove("d-none");
          }
        });
      });
    });
  }
});
