(() => {
  const STORAGE_KEY = "scam-detective-sg.progress.v1";
  const STORAGE_VERSION = 1;
  const MAX_ATTEMPTS = 200;
  const CATALOG_ELEMENT_ID = "progress-catalog";

  const DECISIONS = ["scam", "legitimate", "unsure"];
  const EXPECTED_VERDICTS = ["scam", "legitimate"];
  const DIFFICULTIES = ["beginner", "intermediate", "expert"];

  const DECISION_LABELS = {
    scam: "Scam",
    legitimate: "Legitimate",
    unsure: "Unsure",
  };

  const LEVELS = [
    { level: 1, rank: "Rookie Investigator", minPoints: 0 },
    { level: 2, rank: "Junior Investigator", minPoints: 150 },
    { level: 3, rank: "Scam Spotter", minPoints: 320 },
    { level: 4, rank: "Senior Investigator", minPoints: 520 },
    { level: 5, rank: "Cybercrime Specialist", minPoints: 750 },
    { level: 6, rank: "Master Investigator", minPoints: 980 },
  ];

  const isLinkClueCategory = (category) =>
    /url|domain|link/i.test(String(category || ""));

  const BadgeRules = {
    firstCaseSolved: {
      id: "first-case-solved",
      name: "First Case Solved",
      icon: "badge-check",
      description: "Close any case with the correct verdict.",
      isEarned: (summary) => summary.correctAnswers >= 1,
      progressText: (summary) =>
        `${Math.min(summary.correctAnswers, 1)} of 1 correct verdict`,
    },
    linkInspector: {
      id: "link-inspector",
      name: "Link Inspector",
      icon: "link-2",
      description: "Flag suspicious links or unverified domains in 3 different clues.",
      isEarned: (summary) => summary.linkCluesFlagged >= 3,
      progressText: (summary) =>
        `${Math.min(summary.linkCluesFlagged, 3)} of 3 suspicious links flagged`,
    },
    phishingHunter: {
      id: "phishing-hunter",
      name: "Phishing Hunter",
      icon: "mail-warning",
      description: "Correctly identify a scam email as a scam.",
      isEarned: (summary) => summary.phishingCaught >= 1,
      progressText: (summary) =>
        `${Math.min(summary.phishingCaught, 1)} of 1 scam email spotted`,
    },
    scamExpert: {
      id: "scam-expert",
      name: "Scam Expert",
      icon: "graduation-cap",
      description: "Close every Expert-level case with the correct verdict.",
      isEarned: (summary) =>
        summary.expertTotal > 0 && summary.expertSolved >= summary.expertTotal,
      progressText: (summary) =>
        `${summary.expertSolved} of ${summary.expertTotal} expert cases solved`,
    },
    sharpEye: {
      id: "sharp-eye",
      name: "Sharp Eye",
      icon: "scan-eye",
      description:
        "Flag every suspicious clue and nothing extra in a scam case.",
      isEarned: (summary) => summary.perfectClueCases >= 1,
      progressText: (summary) => {
        if (!summary.bestScamReview) {
          return "Close a scam case correctly to start tracking this badge";
        }
        const { found, total, falseFlags } = summary.bestScamReview;
        const extra =
          falseFlags === 0
            ? "no false flags"
            : `${falseFlags} false ${falseFlags === 1 ? "flag" : "flags"}`;
        return `Best so far: ${found} of ${total} clues with ${extra}`;
      },
    },
    hotStreak: {
      id: "hot-streak",
      name: "Hot Streak",
      icon: "flame",
      description: "Call 5 cases correctly in a row.",
      isEarned: (summary) => summary.bestStreak >= 5,
      progressText: (summary) =>
        `Best run: ${Math.min(summary.bestStreak, 5)} of 5 in a row`,
    },
  };

  const BADGES = [
    BadgeRules.firstCaseSolved,
    BadgeRules.linkInspector,
    BadgeRules.phishingHunter,
    BadgeRules.scamExpert,
    BadgeRules.sharpEye,
    BadgeRules.hotStreak,
  ];

  let storageProbe;

  const getStorage = () => {
    if (storageProbe !== undefined) {
      return storageProbe;
    }
    try {
      const storage = window.localStorage;
      const probeKey = "__scam_detective_probe__";
      storage.setItem(probeKey, "1");
      storage.removeItem(probeKey);
      storageProbe = storage;
    } catch (_error) {
      storageProbe = null;
    }
    return storageProbe;
  };

  const emptyState = () => ({ version: STORAGE_VERSION, attempts: [] });

  const toCount = (value) => {
    const number = Number(value);
    return Number.isFinite(number) && number > 0 ? Math.floor(number) : 0;
  };

  const normalizeAttempt = (raw, fallbackTime) => {
    if (!raw || typeof raw !== "object") {
      return null;
    }

    const scenarioId =
      typeof raw.scenarioId === "string" ? raw.scenarioId.trim() : "";
    const expected = EXPECTED_VERDICTS.includes(raw.expected)
      ? raw.expected
      : "";
    const decision = DECISIONS.includes(raw.decision) ? raw.decision : "";
    const maxScore = toCount(raw.maxScore);

    if (!scenarioId || !expected || !decision || maxScore <= 0) {
      return null;
    }

    const cluesTotal = toCount(raw.cluesTotal);
    const completedAtRaw =
      typeof raw.completedAt === "string" ? raw.completedAt : "";
    const completedAt = Number.isNaN(Date.parse(completedAtRaw))
      ? fallbackTime
      : completedAtRaw;

    return {
      scenarioId,
      title:
        typeof raw.title === "string" && raw.title.trim()
          ? raw.title.trim()
          : scenarioId,
      difficulty: DIFFICULTIES.includes(raw.difficulty)
        ? raw.difficulty
        : "beginner",
      category: typeof raw.category === "string" ? raw.category : "",
      channel: typeof raw.channel === "string" ? raw.channel : "",
      expected,
      decision,
      isCorrect: decision === expected,
      score: Math.min(toCount(raw.score), maxScore),
      maxScore,
      cluesFound: Math.min(toCount(raw.cluesFound), cluesTotal),
      cluesTotal,
      falseFlags: toCount(raw.falseFlags),
      foundLinkClueIds: Array.isArray(raw.foundLinkClueIds)
        ? raw.foundLinkClueIds.filter(
            (clueId) => typeof clueId === "string" && clueId
          )
        : [],
      completedAt,
    };
  };

  const readState = () => {
    const storage = getStorage();
    if (!storage) {
      return emptyState();
    }

    try {
      const raw = storage.getItem(STORAGE_KEY);
      if (!raw) {
        return emptyState();
      }
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object" || !Array.isArray(parsed.attempts)) {
        return emptyState();
      }
      const fallbackTime = new Date(0).toISOString();
      const attempts = parsed.attempts
        .map((attempt) => normalizeAttempt(attempt, fallbackTime))
        .filter(Boolean)
        .slice(-MAX_ATTEMPTS);
      return { version: STORAGE_VERSION, attempts };
    } catch (_error) {
      return emptyState();
    }
  };

  const saveState = (state) => {
    const storage = getStorage();
    if (!storage) {
      return false;
    }
    try {
      storage.setItem(STORAGE_KEY, JSON.stringify(state));
      return true;
    } catch (_error) {
      return false;
    }
  };

  const resolveLevel = (points) => {
    let current = LEVELS[0];
    LEVELS.forEach((item) => {
      if (points >= item.minPoints) {
        current = item;
      }
    });

    const index = LEVELS.indexOf(current);
    const next = LEVELS[index + 1] || null;
    const levelProgress = next
      ? Math.max(
          0,
          Math.min(
            99,
            Math.round(
              ((points - current.minPoints) /
                (next.minPoints - current.minPoints)) *
                100
            )
          )
        )
      : 100;

    return {
      level: current.level,
      rank: current.rank,
      levelProgress,
      nextLevel: next ? next.level : null,
      nextRank: next ? next.rank : null,
      pointsToNext: next ? Math.max(0, next.minPoints - points) : 0,
    };
  };

  const summarize = (state, catalog) => {
    const attempts = state && Array.isArray(state.attempts) ? state.attempts : [];
    const scenarioList = Array.isArray(catalog) ? catalog : [];

    const bestByScenario = {};
    const correctScenarios = new Set();
    const linkClueKeys = new Set();
    const phishingScenarios = new Set();
    const perfectScenarios = new Set();
    const expertScenarios = new Set();

    scenarioList.forEach((item) => {
      if (item && item.id && item.difficulty === "expert") {
        expertScenarios.add(item.id);
      }
    });

    let currentStreak = 0;
    let bestStreak = 0;
    let bestScamReview = null;

    attempts.forEach((attempt) => {
      const existing = bestByScenario[attempt.scenarioId];
      if (!existing) {
        bestByScenario[attempt.scenarioId] = {
          score: attempt.score,
          maxScore: attempt.maxScore,
          isCorrect: attempt.isCorrect,
          attempts: 1,
        };
      } else {
        existing.attempts += 1;
        existing.isCorrect = existing.isCorrect || attempt.isCorrect;
        if (attempt.score > existing.score) {
          existing.score = attempt.score;
          existing.maxScore = attempt.maxScore;
        }
      }

      if (attempt.difficulty === "expert") {
        expertScenarios.add(attempt.scenarioId);
      }

      if (attempt.isCorrect) {
        correctScenarios.add(attempt.scenarioId);
        currentStreak += 1;
        if (currentStreak > bestStreak) {
          bestStreak = currentStreak;
        }
      } else {
        currentStreak = 0;
      }

      attempt.foundLinkClueIds.forEach((clueId) => {
        linkClueKeys.add(`${attempt.scenarioId}:${clueId}`);
      });

      if (attempt.channel === "Email" && attempt.expected === "scam" && attempt.isCorrect) {
        phishingScenarios.add(attempt.scenarioId);
      }

      if (attempt.expected === "scam" && attempt.isCorrect && attempt.cluesTotal > 0) {
        const isPerfect =
          attempt.cluesFound === attempt.cluesTotal && attempt.falseFlags === 0;
        if (isPerfect) {
          perfectScenarios.add(attempt.scenarioId);
        }
        const candidate = {
          found: attempt.cluesFound,
          total: attempt.cluesTotal,
          falseFlags: attempt.falseFlags,
        };
        if (
          !bestScamReview ||
          candidate.found > bestScamReview.found ||
          (candidate.found === bestScamReview.found &&
            candidate.falseFlags < bestScamReview.falseFlags)
        ) {
          bestScamReview = candidate;
        }
      }
    });

    const scenarioIds = Object.keys(bestByScenario);
    const casesCompleted = scenarioIds.length;
    const correctAnswers = correctScenarios.size;
    const totalPoints = scenarioIds.reduce(
      (sum, id) => sum + bestByScenario[id].score,
      0
    );
    const expertIds = Array.from(expertScenarios);

    return {
      totalPoints,
      casesCompleted,
      correctAnswers,
      accuracy: casesCompleted
        ? Math.round((correctAnswers / casesCompleted) * 100)
        : 0,
      currentStreak,
      bestStreak,
      ...resolveLevel(totalPoints),
      linkCluesFlagged: linkClueKeys.size,
      phishingCaught: phishingScenarios.size,
      expertSolved: expertIds.filter((id) => correctScenarios.has(id)).length,
      expertTotal: expertIds.length,
      perfectClueCases: perfectScenarios.size,
      bestScamReview,
      bestByScenario,
      totalAttempts: attempts.length,
    };
  };

  const evaluateBadges = (summary) =>
    BADGES.map((badge) => ({
      id: badge.id,
      name: badge.name,
      description: badge.description,
      icon: badge.icon,
      earned: Boolean(badge.isEarned(summary)),
      progress: badge.progressText(summary),
    }));

  const readCatalog = () => {
    const element = document.getElementById(CATALOG_ELEMENT_ID);
    if (!element) {
      return [];
    }
    try {
      const parsed = JSON.parse(element.textContent || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch (_error) {
      return [];
    }
  };

  const getSummary = (catalog) =>
    summarize(readState(), catalog || readCatalog());

  const recordAttempt = (rawAttempt, catalog) => {
    const resolvedCatalog = catalog || readCatalog();
    const attempt = normalizeAttempt(rawAttempt, new Date().toISOString());
    const before = readState();
    const previousSummary = summarize(before, resolvedCatalog);

    if (!attempt) {
      return {
        saved: false,
        attempt: null,
        summary: previousSummary,
        previousLevel: previousSummary.level,
        leveledUp: false,
        newBadges: [],
        badgeStates: evaluateBadges(previousSummary),
      };
    }

    const after = {
      version: STORAGE_VERSION,
      attempts: before.attempts.concat(attempt).slice(-MAX_ATTEMPTS),
    };
    const saved = saveState(after);
    const summary = summarize(saved ? after : before, resolvedCatalog);
    const earnedBefore = new Set(
      evaluateBadges(previousSummary)
        .filter((badge) => badge.earned)
        .map((badge) => badge.id)
    );
    const badgeStates = evaluateBadges(summary);
    const newBadges = badgeStates
      .filter((badge) => badge.earned && !earnedBefore.has(badge.id))
      .map(({ id, name, description, icon }) => ({ id, name, description, icon }));

    return {
      saved,
      attempt,
      summary,
      previousLevel: previousSummary.level,
      leveledUp: summary.level > previousSummary.level,
      newBadges,
      badgeStates,
    };
  };

  const reset = () => {
    const storage = getStorage();
    if (!storage) {
      return false;
    }
    try {
      storage.removeItem(STORAGE_KEY);
      return true;
    } catch (_error) {
      return false;
    }
  };

  window.ScamProgress = {
    STORAGE_KEY,
    LEVELS,
    BADGES,
    DECISION_LABELS,
    isLinkClueCategory,
    readState,
    readCatalog,
    summarize,
    evaluateBadges,
    getSummary,
    recordAttempt,
    reset,
  };
})();
