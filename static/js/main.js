(() => {
  if (window.lucide) {
    window.lucide.createIcons();
  }

  const header = document.querySelector("[data-site-header]");
  const toggle = header ? header.querySelector("[data-nav-toggle]") : null;
  const panel = header ? header.querySelector("[data-nav-panel]") : null;

  if (!header || !toggle || !panel) {
    return;
  }

  const setNavOpen = (isOpen) => {
    header.classList.toggle("is-nav-open", isOpen);
    toggle.setAttribute("aria-expanded", String(isOpen));
    toggle.setAttribute("aria-label", isOpen ? "Close navigation menu" : "Open navigation menu");
  };

  toggle.addEventListener("click", () => {
    setNavOpen(!header.classList.contains("is-nav-open"));
  });

  panel.addEventListener("click", (event) => {
    if (event.target.closest("a")) {
      setNavOpen(false);
    }
  });

  document.addEventListener("click", (event) => {
    if (header.classList.contains("is-nav-open") && !header.contains(event.target)) {
      setNavOpen(false);
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && header.classList.contains("is-nav-open")) {
      setNavOpen(false);
      toggle.focus();
    }
  });

  const desktopQuery = window.matchMedia("(min-width: 961px)");
  desktopQuery.addEventListener("change", (event) => {
    if (event.matches) {
      setNavOpen(false);
    }
  });
})();
