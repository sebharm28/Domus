const THEME_KEY = "domus-theme";

function getThemePreference() {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark" || saved === "system") return saved;
  } catch {
    /* private mode or blocked storage: stay on System */
  }
  return "system";
}

function resolveTheme(preference) {
  if (preference === "light" || preference === "dark") return preference;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function applyTheme(preference) {
  const resolved = resolveTheme(preference);
  document.documentElement.dataset.theme = resolved;
  document.documentElement.dataset.themePref = preference;
  document.querySelectorAll("[data-theme-choice]").forEach((button) => {
    button.setAttribute(
      "aria-pressed",
      button.dataset.themeChoice === preference ? "true" : "false",
    );
  });
  const themeColor = document.querySelector('meta[name="theme-color"]');
  if (themeColor) themeColor.setAttribute("content", resolved === "dark" ? "#1a1116" : "#f7eef2");
}

function initTheme() {
  applyTheme(getThemePreference());
  document.querySelectorAll("[data-theme-choice]").forEach((button) => {
    button.addEventListener("click", () => {
      const next = button.dataset.themeChoice;
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch {
        /* keep the choice for this view even if it cannot be stored */
      }
      applyTheme(next);
    });
  });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (getThemePreference() === "system") applyTheme("system");
  });
}

initTheme();

function bindForm(form) {
  const status = form.querySelector("[data-status]");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    let valid = true;
    form.querySelectorAll("[data-field]").forEach((field) => {
      const input = field.querySelector("input");
      const error = field.querySelector(".field-error");
      let message = "";
      if (input.validity.valueMissing) message = "Bitte ausfüllen.";
      else if (input.validity.typeMismatch) message = "Bitte eine gültige E-Mail eintragen.";
      field.classList.toggle("is-invalid", !input.validity.valid);
      if (error) error.textContent = message;
      if (!input.validity.valid) valid = false;
    });
    if (!status) return;
    status.textContent = valid
      ? "Gespeichert wird hier noch nichts. Diese Seite ist unabhängig von der Domus-App und noch nicht mit dem Server verbunden."
      : "Bitte die markierten Felder prüfen.";
  });
}

document.querySelectorAll("form[data-access-form]").forEach(bindForm);
