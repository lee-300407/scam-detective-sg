(() => {
  const root = document.querySelector("[data-analysis]");
  if (!root) {
    return;
  }

  const analyzeUrl = root.dataset.analyzeUrl;
  const aiConfigured = root.dataset.aiConfigured === "true";
  const minLength = Number(root.dataset.minLength) || 10;
  const maxLength = Number(root.dataset.maxLength) || 4000;

  const form = root.querySelector("#analysis-form");
  const inputPanel = root.querySelector(".analysis-input-panel");
  const textarea = root.querySelector("[data-message-input]");
  const counter = root.querySelector("[data-message-count]");
  const clearInput = root.querySelector("[data-clear-input]");
  const exampleButtons = Array.from(root.querySelectorAll("[data-example-fill]"));
  const formError = root.querySelector("[data-form-error]");
  const submitButton = root.querySelector("[data-analyze-button]");
  const submitLabel = root.querySelector("[data-analyze-label]");
  const submitHint = root.querySelector("[data-analyze-hint]");
  const loadingCard = root.querySelector("[data-analysis-loading]");
  const result = root.querySelector("[data-analysis-result]");

  if (
    !form ||
    !inputPanel ||
    !textarea ||
    !counter ||
    !clearInput ||
    !formError ||
    !submitButton ||
    !submitLabel ||
    !submitHint ||
    !loadingCard ||
    !result
  ) {
    return;
  }

  const els = {
    banner: result.querySelector("[data-risk-banner]"),
    badge: result.querySelector("[data-risk-badge]"),
    badgeAside: result.querySelector("[data-risk-badge-aside]"),
    headline: result.querySelector("[data-analysis-headline]"),
    summary: result.querySelector("[data-analysis-summary]"),
    scale: result.querySelector("[data-risk-scale]"),
    scaleSteps: Array.from(result.querySelectorAll("[data-risk-step]")),
    staleNote: result.querySelector("[data-stale-note]"),
    cluesTitle: result.querySelector("[data-clues-title]"),
    clueList: result.querySelector("[data-clue-list]"),
    clueEmpty: result.querySelector("[data-clue-empty]"),
    clueEmptyText: result.querySelector("[data-clue-empty-text]"),
    reasoning: result.querySelector("[data-reasoning-text]"),
    nextSteps: result.querySelector("[data-next-steps]"),
    meaning: result.querySelector("[data-risk-meaning]"),
    meaningText: result.querySelector("[data-risk-meaning-text]"),
    disclaimer: result.querySelector("[data-result-disclaimer]"),
    reset: result.querySelector("[data-reset-analysis]"),
  };

  const RISK_ICONS = {
    low: "shield",
    medium: "triangle-alert",
    high: "siren",
  };

  let isLoading = false;
  let lastAnalyzedText = "";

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

  const hideError = () => {
    formError.hidden = true;
    formError.textContent = "";
  };

  const showError = (message) => {
    formError.textContent = message;
    formError.hidden = false;
  };

  const updateCounter = () => {
    counter.textContent = `${textarea.value.length} / ${maxLength}`;
    counter.classList.toggle("is-near-limit", textarea.value.length >= maxLength * 0.9);
  };

  const updateSubmitState = () => {
    const raw = textarea.value;
    const trimmed = raw.trim();

    clearInput.disabled = isLoading || raw.length === 0;
    exampleButtons.forEach((button) => {
      button.disabled = isLoading;
    });

    if (!aiConfigured) {
      submitButton.disabled = true;
      submitButton.setAttribute("aria-disabled", "true");
      return;
    }

    const tooShort = trimmed.length < minLength;
    const tooLong = trimmed.length > maxLength;
    submitButton.disabled = isLoading || tooShort || tooLong;
    submitButton.setAttribute("aria-disabled", String(submitButton.disabled));

    if (isLoading) {
      submitHint.textContent =
        "Qwen is reading the message and checking for scam patterns...";
    } else if (!trimmed) {
      submitHint.textContent = `Paste a message of at least ${minLength} characters to analyze.`;
    } else if (tooShort) {
      submitHint.textContent = `Add a little more text (at least ${minLength} characters) for a useful analysis.`;
    } else if (tooLong) {
      submitHint.textContent = `Keep the message to ${maxLength.toLocaleString()} characters or fewer.`;
    } else {
      submitHint.textContent =
        "Ready to analyze. The message is sent to Qwen only for this check.";
    }
  };

  const updateStaleState = () => {
    if (result.hidden) {
      result.classList.remove("is-stale");
      els.staleNote.hidden = true;
      return;
    }

    const isStale = textarea.value.trim() !== lastAnalyzedText;
    result.classList.toggle("is-stale", isStale);
    els.staleNote.hidden = !isStale;
  };

  const setLoading = (loading) => {
    isLoading = loading;
    submitButton.classList.toggle("is-loading", loading);
    submitButton.setAttribute("aria-busy", String(loading));
    form.setAttribute("aria-busy", String(loading));
    submitLabel.textContent = loading ? "Analyzing message..." : "Analyze message";
    loadingCard.hidden = !loading;
    updateSubmitState();
  };

  const renderBadge = (element, risk, label) => {
    if (!element) {
      return;
    }
    element.className = `risk-badge risk-badge--${risk}`;
    element.innerHTML = `<i data-lucide="${RISK_ICONS[risk]}" aria-hidden="true"></i><span>${escapeHtml(label)}</span>`;
  };

  const renderResult = (data) => {
    const risk = data.risk_level;
    const clues = Array.isArray(data.clues) ? data.clues : [];
    const steps = Array.isArray(data.next_steps) ? data.next_steps : [];

    if (els.banner) {
      els.banner.dataset.riskTheme = risk;
    }
    if (els.meaning) {
      els.meaning.dataset.riskTheme = risk;
    }
    renderBadge(els.badge, risk, data.risk_label);
    renderBadge(els.badgeAside, risk, data.risk_label);

    els.headline.textContent = data.headline;
    els.summary.textContent = data.summary;

    els.scaleSteps.forEach((step) => {
      step.classList.toggle("is-active", step.dataset.riskStep === risk);
    });
    els.scale.setAttribute(
      "aria-label",
      `Risk level: ${data.risk_label} on a scale from low to high`
    );

    if (clues.length > 0) {
      els.cluesTitle.textContent = `${clues.length} suspicious ${pluralize(
        clues.length,
        "pattern"
      )} found`;
      els.clueList.innerHTML = clues
        .map(
          (clue) => `
            <article class="clue-card clue-card--missed analysis-clue">
              <div class="clue-card__top">
                <span class="clue-card__status">
                  <i data-lucide="flag" aria-hidden="true"></i>
                  Flagged phrase
                </span>
                <span class="clue-card__category">${escapeHtml(clue.category)}</span>
              </div>
              <p class="clue-quote">${escapeHtml(clue.phrase)}</p>
              <p class="clue-card__explanation">${escapeHtml(clue.explanation)}</p>
            </article>
          `
        )
        .join("");
      els.clueEmpty.hidden = true;
      els.clueEmptyText.textContent = "";
    } else {
      els.cluesTitle.textContent = "No specific suspicious phrases flagged";
      els.clueList.innerHTML = "";
      els.clueEmptyText.textContent = data.empty_clues || "";
      els.clueEmpty.hidden = !data.empty_clues;
    }

    els.reasoning.textContent = data.reasoning;
    els.nextSteps.innerHTML = steps
      .map(
        (step, index) => `
          <li>
            <span class="step-number" aria-hidden="true">${index + 1}</span>
            <p>${escapeHtml(step)}</p>
          </li>
        `
      )
      .join("");
    els.meaningText.textContent = data.meaning;
    if (data.disclaimer) {
      els.disclaimer.textContent = data.disclaimer;
    }
  };

  const showResult = () => {
    result.hidden = false;

    if (window.lucide) {
      window.lucide.createIcons();
    }

    updateStaleState();

    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    result.focus({ preventScroll: true });
    result.scrollIntoView({
      behavior: prefersReducedMotion ? "auto" : "smooth",
      block: "start",
    });
  };

  const onInputChanged = () => {
    updateCounter();
    hideError();
    updateSubmitState();
    updateStaleState();
  };

  textarea.addEventListener("input", onInputChanged);

  clearInput.addEventListener("click", () => {
    if (isLoading) {
      return;
    }
    textarea.value = "";
    onInputChanged();
    textarea.focus();
  });

  exampleButtons.forEach((button) => {
    button.addEventListener("click", () => {
      if (isLoading) {
        return;
      }
      textarea.value = button.dataset.exampleText || "";
      onInputChanged();
      textarea.focus();
      textarea.setSelectionRange(textarea.value.length, textarea.value.length);
    });
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (isLoading || !aiConfigured) {
      return;
    }

    const message = textarea.value.trim();
    if (message.length < minLength) {
      showError(
        `Paste a message of at least ${minLength} characters so Qwen has something to analyze.`
      );
      return;
    }
    if (message.length > maxLength) {
      showError(
        `Keep the message to ${maxLength.toLocaleString()} characters or fewer, then try again.`
      );
      return;
    }

    hideError();
    setLoading(true);

    try {
      const response = await fetch(analyzeUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({ message }),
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
            "We could not analyze this message. Please try again."
        );
      }

      const validRisk = data && ["low", "medium", "high"].includes(data.risk_level);
      const validShape =
        validRisk &&
        typeof data.risk_label === "string" &&
        typeof data.headline === "string" &&
        typeof data.summary === "string" &&
        typeof data.reasoning === "string" &&
        typeof data.meaning === "string" &&
        Array.isArray(data.clues) &&
        Array.isArray(data.next_steps);
      if (!validShape) {
        throw new Error(
          "The AI analysis service returned an unexpected response. Please try again."
        );
      }

      lastAnalyzedText = message;
      // Collapse the loading card before scrolling so the result lands in place.
      setLoading(false);
      renderResult(data);
      showResult();
    } catch (error) {
      const message =
        error instanceof TypeError
          ? "We could not reach the AI analysis service. Check your connection and try again."
          : error.message;
      showError(message || "We could not analyze this message. Please try again.");
      updateStaleState();
    } finally {
      setLoading(false);
      updateStaleState();
    }
  });

  if (els.reset) {
    els.reset.addEventListener("click", () => {
      if (isLoading) {
        return;
      }
      result.hidden = true;
      lastAnalyzedText = "";
      result.classList.remove("is-stale");
      els.staleNote.hidden = true;
      textarea.value = "";
      hideError();
      updateCounter();
      updateSubmitState();
      textarea.focus();

      const prefersReducedMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
      ).matches;
      inputPanel.scrollIntoView({
        behavior: prefersReducedMotion ? "auto" : "smooth",
        block: "start",
      });
    });
  }

  updateCounter();
  updateSubmitState();
  updateStaleState();
})();
