(() => {
  const root = document.querySelector("[data-investigation]");
  if (!root) {
    return;
  }

  const MAX_REASONING_LENGTH = 800;
  const MIN_REASONING_LENGTH = 10;
  const submitUrl = root.dataset.submitUrl;

  const workspace = root.querySelector("[data-workspace]");
  const report = root.querySelector("[data-report]");
  const form = root.querySelector("#investigation-form");
  if (!workspace || !report || !form) {
    return;
  }

  const segmentButtons = Array.from(root.querySelectorAll(".evidence-segment"));
  const segmentById = new Map(
    segmentButtons.map((button) => [button.dataset.segmentId, button])
  );
  const selectedIds = new Set();

  const selectionSummary = root.querySelector("[data-selection-summary]");
  const selectionEmpty = root.querySelector("[data-selection-empty]");
  const selectionChips = root.querySelector("[data-selection-chips]");
  const clearSelection = root.querySelector("[data-clear-selection]");

  const decisionInputs = Array.from(form.querySelectorAll('input[name="decision"]'));
  const reasoningInput = form.querySelector("[data-reasoning-input]");
  const reasoningCount = form.querySelector("[data-reasoning-count]");
  const submitButton = form.querySelector("[data-submit-button]");
  const submitLabel = form.querySelector("[data-submit-label]");
  const submitHint = form.querySelector("[data-submit-hint]");
  const formError = form.querySelector("[data-form-error]");

  const reportEls = {
    outcome: report.querySelector("[data-report-outcome]"),
    rating: report.querySelector("[data-report-rating]"),
    headline: report.querySelector("[data-report-headline]"),
    subline: report.querySelector("[data-report-subline]"),
    scoreRing: report.querySelector("[data-score-ring]"),
    score: report.querySelector("[data-report-score]"),
    max: report.querySelector("[data-report-max]"),
    correctVerdict: report.querySelector("[data-correct-verdict]"),
    playerVerdict: report.querySelector("[data-player-verdict]"),
    verdictSummary: report.querySelector("[data-verdict-summary]"),
    cluesKicker: report.querySelector("[data-clues-kicker]"),
    cluesTitle: report.querySelector("[data-clues-title]"),
    clueReview: report.querySelector("[data-clue-review]"),
    clueNote: report.querySelector("[data-clue-note]"),
    dangerPanel: report.querySelector("[data-danger-panel]"),
    dangerText: report.querySelector("[data-danger-text]"),
    nextSteps: report.querySelector("[data-next-steps]"),
    lessonText: report.querySelector("[data-lesson-text]"),
    breakdown: report.querySelector("[data-score-breakdown]"),
    reasoningNote: report.querySelector("[data-reasoning-note]"),
    reasoningFeedback: report.querySelector("[data-reasoning-feedback]"),
    reasoningKeywords: report.querySelector("[data-reasoning-keywords]"),
    progressUpdate: report.querySelector("[data-progress-update]"),
    progressUpdateTitle: report.querySelector("[data-progress-update-title]"),
    progressUpdateCopy: report.querySelector("[data-progress-update-copy]"),
    progressUpdateBadges: report.querySelector("[data-new-badges]"),
  };

  let isLoading = false;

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

  const getSelectedButtons = () =>
    Array.from(selectedIds)
      .map((id) => segmentById.get(id))
      .filter(Boolean);

  const updateSelectionUI = () => {
    const count = selectedIds.size;

    segmentButtons.forEach((button) => {
      const isSelected = selectedIds.has(button.dataset.segmentId);
      button.classList.toggle("is-selected", isSelected);
      button.setAttribute("aria-pressed", String(isSelected));
    });

    selectionSummary.textContent = `${count} selected`;
    selectionSummary.classList.toggle("has-selection", count > 0);
    selectionEmpty.hidden = count > 0;
    selectionChips.hidden = count === 0;
    clearSelection.disabled = count === 0;
    selectionChips.replaceChildren();

    getSelectedButtons().forEach((button) => {
      const id = button.dataset.segmentId;
      const text = button.textContent.trim();

      const chip = document.createElement("span");
      chip.className = "selection-chip";

      const label = document.createElement("span");
      label.className = "selection-chip__text";
      label.textContent = text;
      label.title = text;

      const removeButton = document.createElement("button");
      removeButton.type = "button";
      removeButton.className = "selection-chip__remove";
      removeButton.setAttribute("aria-label", `Remove flagged detail: ${text}`);
      removeButton.textContent = "×";
      removeButton.addEventListener("click", () => {
        selectedIds.delete(id);
        updateSelectionUI();
        const segment = segmentById.get(id);
        if (segment) {
          segment.focus();
        }
      });

      chip.append(label, removeButton);
      selectionChips.append(chip);
    });
  };

  const getDecision = () => {
    const checked = decisionInputs.find((input) => input.checked);
    return checked ? checked.value : "";
  };

  const getReasoning = () => reasoningInput.value.trim();

  const hideError = () => {
    formError.hidden = true;
    formError.textContent = "";
  };

  const showError = (message) => {
    formError.textContent = message;
    formError.hidden = false;
  };

  const updateDecisionUI = () => {
    decisionInputs.forEach((input) => {
      const option = input.closest(".decision-option");
      if (option) {
        option.classList.toggle("is-selected", input.checked);
      }
    });
  };

  const updateSubmitState = () => {
    const hasDecision = Boolean(getDecision());
    const hasReasoning = getReasoning().length >= MIN_REASONING_LENGTH;

    submitButton.disabled = isLoading || !hasDecision || !hasReasoning;

    if (isLoading) {
      submitHint.textContent = "Scoring your verdict, clues, and reasoning...";
    } else if (!hasDecision && !hasReasoning) {
      submitHint.textContent = "Choose a verdict and explain your reasoning to submit.";
    } else if (!hasDecision) {
      submitHint.textContent = "Now choose Scam, Legitimate, or Unsure.";
    } else if (!hasReasoning) {
      submitHint.textContent = "Add a sentence explaining your reasoning (at least 10 characters).";
    } else {
      submitHint.textContent = "Ready to submit. You can still edit your answer.";
    }
  };

  const setLoading = (loading) => {
    isLoading = loading;
    submitButton.classList.toggle("is-loading", loading);
    submitButton.setAttribute("aria-busy", String(loading));
    submitLabel.textContent = loading
      ? "Scoring your investigation..."
      : "Submit investigation";
    updateSubmitState();
  };

  const renderReport = (data) => {
    const {
      score,
      max_score: maxScore,
      rating,
      is_correct: isCorrect,
      verdict,
      breakdown,
      clues,
      false_flag_count: falseFlagCount,
    } = data;
    const debrief = data.report || {};
    const scorePercent = maxScore
      ? Math.max(0, Math.min(100, Math.round((score / maxScore) * 100)))
      : 0;

    reportEls.scoreRing.style.setProperty("--score-progress", scorePercent);
    reportEls.scoreRing.setAttribute(
      "aria-label",
      `Investigation score: ${score} out of ${maxScore}`
    );
    reportEls.score.textContent = score;
    reportEls.max.textContent = `/ ${maxScore}`;
    reportEls.rating.textContent = rating;

    if (isCorrect) {
      reportEls.outcome.className = "report-outcome report-outcome--correct";
      reportEls.outcome.innerHTML =
        '<i data-lucide="circle-check" aria-hidden="true"></i><span>Correct call</span>';
      reportEls.headline.textContent = "Case closed. You read it right.";
      reportEls.subline.textContent = `${rating} — you scored ${score} of ${maxScore} points. Review the debrief below to sharpen your instincts.`;
    } else if (verdict.player === "unsure") {
      reportEls.outcome.className = "report-outcome report-outcome--unsure";
      reportEls.outcome.innerHTML =
        '<i data-lucide="circle-help" aria-hidden="true"></i><span>Unsure</span>';
      reportEls.headline.textContent = "Case closed. Let's make the call clearer.";
      reportEls.subline.textContent = `The correct verdict is ${verdict.expected_label}. You scored ${score} of ${maxScore} points. See what gave it away below.`;
    } else {
      reportEls.outcome.className = "report-outcome report-outcome--missed";
      reportEls.outcome.innerHTML =
        '<i data-lucide="circle-x" aria-hidden="true"></i><span>Incorrect call</span>';
      reportEls.headline.textContent = "Case closed. Look closer next time.";
      reportEls.subline.textContent = `You chose ${verdict.player_label}, but this message is ${verdict.expected_label.toLowerCase()}. You scored ${score} of ${maxScore} points. The debrief shows what to spot.`;
    }

    reportEls.correctVerdict.className = `verdict-pill verdict-pill--${verdict.expected}`;
    reportEls.correctVerdict.textContent = verdict.expected_label;

    const playerWasCorrect = verdict.player === verdict.expected;
    reportEls.playerVerdict.className = `verdict-player ${
      playerWasCorrect ? "verdict-player--correct" : "verdict-player--missed"
    }`;
    reportEls.playerVerdict.textContent = `Your call: ${verdict.player_label} — ${
      playerWasCorrect ? "correct" : "not correct"
    }`;

    reportEls.verdictSummary.textContent = debrief.summary || "";

    const hasClues = clues.length > 0;
    reportEls.clueReview.innerHTML = "";

    if (hasClues) {
      const foundCount = clues.filter((clue) => clue.found).length;
      const missedCount = clues.length - foundCount;

      reportEls.cluesKicker.textContent = "Suspicious clues";
      reportEls.cluesTitle.textContent = `${clues.length} red ${
        pluralize(clues.length, "flag")
      } in this message`;
      reportEls.clueReview.innerHTML = clues
        .map((clue) => {
          const found = Boolean(clue.found);
          return `
            <article class="clue-card ${found ? "clue-card--found" : "clue-card--missed"}">
              <div class="clue-card__top">
                <span class="clue-card__status">
                  <i data-lucide="${found ? "check" : "x"}" aria-hidden="true"></i>
                  ${found ? "Found" : "Missed"}
                </span>
                <span class="clue-card__category">${escapeHtml(clue.category)}</span>
              </div>
              <h4 class="clue-card__title">${escapeHtml(clue.label)}</h4>
              ${
                clue.excerpt
                  ? `<p class="clue-card__excerpt">${escapeHtml(clue.excerpt)}</p>`
                  : ""
              }
              <p class="clue-card__explanation">${escapeHtml(clue.explanation)}</p>
            </article>
          `;
        })
        .join("");

      let note = "";
      if (falseFlagCount > 0) {
        note = `You also flagged ${falseFlagCount} neutral ${pluralize(
          falseFlagCount,
          "detail"
        )}. Not every unusual detail is a red flag — precision matters.`;
      } else if (missedCount === 0) {
        note = "You identified every red flag without over-flagging neutral details.";
      }
      reportEls.clueNote.textContent = note;
      reportEls.clueNote.hidden = !note;
    } else {
      reportEls.cluesKicker.textContent = "Clue review";
      reportEls.cluesTitle.textContent = "No suspicious clues — here is why it holds up";
      const signals = Array.isArray(debrief.legit_signals) ? debrief.legit_signals : [];
      reportEls.clueReview.innerHTML = signals
        .map(
          (signal) => `
            <div class="signal-item">
              <span class="signal-item__icon" aria-hidden="true">
                <i data-lucide="shield-check"></i>
              </span>
              <p>${escapeHtml(signal)}</p>
            </div>
          `
        )
        .join("");

      let note = "";
      if (falseFlagCount > 0) {
        note = `You flagged ${falseFlagCount} neutral ${pluralize(
          falseFlagCount,
          "detail"
        )} in a legitimate message. Verify first so real notices are not dismissed by mistake.`;
      }
      reportEls.clueNote.textContent = note;
      reportEls.clueNote.hidden = !note;
    }

    if (debrief.danger) {
      reportEls.dangerPanel.hidden = false;
      reportEls.dangerText.textContent = debrief.danger;
    } else {
      reportEls.dangerPanel.hidden = true;
      reportEls.dangerText.textContent = "";
    }

    reportEls.nextSteps.innerHTML = (debrief.next_steps || [])
      .map(
        (step, index) => `
          <li>
            <span class="step-number" aria-hidden="true">${index + 1}</span>
            <p>${escapeHtml(step)}</p>
          </li>
        `
      )
      .join("");
    reportEls.lessonText.textContent = debrief.lesson || "";

    const breakdownRows = [
      { label: "Verdict", ...breakdown.decision },
      { label: "Clue detection", ...breakdown.clues },
      { label: "Reasoning", ...breakdown.reasoning },
    ];
    reportEls.breakdown.innerHTML = breakdownRows
      .map((row) => {
        const percent = row.max
          ? Math.max(0, Math.min(100, Math.round((row.points / row.max) * 100)))
          : 0;
        return `
          <div class="breakdown-row">
            <div class="breakdown-row__head">
              <span>${escapeHtml(row.label)}</span>
              <strong>${row.points} / ${row.max}</strong>
            </div>
            <div class="breakdown-row__bar" aria-hidden="true">
              <span style="width: ${percent}%"></span>
            </div>
            <p class="breakdown-row__note">${escapeHtml(row.note)}</p>
          </div>
        `;
      })
      .join("");

    reportEls.reasoningNote.textContent = breakdown.reasoning.note;
    reportEls.reasoningFeedback.textContent = breakdown.reasoning.feedback;
    const matchedLabels = breakdown.reasoning.matched_labels || [];
    if (matchedLabels.length) {
      reportEls.reasoningKeywords.innerHTML = `
        <span class="keyword-summary__label">Signals your reasoning covered</span>
        <div class="keyword-chips">
          ${matchedLabels
            .map((label) => `<span class="keyword-chip">${escapeHtml(label)}</span>`)
            .join("")}
        </div>
      `;
    } else {
      reportEls.reasoningKeywords.innerHTML =
        '<p class="keyword-empty">No key clues or trust signals were named in your explanation.</p>';
    }
  };

  const recordProgress = (data) => {
    const progress = window.ScamProgress;
    if (!progress || !reportEls.progressUpdate) {
      return;
    }

    const verdict = data.verdict || {};
    const clueBreakdown = (data.breakdown && data.breakdown.clues) || {};
    const clues = Array.isArray(data.clues) ? data.clues : [];

    const outcome = progress.recordAttempt({
      scenarioId: root.dataset.scenarioId,
      title: root.dataset.scenarioTitle,
      difficulty: root.dataset.scenarioDifficulty,
      category: root.dataset.scenarioCategory,
      channel: root.dataset.scenarioChannel,
      expected: verdict.expected,
      decision: verdict.player,
      score: data.score,
      maxScore: data.max_score,
      cluesFound: clueBreakdown.found,
      cluesTotal: clueBreakdown.total,
      falseFlags: data.false_flag_count,
      foundLinkClueIds: clues
        .filter(
          (clue) => clue && clue.found && progress.isLinkClueCategory(clue.category)
        )
        .map((clue) => clue.id)
        .filter(Boolean),
    });

    reportEls.progressUpdate.hidden = false;

    if (!outcome.saved) {
      reportEls.progressUpdate.classList.add("is-warning");
      reportEls.progressUpdateTitle.textContent = "Progress could not be saved";
      reportEls.progressUpdateCopy.textContent =
        "Your score is shown below, but this browser blocked local storage. Check your privacy settings and try again.";
      reportEls.progressUpdateBadges.hidden = true;
      reportEls.progressUpdateBadges.innerHTML = "";
      return;
    }

    const summary = outcome.summary;
    reportEls.progressUpdate.classList.remove("is-warning");

    if (outcome.leveledUp) {
      reportEls.progressUpdateTitle.textContent = `Level up! You are now Level ${summary.level} · ${summary.rank}`;
      reportEls.progressUpdateCopy.textContent = `Your record now holds ${
        summary.totalPoints
      } pts across ${summary.casesCompleted} closed ${pluralize(
        summary.casesCompleted,
        "case"
      )}.`;
    } else {
      reportEls.progressUpdateTitle.textContent = "Progress saved on this device";
      reportEls.progressUpdateCopy.textContent = summary.nextRank
        ? `${summary.totalPoints} pts · Level ${summary.level} ${
            summary.rank
          }. ${summary.pointsToNext} ${pluralize(
            summary.pointsToNext,
            "pt"
          )} to Level ${summary.nextLevel} · ${summary.nextRank}.`
        : `${summary.totalPoints} pts · Level ${summary.level} ${summary.rank}. You have reached the top rank.`;
    }

    if (outcome.newBadges.length) {
      reportEls.progressUpdateBadges.hidden = false;
      reportEls.progressUpdateBadges.innerHTML = outcome.newBadges
        .map(
          (badge) => `
            <li class="badge-unlock">
              <span class="badge-unlock__icon" aria-hidden="true"><i data-lucide="${escapeHtml(badge.icon)}"></i></span>
              <span class="badge-unlock__copy">
                <strong>${escapeHtml(badge.name)}</strong>
                <small>Badge unlocked &middot; ${escapeHtml(badge.description)}</small>
              </span>
            </li>
          `
        )
        .join("");
    } else {
      reportEls.progressUpdateBadges.hidden = true;
      reportEls.progressUpdateBadges.innerHTML = "";
    }
  };

  const showReport = () => {
    workspace.hidden = true;
    report.hidden = false;

    if (window.lucide) {
      window.lucide.createIcons();
    }

    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    report.focus({ preventScroll: true });
    report.scrollIntoView({
      behavior: prefersReducedMotion ? "auto" : "smooth",
      block: "start",
    });
  };

  segmentButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const id = button.dataset.segmentId;
      if (selectedIds.has(id)) {
        selectedIds.delete(id);
      } else {
        selectedIds.add(id);
      }
      updateSelectionUI();
    });
  });

  clearSelection.addEventListener("click", () => {
    selectedIds.clear();
    updateSelectionUI();
  });

  decisionInputs.forEach((input) => {
    input.addEventListener("change", () => {
      hideError();
      updateDecisionUI();
      updateSubmitState();
    });
  });

  reasoningInput.addEventListener("input", () => {
    reasoningCount.textContent = `${reasoningInput.value.length} / ${MAX_REASONING_LENGTH}`;
    hideError();
    updateSubmitState();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (isLoading) {
      return;
    }

    const decision = getDecision();
    const reasoning = getReasoning();

    if (!decision) {
      showError("Choose Scam, Legitimate, or Unsure before submitting.");
      return;
    }
    if (reasoning.length < MIN_REASONING_LENGTH) {
      showError("Please explain your reasoning in at least a short sentence.");
      return;
    }

    hideError();
    setLoading(true);

    try {
      const response = await fetch(submitUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({
          decision,
          selected_segments: Array.from(selectedIds),
          reasoning,
        }),
      });

      let data = null;
      try {
        data = await response.json();
      } catch (_parseError) {
        data = null;
      }

      if (!response.ok) {
        throw new Error(
          (data && data.error) ||
            "We could not score your investigation. Please try again."
        );
      }
      if (!data || typeof data.score !== "number") {
        throw new Error(
          "The scoring service returned an unexpected response. Please try again."
        );
      }

      renderReport(data);
      recordProgress(data);
      showReport();
    } catch (error) {
      const message =
        error instanceof TypeError
          ? "We could not reach the scoring service. Check your connection and try again."
          : error.message;
      showError(message || "We could not score your investigation. Please try again.");
    } finally {
      setLoading(false);
    }
  });

  reasoningCount.textContent = `${reasoningInput.value.length} / ${MAX_REASONING_LENGTH}`;
  updateDecisionUI();
  updateSelectionUI();
  updateSubmitState();
})();
