const form = document.getElementById("plan-form");
const ingredientsList = document.getElementById("ingredients-list");
const nutritionSummary = document.getElementById("nutrition-summary");
const costSummary = document.getElementById("cost-summary");
const groceryList = document.getElementById("grocery-list");
const groceryEmpty = document.getElementById("grocery-empty");
const loading = document.getElementById("loading");
const mealLabel = document.getElementById("meal-label");
const mealEmoji = document.getElementById("meal-emoji");
const mealText = document.getElementById("meal-text");
const mealServings = document.getElementById("meal-servings");
const resultsSubtitle = document.getElementById("results-subtitle");
const actionButtons = document.getElementById("action-buttons");
const btnLogMeal = document.getElementById("btn-log-meal");
const historyTrendBars = document.getElementById("history-trend-bars");
const topIngredientsList = document.getElementById("hm-top-ingredients");
const mealTimeline = document.getElementById("meal-timeline");
const usageFeed = document.getElementById("usage-feed");
const toggleIngredientsBtn = document.getElementById("toggle-ingredients-btn");
const ingredientsMeta = document.getElementById("ingredients-meta");
const stepsCard = document.getElementById("steps-card");
const stepsList = document.getElementById("steps-list");
const stepsCount = document.getElementById("steps-count");
const stepPrevBtn = document.getElementById("step-prev");
const stepNextBtn = document.getElementById("step-next");
const stepsDots = document.getElementById("steps-dots");

const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});

let currentPlan = null;
let showAllIngredients = false;
let latestIngredients = [];
let latestSteps = [];
let currentStepIndex = 0;

const stepIconSet = {
  prep: `
    <svg viewBox="0 0 64 64" role="presentation" aria-hidden="true">
      <path d="M8 48l14-14"></path>
      <path d="M22 34l6 6"></path>
      <path d="M28 40L56 12"></path>
      <path d="M44 8l12 12"></path>
      <path d="M16 24c0-6 5-11 11-11"></path>
    </svg>
  `,
  mix: `
    <svg viewBox="0 0 64 64" role="presentation" aria-hidden="true">
      <path d="M10 34h44"></path>
      <path d="M14 34l4 14h28l4-14"></path>
      <path d="M26 14l8 16"></path>
      <path d="M40 16l-4 8"></path>
      <path d="M22 50h20"></path>
    </svg>
  `,
  cook: `
    <svg viewBox="0 0 64 64" role="presentation" aria-hidden="true">
      <path d="M12 34h40"></path>
      <path d="M16 34l4 12h24l4-12"></path>
      <path d="M20 28h24"></path>
      <path d="M26 18c0-3 2-5 5-6"></path>
      <path d="M34 18c0-3 2-5 5-6"></path>
    </svg>
  `,
  serve: `
    <svg viewBox="0 0 64 64" role="presentation" aria-hidden="true">
      <path d="M8 38h48"></path>
      <path d="M14 38c2-9 9-16 18-16s16 7 18 16"></path>
      <path d="M20 46h24"></path>
      <path d="M26 20h12"></path>
    </svg>
  `,
};

const pickStepIcon = (stepText) => {
  const text = String(stepText || "").toLowerCase();
  if (/(chop|dice|slice|cut|mince|peel|wash|rinse|grate)/.test(text)) {
    return stepIconSet.prep;
  }
  if (/(mix|stir|whisk|blend|combine|fold)/.test(text)) {
    return stepIconSet.mix;
  }
  if (/(serve|plate|garnish|rest|finish)/.test(text)) {
    return stepIconSet.serve;
  }
  return stepIconSet.cook;
};

const ingredientImageFallback = `data:image/svg+xml;utf8,${encodeURIComponent(`
  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 480">
    <defs>
      <linearGradient id="g" x1="0" x2="1" y1="0" y2="1">
        <stop offset="0%" stop-color="#f4f7ff"/>
        <stop offset="100%" stop-color="#e7eefc"/>
      </linearGradient>
    </defs>
    <rect width="640" height="480" fill="url(#g)"/>
  </svg>
`)}`;

const ingredientKeywordAliases = {
  ghee: "Butter",
  "basmati rice": "Rice",
  "cooked rice": "Rice",
  capsicum: "Bell Pepper",
  "red chili powder": "Chilli",
  "chilli powder": "Chilli",
  "chili sauce": "Chili",
  "soy sauce": "Soy Sauce",
  "coriander seeds": "Coriander",
  "cumin seeds": "Cumin",
  "cashew nuts": "Cashew Nuts",
  "cashew nuts kaju": "Cashew Nuts",
  "turmeric powder": "Turmeric",
  "garam masala": "Cumin",
};

const descriptorWords = new Set([
  "fresh", "dried", "powder", "powdered", "whole", "ground", "chopped", "sliced", "diced",
  "small", "large", "medium", "optional", "organic", "raw", "to", "taste", "for", "and", "cooked",
]);

const toTitleCase = (value) => value
  .split(" ")
  .filter(Boolean)
  .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
  .join(" ");

const sanitizeIngredientName = (ingredientName) => String(ingredientName || "")
  .toLowerCase()
  .replace(/\([^)]*\)/g, " ")
  .replace(/[^a-z0-9\s-]/g, " ")
  .replace(/\s+/g, " ")
  .trim();

const uniqueValues = (items) => [...new Set(items.filter(Boolean))];

const toImageSlug = (value) => String(value || "")
  .toLowerCase()
  .replace(/[^a-z0-9\s-]/g, " ")
  .replace(/\s+/g, "-")
  .replace(/-+/g, "-")
  .replace(/^-|-$/g, "");

const buildIngredientImageCandidates = (ingredientName) => {
  const sanitized = sanitizeIngredientName(ingredientName);
  const tokens = sanitized.split(" ").filter(Boolean);
  const reducedTokens = tokens.filter((word) => !descriptorWords.has(word));
  const reducedPhrase = reducedTokens.join(" ").trim();
  const singularReducedPhrase = reducedPhrase.replace(/\b([a-z]+)s\b/g, "$1").trim();
  const alias = ingredientKeywordAliases[sanitized] || ingredientKeywordAliases[reducedPhrase];

  const candidates = uniqueValues([
    alias,
    toTitleCase(reducedPhrase),
    toTitleCase(singularReducedPhrase),
    toTitleCase(tokens.slice(-1).join(" ")),
    toTitleCase(tokens.slice(0, 2).join(" ")),
    toTitleCase(sanitized),
    "Vegetable",
  ]);

  const prioritized = candidates.slice(0, 6);
  const mealDbCandidates = prioritized
    .flatMap((name) => [
      `https://www.themealdb.com/images/ingredients/${encodeURIComponent(name)}.png`,
      `https://www.themealdb.com/images/ingredients/${encodeURIComponent(name)}-Small.png`,
    ]);

  const spoonacularCandidates = prioritized
    .flatMap((name) => {
      const slug = toImageSlug(name);
      if (!slug) return [];
      return [
        `https://img.spoonacular.com/ingredients_500x500/${slug}.jpg`,
        `https://img.spoonacular.com/ingredients_500x500/${slug}.png`,
        `https://img.spoonacular.com/ingredients_250x250/${slug}.jpg`,
        `https://img.spoonacular.com/ingredients_250x250/${slug}.png`,
        `https://spoonacular.com/cdn/ingredients_100x100/${slug}.jpg`,
        `https://spoonacular.com/cdn/ingredients_100x100/${slug}.png`,
      ];
    });

  const cocktailDbCandidates = prioritized
    .flatMap((name) => [
      `https://www.thecocktaildb.com/images/ingredients/${encodeURIComponent(name)}.png`,
      `https://www.thecocktaildb.com/images/ingredients/${encodeURIComponent(name)}-Small.png`,
    ]);

  const wikiTitleCandidates = uniqueValues([
    alias,
    toTitleCase(reducedPhrase),
    toTitleCase(singularReducedPhrase),
    toTitleCase(tokens.slice(0, 2).join(" ")),
    toTitleCase(tokens.slice(-1).join(" ")),
    toTitleCase(sanitized),
  ]).slice(0, 6);

  // Strict legit-only order: MealDB -> Spoonacular -> CocktailDB -> Wikipedia API -> local fallback.
  return {
    urlCandidates: uniqueValues([
    ...mealDbCandidates,
    ...spoonacularCandidates,
    ...cocktailDbCandidates,
    ]),
    wikiTitleCandidates,
  };
};

window.loadWikipediaIngredientImage = async (imageEl) => {
  const titleQueue = (imageEl?.dataset?.wikiTitles || "")
    .split("||")
    .map((x) => x.trim())
    .filter(Boolean);

  for (const title of titleQueue) {
    try {
      const endpoint = `https://en.wikipedia.org/w/api.php?action=query&format=json&origin=*&prop=pageimages&pithumbsize=640&titles=${encodeURIComponent(title)}`;
      const response = await fetch(endpoint, { method: "GET" });
      if (!response.ok) continue;

      const data = await response.json();
      const pages = data?.query?.pages || {};
      const page = Object.values(pages).find((p) => p?.thumbnail?.source);
      const thumbnail = page?.thumbnail?.source;

      if (thumbnail) {
        imageEl.src = thumbnail;
        return true;
      }
    } catch (_) {
      // Ignore and continue trying other titles.
    }
  }

  return false;
};

window.handleIngredientImageError = (imageEl) => {
  if (!imageEl || !imageEl.dataset) return;
  const queue = (imageEl.dataset.fallbackSrcs || "")
    .split("||")
    .filter(Boolean);

  if (queue.length) {
    const nextUrl = queue.shift();
    imageEl.dataset.fallbackSrcs = queue.join("||");
    imageEl.src = nextUrl;
    return;
  }

  if (!imageEl.dataset.wikiTried && imageEl.dataset.wikiTitles) {
    imageEl.dataset.wikiTried = "1";
    window.loadWikipediaIngredientImage(imageEl).then((loaded) => {
      if (loaded) return;
      imageEl.onerror = null;
      imageEl.src = imageEl.dataset.finalFallback || ingredientImageFallback;
    });
    return;
  }

  imageEl.onerror = null;
  imageEl.src = imageEl.dataset.finalFallback || ingredientImageFallback;
};

const escapeHtml = (value) => String(value ?? "")
  .replace(/&/g, "&amp;")
  .replace(/</g, "&lt;")
  .replace(/>/g, "&gt;")
  .replace(/\"/g, "&quot;")
  .replace(/'/g, "&#39;");

const getStepTitle = (stepText, index) => {
  const clean = String(stepText || "").replace(/\s+/g, " ").trim();
  if (!clean) return `Step ${index + 1}`;
  const firstSentence = clean.split(/[.!?]/)[0].trim();
  const words = firstSentence.split(" ").slice(0, 5).join(" ");
  if (!words) return `Step ${index + 1}`;
  return words.charAt(0).toUpperCase() + words.slice(1);
};

const renderList = (items, container, formatter) => {
  container.innerHTML = "";
  items.forEach((item) => {
    const li = document.createElement("li");
    li.innerHTML = formatter(item);
    container.appendChild(li);
  });
};

const formatIngredient = (item) => {
  const ingredientName = escapeHtml(item?.name || "Unnamed ingredient");
  const qtyNumber = Number(item?.qty);
  const qtyLabel = Number.isFinite(qtyNumber)
    ? qtyNumber.toLocaleString("en-IN", { maximumFractionDigits: 2 })
    : escapeHtml(item?.qty || "-");
  const unitLabel = escapeHtml(item?.unit || "unit");

  // Check if this ingredient is missing price data
  const isUnpriced = currentPlan && currentPlan.cost && currentPlan.cost.breakdown 
    ? currentPlan.cost.breakdown.some((b) => b.name === item?.name && !b.matched)
    : false;
  const imageCandidates = buildIngredientImageCandidates(item?.name);
  const primaryImageUrl = imageCandidates.urlCandidates[0] || ingredientImageFallback;
  const fallbackQueue = imageCandidates.urlCandidates.slice(1).join("||");
  const wikiTitleQueue = imageCandidates.wikiTitleCandidates.join("||");

  return `
    <div class="ingredient-image-wrap">
      <img
        class="ingredient-image"
        src="${primaryImageUrl}"
        alt="${ingredientName}"
        loading="lazy"
        decoding="async"
        referrerpolicy="no-referrer"
        data-fallback-srcs="${fallbackQueue}"
        data-wiki-titles="${wikiTitleQueue}"
        data-final-fallback="${ingredientImageFallback}"
        onerror="window.handleIngredientImageError(this)"
      />
      <span class="ingredient-pill ${isUnpriced ? "ingredient-pill--ai" : "ingredient-pill--ready"}">
        ${isUnpriced ? "AI pricing" : "priced"}
      </span>
    </div>
    <div class="ingredient-card-meta">
      <div class="ingredient-name">${ingredientName}</div>
      <div class="ingredient-amount">
        <span class="ingredient-qty">${qtyLabel}</span>
        <span class="ingredient-unit">${unitLabel}</span>
      </div>
    </div>
    <p class="ingredient-note">${isUnpriced ? "Estimated for now. Auto-saving updated INR price." : "Scaled for your selected servings."}</p>
  `;
};

const formatGroceryItem = (item) => {
  const statusClass = item.status === 'missing' ? 'missing' : 'low';
  return `<span class="grocery-status ${statusClass}"></span> <span class="qty">${item.qty}</span> ${item.unit} ${item.name}`;
};

const renderIngredientsPanel = (items = []) => {
  latestIngredients = Array.isArray(items) ? items : [];

  if (!latestIngredients.length) {
    ingredientsList.innerHTML = "<li>No ingredients found</li>";
    if (ingredientsMeta) ingredientsMeta.textContent = "";
    if (toggleIngredientsBtn) toggleIngredientsBtn.style.display = "none";
    return;
  }

  const initialCount = 12;
  const needsToggle = latestIngredients.length > initialCount;
  const visibleItems = (needsToggle && !showAllIngredients)
    ? latestIngredients.slice(0, initialCount)
    : latestIngredients;

  renderList(visibleItems, ingredientsList, formatIngredient);

  if (ingredientsMeta) {
    ingredientsMeta.textContent = needsToggle
      ? `Showing ${visibleItems.length} of ${latestIngredients.length} ingredients`
      : `${latestIngredients.length} ingredients`;
  }

  if (toggleIngredientsBtn) {
    toggleIngredientsBtn.style.display = needsToggle ? "inline-flex" : "none";
    toggleIngredientsBtn.textContent = showAllIngredients ? "Show less" : "Show all";
  }
};

const drawStepsFlow = () => {
  if (!stepsCard || !stepsList) return;

  if (!latestSteps.length) {
    stepsCard.style.display = "none";
    stepsList.innerHTML = "";
    if (stepsCount) stepsCount.textContent = "";
    if (stepsDots) stepsDots.innerHTML = "";
    if (stepPrevBtn) stepPrevBtn.disabled = true;
    if (stepNextBtn) stepNextBtn.disabled = true;
    return;
  }

  stepsCard.style.display = "block";
  if (stepsCount) {
    stepsCount.textContent = `Step ${currentStepIndex + 1} of ${latestSteps.length}`;
  }

  const activeStep = latestSteps[currentStepIndex] || "";
  const stepTitle = escapeHtml(getStepTitle(activeStep, currentStepIndex));
  const safeStepText = escapeHtml(activeStep);
  const stepIcon = pickStepIcon(activeStep);

  stepsList.innerHTML = `
    <article class="step-card step-card--focus" aria-live="polite">
      <div class="step-card-top">
        <span class="step-chip">Step ${currentStepIndex + 1}</span>
        <span class="step-chip-muted">${latestSteps.length} total</span>
      </div>
      <div class="step-visual" aria-hidden="true">${stepIcon}</div>
      <h4>${stepTitle}</h4>
      <p>${safeStepText}</p>
    </article>
  `;

  if (stepPrevBtn) stepPrevBtn.disabled = currentStepIndex === 0;
  if (stepNextBtn) stepNextBtn.disabled = currentStepIndex >= latestSteps.length - 1;

  if (stepsDots) {
    stepsDots.innerHTML = latestSteps
      .map((_, index) => `
        <button
          type="button"
          class="step-dot ${index === currentStepIndex ? "is-active" : ""}"
          data-step-index="${index}"
          aria-label="Go to step ${index + 1}"
        ></button>
      `)
      .join("");
    stepsDots.style.display = latestSteps.length > 1 ? "flex" : "none";
  }
};

const renderStepsFlow = (steps = []) => {
  latestSteps = Array.isArray(steps)
    ? steps.filter((step) => String(step || "").trim().length > 0)
    : [];
  currentStepIndex = 0;
  drawStepsFlow();
};

if (toggleIngredientsBtn) {
  toggleIngredientsBtn.addEventListener("click", () => {
    showAllIngredients = !showAllIngredients;
    renderIngredientsPanel(latestIngredients);
  });
}

if (stepPrevBtn) {
  stepPrevBtn.addEventListener("click", () => {
    if (currentStepIndex <= 0) return;
    currentStepIndex -= 1;
    drawStepsFlow();
  });
}

if (stepNextBtn) {
  stepNextBtn.addEventListener("click", () => {
    if (currentStepIndex >= latestSteps.length - 1) return;
    currentStepIndex += 1;
    drawStepsFlow();
  });
}

if (stepsDots) {
  stepsDots.addEventListener("click", (event) => {
    const target = event.target.closest(".step-dot");
    if (!target) return;
    const requestedIndex = Number(target.dataset.stepIndex);
    if (!Number.isInteger(requestedIndex)) return;
    if (requestedIndex < 0 || requestedIndex >= latestSteps.length) return;
    currentStepIndex = requestedIndex;
    drawStepsFlow();
  });
}

const renderNutritionCard = (nutrition) => {
  if (!nutrition || typeof nutrition !== "object") {
    nutritionSummary.textContent = "Nutrition data unavailable";
    return;
  }

  const calories = Number(nutrition.calories || 0);
  const protein = Number(nutrition.protein || 0);
  const carbs = Number(nutrition.carbs || 0);
  const fat = Number(nutrition.fat || 0);

  const macros = [
    { key: "Protein", value: protein, unit: "g", color: "#4f86ff" },
    { key: "Carbs", value: carbs, unit: "g", color: "#1fbf75" },
    { key: "Fat", value: fat, unit: "g", color: "#ff9f43" },
  ];

  const macroTotal = Math.max(1, protein + carbs + fat);
  const bars = macros
    .map((macro) => {
      const pct = Math.max(4, Math.round((macro.value / macroTotal) * 100));
      return `
        <div class="nutri-row">
          <div class="nutri-row-top">
            <span>${macro.key}</span>
            <strong>${macro.value.toFixed(1)}${macro.unit}</strong>
          </div>
          <div class="nutri-track">
            <span style="width:${pct}%; background:${macro.color};"></span>
          </div>
        </div>
      `;
    })
    .join("");

  nutritionSummary.innerHTML = `
    <div class="nutri-hero">
      <p>Total Energy</p>
      <h4>${calories.toFixed(1)} <span>kcal</span></h4>
    </div>
    <div class="nutri-rows">${bars}</div>
  `;
};

const buildCostBreakdownHtml = (costData) => {
  if (!costData || !Array.isArray(costData.breakdown) || !costData.breakdown.length) {
    return "";
  }

  const rows = costData.breakdown
    .filter((item) => item && item.name)
    .map((item) => {
      const rate = Number(item.rate || 0).toFixed(2);
      const expectedRate = Number(item.expected_rate || 0).toFixed(2);
      const qty = Number(item.qty || 0).toFixed(2);
      const lineCost = Number(item.cost || 0).toFixed(2);
      const sourceLabel = item.price_source === 'database'
        ? 'DB'
        : item.price_source === 'expected_adjusted'
          ? 'Adjusted'
          : item.price_source === 'expected_market'
            ? 'Expected'
            : 'Info';

      return `
        <div class="cost-breakdown-row">
          <div class="cb-name">${item.name}</div>
          <div class="cb-meta">${qty} ${item.unit || ''} • INR ${rate}/${item.rate_unit || 'unit'}</div>
          <div class="cb-source">${sourceLabel}</div>
          <div class="cb-cost">INR ${lineCost}</div>
          <div class="cb-expected">Expected: INR ${expectedRate}/${item.expected_rate_unit || 'unit'}</div>
        </div>
      `;
    })
    .join('');

  const expectedTotal = Number(
    costData.total_expected !== undefined ? costData.total_expected : costData.total || 0
  ).toFixed(2);
  const estimatedItemsCount = Number(costData.estimated_items_count || 0);
  const missingDbCount = Number(costData.missing_db_count || 0);
  const pricingNote = estimatedItemsCount > 0
    ? `${estimatedItemsCount} item(s) used expected or adjusted market rates`
    : (missingDbCount > 0
      ? `${missingDbCount} item(s) used expected rates`
      : 'All items mapped to stored rates');

  return `
    <details class="cost-breakdown">
      <summary>Detailed price breakdown (${costData.breakdown.length} items)</summary>
      <div class="cost-breakdown-list">${rows}</div>
      <div class="cost-breakdown-foot">
        <span>Expected market total: INR ${expectedTotal}</span>
        <span>${pricingNote}</span>
      </div>
    </details>
  `;
};

const showLoading = (show) => {
  loading.style.display = show ? "flex" : "none";
  form.querySelector("button").disabled = show;
};

const showMealLabel = (label, servings) => {
  if (label) {
    mealLabel.style.display = "flex";
    mealEmoji.textContent = label.emoji;
    mealText.textContent = label.label + " Meal";
    mealText.className = `meal-text ${label.color}`;
    mealServings.textContent = `for ${servings.toFixed(1)} people`;
  } else {
    mealLabel.style.display = "none";
  }
};

const safeNumber = (value) => {
  const num = Number(value);
  return Number.isFinite(num) ? num : 0;
};

const parseDate = (value) => {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
};

const formatShortDate = (dateValue) => {
  const date = parseDate(dateValue);
  if (!date) return "Unknown";
  return date.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
};

const renderHistoryTrend = (weeklyLogs) => {
  if (!historyTrendBars) return;

  const today = new Date();
  const lastSeven = Array.from({ length: 7 }, (_, index) => {
    const day = new Date(today);
    day.setDate(today.getDate() - (6 - index));
    return day;
  });

  const spendByDay = {};
  weeklyLogs.forEach((log) => {
    const date = parseDate(log.date);
    if (!date) return;
    const key = date.toISOString().slice(0, 10);
    spendByDay[key] = (spendByDay[key] || 0) + safeNumber(log.cost);
  });

  const values = lastSeven.map((day) => spendByDay[day.toISOString().slice(0, 10)] || 0);
  const max = Math.max(...values, 1);

  const peakLabel = document.getElementById("hm-trend-max");
  if (peakLabel) {
    peakLabel.textContent = `Peak: ${inrFormatter.format(max)}`;
  }

  historyTrendBars.innerHTML = lastSeven
    .map((day, index) => {
      const value = values[index];
      const height = Math.max(8, Math.round((value / max) * 96));
      return `
        <div class="hm-bar-wrap" title="${inrFormatter.format(value)}">
          <div class="hm-bar" style="height: ${height}px;"></div>
          <span>${day.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}</span>
        </div>
      `;
    })
    .join("");
};

const renderTopIngredients = (usageLogs) => {
  if (!topIngredientsList) return;

  const grouped = usageLogs.reduce((acc, log) => {
    const name = (log.ingredient || "Unknown").toString();
    acc[name] = (acc[name] || 0) + safeNumber(log.quantity);
    return acc;
  }, {});

  const top = Object.entries(grouped)
    .map(([name, qty]) => ({ name, qty }))
    .sort((a, b) => b.qty - a.qty)
    .slice(0, 6);

  if (!top.length) {
    topIngredientsList.innerHTML = "<li class='hm-empty'>No ingredient activity yet.</li>";
    return;
  }

  const maxQty = Math.max(...top.map((item) => item.qty), 1);
  topIngredientsList.innerHTML = top
    .map((item) => {
      const width = Math.max(8, Math.round((item.qty / maxQty) * 100));
      return `
        <li>
          <div class="hm-top-row">
            <span>${item.name}</span>
            <strong>${item.qty.toFixed(1)}</strong>
          </div>
          <div class="hm-top-track"><span style="width: ${width}%;"></span></div>
        </li>
      `;
    })
    .join("");
};

const renderMealTimeline = (weeklyLogs) => {
  if (!mealTimeline) return;

  const sorted = weeklyLogs
    .slice()
    .sort((a, b) => (parseDate(b.date)?.getTime() || 0) - (parseDate(a.date)?.getTime() || 0))
    .slice(0, 8);

  if (!sorted.length) {
    mealTimeline.innerHTML = "<p class='hm-empty'>No meals logged yet. Cook one meal to start your timeline.</p>";
    return;
  }

  mealTimeline.innerHTML = sorted
    .map((log) => `
      <article class="hm-timeline-item">
        <div>
          <h4>${log.dish || "Untitled Meal"}</h4>
          <p>
            <span>${safeNumber(log.people).toFixed(1)} ppl</span>
            <span>${safeNumber(log.calories).toFixed(0)} kcal</span>
            <span>${inrFormatter.format(safeNumber(log.cost))}</span>
          </p>
        </div>
        <time>${formatShortDate(log.date)}</time>
      </article>
    `)
    .join("");
};

const renderUsageFeed = (usageLogs) => {
  if (!usageFeed) return;

  const sorted = usageLogs
    .slice()
    .sort((a, b) => (parseDate(b.date)?.getTime() || 0) - (parseDate(a.date)?.getTime() || 0))
    .slice(0, 18);

  if (!sorted.length) {
    usageFeed.innerHTML = "<p class='hm-empty'>Ingredient activity will appear here after meals are logged.</p>";
    return;
  }

  usageFeed.innerHTML = sorted
    .map((log) => `
      <article class="hm-usage-chip">
        <strong>${log.ingredient || "Ingredient"}</strong>
        <span>${safeNumber(log.quantity).toFixed(1)} ${log.unit || "units"}</span>
        <small>${formatShortDate(log.date)}</small>
      </article>
    `)
    .join("");
};

const renderHistorySummary = (weeklyLogs, usageLogs) => {
  const totalMeals = weeklyLogs.length;
  const totalSpend = weeklyLogs.reduce((sum, item) => sum + safeNumber(item.cost), 0);
  const avgCalories = totalMeals
    ? weeklyLogs.reduce((sum, item) => sum + safeNumber(item.calories), 0) / totalMeals
    : 0;
  const uniqueIngredients = new Set(
    usageLogs.map((item) => (item.ingredient || "").toString().toLowerCase()).filter(Boolean)
  ).size;

  const totalMealsEl = document.getElementById("hm-total-meals");
  const totalSpendEl = document.getElementById("hm-total-spend");
  const avgCaloriesEl = document.getElementById("hm-avg-calories");
  const uniqueIngredientsEl = document.getElementById("hm-unique-ingredients");

  if (totalMealsEl) totalMealsEl.textContent = String(totalMeals);
  if (totalSpendEl) totalSpendEl.textContent = inrFormatter.format(totalSpend);
  if (avgCaloriesEl) avgCaloriesEl.textContent = `${avgCalories.toFixed(1)} kcal`;
  if (uniqueIngredientsEl) uniqueIngredientsEl.textContent = String(uniqueIngredients);
};

const loadHistory = async () => {
  try {
    const response = await fetch("/api/analytics");
    if (!response.ok) return;

    const data = await response.json();

    const weeklyLogs = Array.isArray(data.weekly_log) ? data.weekly_log : [];
    const usageLogs = Array.isArray(data.ingredient_usage_log) ? data.ingredient_usage_log : [];

    renderHistorySummary(weeklyLogs, usageLogs);
    renderHistoryTrend(weeklyLogs);
    renderTopIngredients(usageLogs);
    renderMealTimeline(weeklyLogs);
    renderUsageFeed(usageLogs);

  } catch (error) {
    console.error("Error loading history:", error);
  }
};

// Load history on start
loadHistory();

btnLogMeal.addEventListener("click", async () => {
  if (!currentPlan) return;

  if (!confirm(`Log "${currentPlan.dish}" as cooked? This will deduct ingredients from stock.`)) return;

  const payload = {
    dish: currentPlan.dish,
    people: currentPlan.servings,
    cost: currentPlan.cost ? currentPlan.cost.total : 0,
    calories: currentPlan.nutrition ? currentPlan.nutrition.calories : 0,
    ingredients: currentPlan.ingredients
  };

  const originalText = btnLogMeal.textContent;
  btnLogMeal.disabled = true;
  btnLogMeal.textContent = "Logging...";

  try {
    const response = await fetch("/api/log_meal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (response.ok) {
      alert("✅ Meal logged successfully!");
      loadHistory(); // Refresh insights panel
      btnLogMeal.textContent = "✅ Logged";
    } else {
      alert("❌ Failed to log meal");
      btnLogMeal.disabled = false;
      btnLogMeal.textContent = originalText;
    }
  } catch (error) {
    console.error(error);
    alert("Error logging meal");
    btnLogMeal.disabled = false;
    btnLogMeal.textContent = originalText;
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  showLoading(true);
  actionButtons.style.display = "none";
  currentPlan = null;
  btnLogMeal.disabled = false;
  btnLogMeal.textContent = "✅ Cook This! (Log Meal)";

  // Clear previous results
  ingredientsList.innerHTML = "";
  groceryList.innerHTML = "";
  nutritionSummary.textContent = "";
  costSummary.textContent = "";
  showAllIngredients = false;

  const data = new FormData(form);
  const payload = {
    dish: data.get("dish"),
    spice_level: data.get("spice_level"),
    method: data.get("method"),
    eaters: [
      { type: "heavy_adult", count: Number(data.get("heavy_adult")) || 0 },
      { type: "normal_adult", count: Number(data.get("normal_adult")) || 0 },
      { type: "kid", count: Number(data.get("kid")) || 0 },
    ],
    diet_type: data.get("diet_type"),
    allergies: data.get("allergies"),
    username: document.getElementById('user-select') ? document.getElementById('user-select').value : null
  };

  try {
    const response = await fetch("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.error || "Failed to generate plan");
    }

    const result = await response.json();
    currentPlan = result; // Store for logging
    actionButtons.style.display = "flex"; // Show cook button

    // Update subtitle with source info
    const sourceText = result.source === 'ai' ? '(Generated by AI)' : '(From database)';
    resultsSubtitle.textContent = `${result.dish} ${sourceText}`;

    // Show meal label
    showMealLabel(result.meal_label, result.servings);

    // Render ingredients
    renderIngredientsPanel(result.ingredients || []);

    // Render nutrition
    if (result.nutrition && Object.keys(result.nutrition).length) {
      renderNutritionCard(result.nutrition);
    } else {
      nutritionSummary.textContent = "Nutrition data unavailable";
    }

    // Render cost
    if (result.cost && result.cost.total !== undefined) {
      const unpricedCount = result.cost.unpriced_count || 0;
      
      // Check if there are still unpriced ingredients (AI is still fetching)
      const hasUnpriced = unpricedCount > 0;
      
      if (hasUnpriced) {
        // Get list of unpriced ingredient names for display
        const unpricedItems = result.cost.breakdown 
          ? result.cost.breakdown.filter(item => !item.matched).map(item => item.name)
          : [];
        
        // Show partial cost with clear indication that more prices are coming
        let warningHtml = `
          <div style="margin-top: 10px; padding: 10px; background: #fff3cd; border-left: 4px solid #ff9800; border-radius: 4px;">
            <p style="margin: 0 0 8px 0; color: #856404; font-weight: 500;">
              ⚠️ ${unpricedCount} ingredient(s) - AI is fetching prices...
            </p>
            ${unpricedItems.length > 0 ? `
              <details style="cursor: pointer;">
                <summary style="color: #856404; font-size: 0.9em; margin-bottom: 5px;">
                  Click to see ingredients being priced
                </summary>
                <ul style="margin: 5px 0 0 20px; padding: 0; font-size: 0.85em; color: #856404;">
                  ${unpricedItems.map(name => `<li>${name}</li>`).join('')}
                </ul>
              </details>
            ` : ''}
            <p style="margin: 8px 0 0 0; font-size: 0.85em; color: #856404;">
              🤖 AI will automatically add prices to the database
            </p>
          </div>
        `;
        
        costSummary.innerHTML = `
          <div class="cost-total">
            <span class="currency">${result.cost.currency || "INR"}</span>
            <span class="amount">${result.cost.total.toFixed(2)}</span>
          </div>
          <p class="subtle">Estimated market cost (partial)</p>
          ${warningHtml}
          ${buildCostBreakdownHtml(result.cost)}
        `;
        
        // Poll for updated prices - check every 2 seconds, max 5 attempts
        let pollCount = 0;
        const maxPolls = 15;
        let previousUnpricedCount = unpricedCount; // Track progress
        const pollInterval = setInterval(async () => {
          pollCount++;
          console.log(`🔄 Polling for price updates (${pollCount}/${maxPolls})... Previous unpriced: ${previousUnpricedCount}`);
          
          try {
            // Re-fetch the plan to get updated costs (AI may have added prices)
            const refreshResponse = await fetch("/api/plan", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ ...payload, auto_fetch_prices: false }),
            });
            
            if (refreshResponse.ok) {
              const refreshedResult = await refreshResponse.json();
              currentPlan = refreshedResult;
              const newUnpricedCount = refreshedResult.cost?.unpriced_count || 0;
              
              console.log(`📊 Unpriced count: ${newUnpricedCount} (was ${previousUnpricedCount})`);
              
              if (newUnpricedCount === 0) {
                // All prices fetched!
                clearInterval(pollInterval);
                
                const finalCost = refreshedResult.cost.total.toFixed(2);
                const currency = refreshedResult.cost.currency || "INR";
                
                costSummary.innerHTML = `
                  <div class="cost-total">
                    <span class="currency">${currency}</span>
                    <span class="amount">${finalCost}</span>
                  </div>
                  <p class="subtle">Estimated market cost</p>
                  <div style="margin-top: 10px; padding: 10px; background: #d4edda; border-left: 4px solid #28a745; border-radius: 4px; animation: pulse 2s ease-in-out;">
                    <p style="margin: 0; color: #155724; font-weight: 500;">
                      ✅ All prices fetched - Complete cost estimate ready!
                    </p>
                  </div>
                  ${buildCostBreakdownHtml(refreshedResult.cost)}
                `;
                
                // Show browser notification
                if (Notification.permission === "granted") {
                  new Notification("Pakana - Cost Estimate Ready", {
                    body: `✅ Your cooking plan cost is ready: ${currency} ${finalCost}`,
                    icon: "🍳"
                  });
                } else if (Notification.permission !== "denied") {
                  Notification.requestPermission().then(permission => {
                    if (permission === "granted") {
                      new Notification("Pakana - Cost Estimate Ready", {
                        body: `✅ Your cooking plan cost is ready: ${currency} ${finalCost}`,
                        icon: "🍳"
                      });
                    }
                  });
                }
                
                console.log('✅ Cost estimate ready - all prices fetched');
              } else if (newUnpricedCount < previousUnpricedCount) {
                // Progress detected - continue polling
                console.log(`✅ Progress! ${previousUnpricedCount - newUnpricedCount} more ingredients priced`);
                previousUnpricedCount = newUnpricedCount;
              } else if (pollCount >= maxPolls) {
                // Max polls reached, stop polling
                clearInterval(pollInterval);
                console.log('⏹️ Stopped polling - max attempts reached');
              }
            }
          } catch (error) {
            console.error('Error polling for price updates:', error);
            clearInterval(pollInterval);
          }
        }, 2000); // Check every 2 seconds
        
      } else {
        // All ingredients already priced - show complete cost immediately
        const warningHtml = `
          <div style="margin-top: 10px; padding: 10px; background: #d4edda; border-left: 4px solid #28a745; border-radius: 4px;">
            <p style="margin: 0; color: #155724; font-weight: 500;">
              ✅ All ingredients priced - Complete cost estimate!
            </p>
          </div>
        `;
        
        costSummary.innerHTML = `
          <div class="cost-total">
            <span class="currency">${result.cost.currency || "INR"}</span>
            <span class="amount">${result.cost.total.toFixed(2)}</span>
          </div>
          <p class="subtle">Estimated market cost</p>
          ${warningHtml}
          ${buildCostBreakdownHtml(result.cost)}
        `;
      }
      
      // Log to console for debugging
      if (result.cost.breakdown && result.cost.breakdown.length > 0) {
        const hasUnpriced = result.cost.breakdown.some(item => !item.matched);
        if (hasUnpriced) {
          const unpricedItems = result.cost.breakdown.filter(item => !item.matched);
          console.warn('🔍 Ingredients without price data:', unpricedItems.map(i => i.name));
        }
      }
    } else {
      costSummary.textContent = "Cost data unavailable";
    }

    // Render grocery list
    if (result.grocery_list && result.grocery_list.length) {
      groceryEmpty.style.display = "none";
      renderList(result.grocery_list, groceryList, formatGroceryItem);
    } else {
      groceryEmpty.style.display = "block";
      groceryList.innerHTML = "";
    }

    // Render description and tags
    const descCard = document.getElementById("description-card");
    const descText = document.getElementById("description-text");
    const tagsContainer = document.getElementById("tags-container");

    if (result.description && result.description.trim()) {
      descCard.style.display = "block";
      descText.textContent = result.description;

      // Render tags
      if (result.tags && result.tags.length) {
        tagsContainer.innerHTML = result.tags.slice(0, 8).map(tag =>
          `<span class="tag">${tag}</span>`
        ).join("");
      } else {
        tagsContainer.innerHTML = "";
      }
    } else {
      descCard.style.display = "none";
    }

    // Render cooking steps
    renderStepsFlow(result.steps || []);

  } catch (error) {
    console.error("Error:", error);
    ingredientsList.innerHTML = `<li class="error">❌ ${error.message}</li>`;
    nutritionSummary.textContent = "";
    costSummary.textContent = "";
    renderStepsFlow([]);
    mealLabel.style.display = "none";
  } finally {
    showLoading(false);
  }
});
// --- User Profile Logic ---
const userSelect = document.getElementById('user-select');
const saveUserBtn = document.getElementById('save-user-btn');
const profileStatus = document.getElementById('profile-status');
let usersData = [];

const loadUsers = async () => {
  try {
    const res = await fetch('/api/users');
    if (res.ok) {
      usersData = await res.json();
      userSelect.innerHTML = '<option value="">-- Guest --</option>';
      usersData.forEach(user => {
        const opt = document.createElement('option');
        opt.value = user.Username;
        opt.textContent = user.Username;
        userSelect.appendChild(opt);
      });
      // Add New User Option
      const newOpt = document.createElement('option');
      newOpt.value = '__NEW__';
      newOpt.textContent = '+ Add New Profile...';
      userSelect.appendChild(newOpt);
    }
  } catch (e) { console.error(e); }
};

if (userSelect) {
  userSelect.addEventListener('change', () => {
    const val = userSelect.value;
    if (val === '__NEW__') {
      const newName = prompt("Enter Name for new profile:");
      if (newName) {
        // Create temp option and select it
        const opt = document.createElement('option');
        opt.value = newName;
        opt.textContent = newName;
        userSelect.insertBefore(opt, userSelect.lastChild); // Insert before "Add New"
        userSelect.value = newName;
        // Clear fields
        form.allergies.value = "";
        form.diet_type.value = "none";
        profileStatus.textContent = "(New)";
      } else {
        userSelect.value = "";
      }
    } else if (val) {
      const user = usersData.find(u => u.Username === val);
      if (user) {
        form.allergies.value = user.Allergies || "";
        form.diet_type.value = user.Diet_Type || "none";
        profileStatus.textContent = "Loaded";
      }
    } else {
      // Guest
      form.allergies.value = "";
      form.diet_type.value = "none";
      profileStatus.textContent = "";
    }
  });

  saveUserBtn.addEventListener('click', async () => {
    const username = userSelect.value;
    if (!username || username === '__NEW__') { alert("Please select or create a user first."); return; }

    try {
      const res = await fetch('/api/users/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: username,
          allergies: form.allergies.value,
          diet_type: form.diet_type.value
        })
      });
      if (res.ok) {
        alert("Profile saved!");
        loadUsers(); // Refresh
        profileStatus.textContent = "Saved";
      } else {
        alert("Error saving profile");
      }
    } catch (e) { console.error(e); alert("Network error"); }
  });
}

// --- Stock Logic ---
const stockTableBody = document.getElementById('stock-table-body');
const saveStockBtn = document.getElementById('save-stock-btn');
const addStockBtn = document.getElementById('add-stock-btn');

const loadStock = async () => {
  try {
    const res = await fetch('/api/stock');
    const data = await res.json();
    const items = Object.entries(data).map(([k, v]) => ({ name: k, ...v }))
      .sort((a, b) => a.name.localeCompare(b.name));

    if (stockTableBody) {
      stockTableBody.innerHTML = '';
      items.forEach(item => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
           <td class="stock-name-cell">${item.name}</td>
           <td><input type="number" step="0.1" value="${item.quantity}" class="stock-qty" style="width:80px; padding:5px; border-radius:4px; border:1px solid #ddd;"></td>
           <td><input type="text" value="${item.unit}" class="stock-unit" style="width:60px; padding:5px; border-radius:4px; border:1px solid #ddd;"></td>
           <td><button class="btn-delete" style="color:red; background:none; border:none; cursor:pointer;" title="Delete">❌</button></td>
        `;
        stockTableBody.appendChild(tr);
      });

      // Delete handlers
      stockTableBody.querySelectorAll('.btn-delete').forEach(btn => {
        btn.addEventListener('click', (e) => {
          if (confirm('Remove this item?')) e.target.closest('tr').remove();
        });
      });
    }
  } catch (e) { console.error(e); }
};

if (addStockBtn) {
  addStockBtn.addEventListener('click', () => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
            <td><input type="text" placeholder="Ingredient Name" class="stock-name-input" style="width:100%; padding:5px; border-radius:4px; border:1px solid #ddd;"></td>
            <td><input type="number" step="0.1" value="0" class="stock-qty" style="width:80px; padding:5px; border-radius:4px; border:1px solid #ddd;"></td>
            <td><input type="text" value="piece" class="stock-unit" style="width:60px; padding:5px; border-radius:4px; border:1px solid #ddd;"></td>
            <td><button class="btn-delete" style="color:red; background:none; border:none; cursor:pointer;" title="Remove Row">❌</button></td>
        `;
    stockTableBody.appendChild(tr);
    tr.querySelector('.btn-delete').addEventListener('click', () => tr.remove());
  });
}

if (saveStockBtn) {
  saveStockBtn.addEventListener('click', async () => {
    const rows = stockTableBody.querySelectorAll('tr');
    const updates = Array.from(rows).map(row => {
      const nameInput = row.querySelector('.stock-name-input');
      const name = nameInput ? nameInput.value : row.querySelector('.stock-name-cell').textContent;
      const qty = parseFloat(row.querySelector('.stock-qty').value) || 0;
      const unit = row.querySelector('.stock-unit').value;
      return { name, qty, unit };
    }).filter(u => u.name && u.name.trim() !== "");

    const originalText = saveStockBtn.textContent;
    saveStockBtn.disabled = true;
    saveStockBtn.textContent = "Saving...";

    try {
      const res = await fetch('/api/stock/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ updates })
      });
      if (res.ok) {
        alert("Stock updated successfully!");
        loadStock(); // Refresh
      } else {
        alert("Failed to update stock");
      }
    } catch (e) { console.error(e); }
    finally {
      saveStockBtn.disabled = false;
      saveStockBtn.textContent = originalText;
    }
  });
}

// Initialize
document.addEventListener('DOMContentLoaded', () => {
  loadUsers();
  loadStock();
  
  // Request notification permission for cost estimate alerts
  if ('Notification' in window && Notification.permission === 'default') {
    console.log('🔔 Requesting notification permission for cost estimate alerts...');
    Notification.requestPermission();
  }
});
