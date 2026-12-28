(() => {
  const clueControls = Array.from(document.querySelectorAll("[data-clue]"));
  const cluePanels = Array.from(document.querySelectorAll("[data-clue-panel]"));

  if (!clueControls.length || !cluePanels.length) {
    return;
  }

  const activateClue = (clueName) => {
    clueControls.forEach((control) => {
      const isActive = control.dataset.clue === clueName;
      control.classList.toggle("is-active", isActive);
      control.setAttribute("aria-pressed", String(isActive));
    });

    cluePanels.forEach((panel) => {
      panel.hidden = panel.dataset.cluePanel !== clueName;
    });
  };

  clueControls.forEach((control) => {
    control.addEventListener("click", () => activateClue(control.dataset.clue));
  });
})();
