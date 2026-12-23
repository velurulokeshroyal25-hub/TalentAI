/* TalentAI interactive UI enhancements (CSP-safe, zero inline handlers) */
document.addEventListener("DOMContentLoaded", () => {
  // 1. Drag-and-drop resume upload zones
  document.querySelectorAll("[data-dropzone]").forEach((zone) => {
    const input = zone.querySelector('input[type="file"]');
    const fileLabel = zone.querySelector("[data-file-label]");
    if (!input) return;

    const showFile = (file) => {
      if (fileLabel && file) {
        const kb = (file.size / 1024).toFixed(1);
        fileLabel.textContent = `Selected: ${file.name} (${kb} KB)`;
      }
    };

    zone.addEventListener("click", (e) => {
      if (e.target.tagName !== "BUTTON" && e.target.tagName !== "INPUT") {
        input.click();
      }
    });

    input.addEventListener("change", () => {
      if (input.files && input.files.length > 0) {
        showFile(input.files[0]);
      }
    });

    ["dragenter", "dragover"].forEach((evtName) => {
      zone.addEventListener(evtName, (e) => {
        e.preventDefault();
        zone.classList.add("dragover");
      });
    });

    ["dragleave", "drop"].forEach((evtName) => {
      zone.addEventListener(evtName, (e) => {
        e.preventDefault();
        zone.classList.remove("dragover");
      });
    });

    zone.addEventListener("drop", (e) => {
      const files = e.dataTransfer?.files;
      if (files && files.length > 0) {
        input.files = files;
        showFile(files[0]);
      }
    });
  });

  // 2. Confirm destructive actions without inline onclick
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      const msg = form.getAttribute("data-confirm") || "Are you sure?";
      if (!window.confirm(msg)) {
        e.preventDefault();
      }
    });
  });

  // 3. Toggle raw resume text drawer
  document.querySelectorAll("[data-toggle-target]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-toggle-target");
      const target = id ? document.getElementById(id) : null;
      if (!target) return;
      const hidden = target.hasAttribute("hidden");
      if (hidden) {
        target.removeAttribute("hidden");
        btn.textContent = btn.getAttribute("data-label-open") || "Hide Raw Text";
      } else {
        target.setAttribute("hidden", "");
        btn.textContent = btn.getAttribute("data-label-closed") || "Show Raw Text";
      }
    });
  });

  // 4. Multi-candidate compare shortcut button
  const compareBtn = document.querySelector("[data-compare-selected]");
  if (compareBtn) {
    compareBtn.addEventListener("click", () => {
      const checked = Array.from(document.querySelectorAll(".compare-check:checked"))
        .map((el) => el.value)
        .slice(0, 4);
      if (checked.length < 2) {
        window.alert("Select 2 to 4 candidates to compare side by side.");
        return;
      }
      window.location.href = `/compare?ids=${checked.join(",")}`;
    });
  }

  // 5. Auto-fill demo credentials convenience on login page
  document.querySelectorAll("[data-demo-fill]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const emailInput = document.getElementById("login-email");
      const passInput = document.getElementById("login-password");
      if (emailInput && passInput) {
        emailInput.value = btn.getAttribute("data-email") || "";
        passInput.value = btn.getAttribute("data-password") || "";
      }
    });
  });
});
