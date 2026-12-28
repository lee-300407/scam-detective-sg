(() => {
  const filterButtons = Array.from(document.querySelectorAll("[data-filter]"));
  const missionCards = Array.from(document.querySelectorAll("[data-mission-card]"));
  const emptyState = document.querySelector("[data-mission-empty]");
  const progress = window.ScamProgress;

  const applyFilter = (filter) => {
    let visibleCount = 0;

    missionCards.forEach((card) => {
      const isVisible = filter === "all" || card.dataset.difficulty === filter;
      card.hidden = !isVisible;
      if (isVisible) {
        visibleCount += 1;
      }
    });

    filterButtons.forEach((button) => {
      const isActive = button.dataset.filter === filter;
      button.classList.toggle("is-active", isActive);
      button.setAttribute("aria-pressed", String(isActive));
    });

    if (emptyState) {
      emptyState.hidden = visibleCount !== 0;
    }
  };

  filterButtons.forEach((button) => {
    button.addEventListener("click", () => applyFilter(button.dataset.filter));
  });

  if (!progress) {
    return;
  }

  const setText = (selector, value) => {
    const element = document.querySelector(selector);
    if (element) {
      element.textContent = value;
    }
  };

  const renderMissionStatus = (status, entry) => {
    if (!entry) {
      status.hidden = true;
      status.classList.remove("is-solved");
      status.innerHTML = "";
      return;
    }
    const label = entry.isCorrect ? "Solved" : "Attempted";
    const icon = entry.isCorrect ? "circle-check" : "circle-help";
    status.hidden = false;
    status.classList.toggle("is-solved", entry.isCorrect);
    status.innerHTML = `<i data-lucide="${icon}" aria-hidden="true"></i><span>${label} &middot; ${entry.score}/${entry.maxScore}</span>`;
  };

  const hydrate = () => {
    const summary = progress.getSummary();

    setText("[data-header-rank]", `Level ${summary.level} · ${summary.rank}`);
    setText("[data-player-level]", String(summary.level).padStart(2, "0"));
    setText("[data-player-rank]", summary.rank);
    setText("[data-player-points]", String(summary.totalPoints));
    setText("[data-cases-completed]", String(summary.casesCompleted));
    setText("[data-player-accuracy]", `${summary.accuracy}%`);
    setText("[data-player-streak]", String(summary.currentStreak));
    setText("[data-streak-unit]", summary.currentStreak === 1 ? "case" : "cases");
    setText(
      "[data-level-hint]",
      summary.nextRank
        ? `${summary.pointsToNext} ${summary.pointsToNext === 1 ? "pt" : "pts"} to Level ${
            summary.nextLevel
          } · ${summary.nextRank}`
        : "Top rank reached — keep sharpening your instincts"
    );

    const levelBar = document.querySelector("[data-level-progress]");
    if (levelBar) {
      levelBar.setAttribute("aria-valuenow", String(summary.levelProgress));
      levelBar.setAttribute(
        "aria-label",
        summary.nextRank
          ? `Progress to level ${summary.nextLevel}: ${summary.nextRank}`
          : "Maximum level reached"
      );
      const fill = levelBar.querySelector("[data-level-fill]");
      if (fill) {
        fill.style.width = `${summary.levelProgress}%`;
      }
    }

    missionCards.forEach((card) => {
      const status = card.querySelector("[data-mission-status]");
      if (!status) {
        return;
      }
      renderMissionStatus(status, summary.bestByScenario[card.dataset.scenarioId]);
    });

    if (window.lucide) {
      window.lucide.createIcons();
    }
  };

  window.addEventListener("storage", (event) => {
    if (event.key === progress.STORAGE_KEY || event.key === null) {
      hydrate();
    }
  });

  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      hydrate();
    }
  });

  hydrate();
})();
