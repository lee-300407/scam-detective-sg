(() => {
  const root = document.querySelector("[data-progress-page]");
  const progress = window.ScamProgress;

  if (!root || !progress) {
    return;
  }

  const catalog = progress.readCatalog();
  const headerRank = document.querySelector("[data-header-rank]");

  const els = {
    level: root.querySelector("[data-progress-level]"),
    rank: root.querySelector("[data-progress-rank]"),
    levelBar: root.querySelector("[data-progress-level-bar]"),
    levelFill: root.querySelector("[data-progress-level-fill]"),
    levelHint: root.querySelector("[data-progress-level-hint]"),
    points: root.querySelector("[data-progress-points]"),
    cases: root.querySelector("[data-progress-cases]"),
    correct: root.querySelector("[data-progress-correct]"),
    accuracy: root.querySelector("[data-progress-accuracy]"),
    badgeCount: root.querySelector("[data-badge-count]"),
    badgeTag: root.querySelector("[data-badge-tag]"),
    badgeGrid: root.querySelector("[data-badge-grid]"),
    historyList: root.querySelector("[data-history-list]"),
    historyEmpty: root.querySelector("[data-history-empty]"),
    resetButton: root.querySelector("[data-reset-progress]"),
    resetConfirm: root.querySelector("[data-reset-confirm]"),
    resetYes: root.querySelector("[data-reset-confirm-yes]"),
    resetNo: root.querySelector("[data-reset-confirm-no]"),
    resetStatus: root.querySelector("[data-reset-status]"),
  };

  const escapeHtml = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (character) => {
      const replacements = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      };
      return replacements[character];
    });

  const pluralize = (count, singular, plural) =>
    count === 1 ? singular : plural || `${singular}s`;

  const capitalize = (value) =>
    value ? value.charAt(0).toUpperCase() + value.slice(1) : "";

  const formatDateTime = (iso) => {
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) {
      return "";
    }
    try {
      return date.toLocaleString(undefined, {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch (_error) {
      return date.toLocaleString();
    }
  };

  const renderStats = (summary, badgeStates) => {
    const earnedCount = badgeStates.filter((badge) => badge.earned).length;
    const rankHint = summary.nextRank
      ? `${summary.pointsToNext} ${pluralize(summary.pointsToNext, "pt")} to Level ${
          summary.nextLevel
        } · ${summary.nextRank}`
      : "Top rank reached — keep sharpening your instincts";

    els.level.textContent = String(summary.level).padStart(2, "0");
    els.rank.textContent = summary.rank;
    els.levelFill.style.width = `${summary.levelProgress}%`;
    els.levelBar.setAttribute("aria-valuenow", String(summary.levelProgress));
    els.levelBar.setAttribute(
      "aria-label",
      summary.nextRank
        ? `Progress to level ${summary.nextLevel}: ${summary.nextRank}`
        : "Maximum level reached"
    );
    els.levelHint.textContent = rankHint;
    els.points.textContent = String(summary.totalPoints);
    els.cases.textContent = String(summary.casesCompleted);
    els.correct.textContent = String(summary.correctAnswers);
    els.accuracy.textContent = String(summary.accuracy);
    els.badgeCount.textContent = `${earnedCount} of ${badgeStates.length} earned`;
    els.badgeTag.textContent = `${earnedCount} of ${badgeStates.length} ${pluralize(
      badgeStates.length,
      "badge"
    )}`;

    if (headerRank) {
      headerRank.textContent = `Level ${summary.level} · ${summary.rank}`;
    }
  };

  const renderBadges = (badgeStates) => {
    els.badgeGrid.innerHTML = badgeStates
      .map(
        (badge) => `
          <article
            class="badge-card ${badge.earned ? "is-earned" : "is-locked"}"
            data-badge="${escapeHtml(badge.id)}"
            data-earned="${badge.earned}"
          >
            <span class="badge-card__icon" aria-hidden="true">
              <i data-lucide="${escapeHtml(badge.icon)}"></i>
            </span>
            <div class="badge-card__body">
              <div class="badge-card__head">
                <h3 class="badge-card__name">${escapeHtml(badge.name)}</h3>
                <span class="badge-card__status">
                  <i data-lucide="${badge.earned ? "circle-check" : "lock"}" aria-hidden="true"></i>
                  ${badge.earned ? "Earned" : "Locked"}
                </span>
              </div>
              <p class="badge-card__description">${escapeHtml(badge.description)}</p>
              ${
                badge.earned
                  ? ""
                  : `<p class="badge-card__progress">${escapeHtml(badge.progress)}</p>`
              }
            </div>
          </article>
        `
      )
      .join("");
  };

  const renderHistory = (state) => {
    const attempts = state.attempts.slice().reverse();
    const hasAttempts = attempts.length > 0;
    const investigationUrl = root.dataset.investigationUrl || "";

    els.historyEmpty.hidden = hasAttempts;
    els.historyList.hidden = !hasAttempts;

    els.historyList.innerHTML = attempts
      .map((attempt) => {
        const tone = attempt.isCorrect
          ? "correct"
          : attempt.decision === "unsure"
            ? "unsure"
            : "missed";
        const icon =
          tone === "correct"
            ? "circle-check"
            : tone === "unsure"
              ? "circle-help"
              : "circle-x";
        const outcome =
          tone === "correct"
            ? "Correct verdict"
            : tone === "unsure"
              ? "Marked unsure"
              : "Incorrect verdict";
        const decisionLabel =
          progress.DECISION_LABELS[attempt.decision] || attempt.decision;
        const replayHref = investigationUrl.replace(
          "__SCENARIO__",
          encodeURIComponent(attempt.scenarioId)
        );

        return `
          <li class="history-item">
            <span class="history-item__icon history-item__icon--${tone}" aria-hidden="true">
              <i data-lucide="${icon}"></i>
            </span>
            <div class="history-item__body">
              <div class="history-item__head">
                <h3 class="history-item__title">${escapeHtml(attempt.title)}</h3>
                <span class="history-item__score">${attempt.score} / ${attempt.maxScore} pts</span>
              </div>
              <p class="history-item__meta">
                <span class="difficulty-badge difficulty-badge--${escapeHtml(attempt.difficulty)}">${escapeHtml(
                  capitalize(attempt.difficulty)
                )}</span>
                <span>${outcome} &middot; chose ${escapeHtml(decisionLabel)}</span>
                <span>${escapeHtml(formatDateTime(attempt.completedAt))}</span>
              </p>
            </div>
            <a class="history-item__replay" href="${escapeHtml(replayHref)}" aria-label="Replay ${escapeHtml(
              attempt.title
            )}">
              Replay
              <i data-lucide="arrow-right" aria-hidden="true"></i>
            </a>
          </li>
        `;
      })
      .join("");
  };

  const renderAll = () => {
    const state = progress.readState();
    const summary = progress.summarize(state, catalog);
    const badgeStates = progress.evaluateBadges(summary);

    renderStats(summary, badgeStates);
    renderBadges(badgeStates);
    renderHistory(state);

    if (window.lucide) {
      window.lucide.createIcons();
    }
  };

  const closeConfirm = () => {
    els.resetConfirm.hidden = true;
    els.resetButton.hidden = false;
  };

  els.resetButton.addEventListener("click", () => {
    els.resetButton.hidden = true;
    els.resetConfirm.hidden = false;
    els.resetStatus.textContent = "";
    els.resetNo.focus();
  });

  els.resetNo.addEventListener("click", () => {
    closeConfirm();
    els.resetStatus.textContent = "";
    els.resetButton.focus();
  });

  els.resetYes.addEventListener("click", () => {
    const cleared = progress.reset();
    closeConfirm();
    renderAll();
    els.resetStatus.textContent = cleared
      ? "Progress reset. Your record is empty again."
      : "This browser did not allow local progress to be cleared.";
    els.resetButton.focus();
  });

  window.addEventListener("storage", (event) => {
    if (event.key === progress.STORAGE_KEY || event.key === null) {
      renderAll();
    }
  });

  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      renderAll();
    }
  });

  renderAll();
})();
