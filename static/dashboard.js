const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});

const compactINR = new Intl.NumberFormat("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const charts = {};

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

function destroyChart(key) {
  if (charts[key]) {
    charts[key].destroy();
    delete charts[key];
  }
}

function createSpendMixChart(labels, spendValues, calorieValues) {
  const canvas = document.getElementById("spendMixChart");
  if (!canvas) return;

  destroyChart("spendMix");
  const normalizedCalories = calorieValues.map((value) => Number((value / 25).toFixed(2)));

  charts.spendMix = new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          type: "bar",
          label: "Spend (INR)",
          data: spendValues,
          borderRadius: 8,
          backgroundColor: "rgba(101, 142, 255, 0.7)",
        },
        {
          type: "line",
          label: "Calories / 25",
          data: normalizedCalories,
          borderColor: "#27ae60",
          borderWidth: 2,
          pointRadius: 3,
          pointBackgroundColor: "#27ae60",
          tension: 0.35,
          yAxisID: "y1",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          labels: { boxWidth: 10, usePointStyle: true },
        },
      },
      scales: {
        x: { grid: { display: false } },
        y: {
          beginAtZero: true,
          grid: { color: "rgba(0,0,0,0.05)" },
        },
        y1: {
          beginAtZero: true,
          position: "right",
          grid: { drawOnChartArea: false },
        },
      },
    },
  });
}

function createMacroChart(macros) {
  const canvas = document.getElementById("macroChart");
  if (!canvas) return;

  destroyChart("macro");

  const values = [
    Math.max(0, Number(macros.protein) || 0),
    Math.max(0, Number(macros.carbs) || 0),
    Math.max(0, Number(macros.fat) || 0),
  ];
  const labels = ["Protein", "Carbs", "Fat"];
  const colors = ["#8b7bff", "#57cc99", "#ff8a65"];
  const hasData = values.some((value) => value > 0);
  const chartValues = hasData ? values : [1, 1, 1];
  const chartColors = hasData ? colors : ["#dbe2f3", "#dbe2f3", "#dbe2f3"];

  charts.macro = new Chart(canvas, {
    type: "doughnut",
    data: {
      labels,
      datasets: [
        {
          data: chartValues,
          backgroundColor: chartColors,
          borderWidth: 0,
          hoverOffset: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "64%",
      plugins: {
        legend: { display: false },
        tooltip: {
          enabled: hasData,
        },
      },
    },
  });

  const emptyState = document.getElementById("db-macro-empty");
  if (emptyState) {
    emptyState.style.display = hasData ? "none" : "block";
  }

  const legend = document.getElementById("db-macro-legend");
  if (legend) {
    legend.innerHTML = labels
      .map((label, index) => {
        return `
          <div class="db-legend-item">
            <span class="dot" style="background:${colors[index]}"></span>
            <span>${label}</span>
            <strong>${values[index].toFixed(1)}g</strong>
          </div>
        `;
      })
      .join("");
  }
}

function createDailyExpenseChart(labels, values) {
  const canvas = document.getElementById("dailyExpenseChart");
  if (!canvas) return;

  destroyChart("dailyExpense");

  charts.dailyExpense = new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Daily Expense",
          data: values,
          borderRadius: 8,
          backgroundColor: "rgba(255, 170, 82, 0.85)",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false } },
        y: { beginAtZero: true, grid: { color: "rgba(0,0,0,0.05)" } },
      },
    },
  });
}

function createBudgetGaugeChart(spent, target) {
  const canvas = document.getElementById("budgetGaugeChart");
  if (!canvas) return;

  destroyChart("budgetGauge");

  const safeTarget = Math.max(target || 0, 1);
  const clampedSpent = Math.min(spent, safeTarget);
  const remaining = Math.max(0, safeTarget - clampedSpent);

  charts.budgetGauge = new Chart(canvas, {
    type: "doughnut",
    data: {
      datasets: [
        {
          data: [clampedSpent, remaining],
          backgroundColor: ["#29b36a", "#d9f3e4"],
          borderWidth: 0,
          borderRadius: 8,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      circumference: 180,
      rotation: 270,
      cutout: "76%",
      plugins: {
        legend: { display: false },
        tooltip: { enabled: false },
      },
    },
  });
}

function createTopIngredientsChart(items) {
  const canvas = document.getElementById("topIngredientsChart");
  if (!canvas) return;

  destroyChart("topIngredients");

  const labels = items.map((item) => item.name);
  const data = items.map((item) => item.quantity);

  charts.topIngredients = new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Quantity Used",
          data,
          borderRadius: 8,
          backgroundColor: ["#f48fb1", "#64b5f6", "#81c784", "#ffb74d", "#9575cd"],
        },
      ],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { beginAtZero: true, grid: { color: "rgba(0,0,0,0.05)" } },
        y: { grid: { display: false } },
      },
    },
  });
}

function renderRecentDishes(items) {
  const container = document.getElementById("db-recent-dishes");
  if (!container) return;

  if (!items || !items.length) {
    container.innerHTML = "<li class='empty'>No meal logs yet.</li>";
    return;
  }

  container.innerHTML = items
    .slice()
    .reverse()
    .map(
      (item) => `
      <li>
        <div>
          <p>${item.name}</p>
          <small>${item.date}</small>
        </div>
        <strong>${inr.format(item.cost)}</strong>
      </li>
    `
    )
    .join("");
}

function renderDashboard(data) {
  const kpis = data.kpis || {};
  const spendTrend = data.spend_trend || { labels: [], values: [] };
  const calorieTrend = data.calorie_trend || { labels: [], values: [] };
  const budget = data.budget || { target: 15000, spent: 0, remaining: 15000, progress_pct: 0 };

  setText("db-total-spend", inr.format(kpis.total_spend || 0));
  setText("db-avg-cost", inr.format(kpis.avg_cost || 0));
  setText("db-total-meals", `${kpis.total_meals || 0} meals`);
  setText("db-avg-calories", `${(kpis.avg_calories || 0).toFixed(1)} kcal`);
  setText("db-stock-items", String(kpis.stock_items || 0));
  setText("db-priced-items", String(kpis.priced_ingredients || 0));
  setText("db-meals-logged", String(kpis.total_meals || 0));

  setText("db-budget-spent", inr.format(budget.spent || 0));
  setText("db-budget-remaining", `${inr.format(budget.remaining || 0)} left`);
  setText("db-budget-pct", `${(budget.progress_pct || 0).toFixed(1)}%`);

  const budgetBar = document.getElementById("db-budget-progress");
  if (budgetBar) {
    budgetBar.style.width = `${Math.max(0, Math.min(100, budget.progress_pct || 0))}%`;
  }

  createSpendMixChart(spendTrend.labels, spendTrend.values, calorieTrend.values || []);
  createMacroChart(data.macro_split || { protein: 0, carbs: 0, fat: 0 });
  createDailyExpenseChart(spendTrend.labels, spendTrend.values);
  createBudgetGaugeChart(budget.spent || 0, budget.target || 15000);
  createTopIngredientsChart(data.top_ingredients || []);
  renderRecentDishes(data.recent_dishes || []);
}

async function loadDashboard() {
  try {
    const response = await fetch("/api/dashboard");
    if (!response.ok) {
      throw new Error("Failed to load dashboard data");
    }

    const data = await response.json();
    renderDashboard(data);
  } catch (error) {
    console.error("Dashboard load error:", error);
    setText("db-total-spend", "INR 0.00");
  }
}

document.addEventListener("DOMContentLoaded", loadDashboard);
