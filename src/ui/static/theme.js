(() => {
  "use strict";

  const themes = {
    default: "Gốc",
    "light-violet": "Sáng — Xanh tím",
    "dark-pinkblue": "Tối — Hồng xanh",
    "dark-yellowpurple": "Tối — Vàng tím",
  };
  const themeKey = "math-studio-theme";
  const themeToggle = document.getElementById("theme-toggle");
  const themeOptions = document.getElementById("theme-options");
  let activeTheme = "default";
  let themeSlots = Object.keys(themes).slice(1);
  try {
    const saved = JSON.parse(localStorage.getItem(themeKey));
    if (Array.isArray(saved?.slots)) {
      const order = [saved.active, ...saved.slots];
      if (order.length === 4 && new Set(order).size === 4 && order.every((key) => Object.hasOwn(themes, key))) {
        activeTheme = saved.active;
        themeSlots = saved.slots;
      }
    }
  } catch { /* The current page can still use the palette. */ }

  function toggleThemePicker(open) {
    themeOptions.hidden = !open;
    themeToggle.setAttribute("aria-expanded", String(open));
  }

  function renderTheme() {
    document.documentElement.dataset.theme = activeTheme;
    themeToggle.title = `Bảng màu hiện tại: ${themes[activeTheme]}`;
    themeOptions.replaceChildren(...themeSlots.map((key, index) => {
      const dot = document.createElement("button");
      dot.className = "theme-dot";
      dot.type = "button";
      dot.dataset.theme = key;
      dot.title = themes[key];
      dot.setAttribute("aria-label", themes[key]);
      dot.addEventListener("click", () => {
        themeSlots[index] = activeTheme;
        activeTheme = key;
        try { localStorage.setItem(themeKey, JSON.stringify({active: activeTheme, slots: themeSlots})); }
        catch { /* The theme still applies to this page. */ }
        renderTheme();
        themeOptions.children[index].focus();
      });
      return dot;
    }));
  }

  const picker = themeToggle.parentElement;
  let preview = false;
  picker.addEventListener("pointerenter", (event) => {
    const history = document.getElementById("pf-log");
    if (event.pointerType === "mouse" && history && !history.hidden && themeOptions.hidden) {
      preview = true;
      toggleThemePicker(true);
    }
  });
  picker.addEventListener("pointerleave", () => {
    if (preview && !themeOptions.contains(document.activeElement)) toggleThemePicker(false);
    preview = false;
  });
  themeToggle.addEventListener("click", () => {
    toggleThemePicker(preview || themeOptions.hidden);
    preview = false;
  });
  themeToggle.parentElement.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      preview = false;
      themeToggle.focus();
      toggleThemePicker(false);
    }
  });
  renderTheme();
})();
