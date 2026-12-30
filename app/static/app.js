const form = document.querySelector("#question-form");
const taskField = document.querySelector("#task");
const urlField = document.querySelector("#start-url");
const askButton = document.querySelector("#ask-button");
const buttonLabel = document.querySelector(".button-label");
const responsePanel = document.querySelector("#response-panel");
const responseState = document.querySelector("#response-state");
const responseError = document.querySelector("#response-error");
const answer = document.querySelector("#answer");

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const task = taskField.value.trim();
  if (!task) {
    taskField.focus();
    return;
  }

  responsePanel.hidden = false;
  responseError.hidden = true;
  answer.textContent = "";
  responseState.textContent = "Thinking…";
  askButton.disabled = true;
  buttonLabel.textContent = "Working…";

  const payload = { task };
  const startUrl = urlField.value.trim();
  if (startUrl) payload.start_url = startUrl;

  try {
    const response = await fetch("/agent/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const data = await response.json();
      const detail = typeof data.detail === "string" ? data.detail : "The agent could not complete your request.";
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let completed = false;

    const handleEvent = (eventText) => {
      const dataLine = eventText.split("\n").find((line) => line.startsWith("data: "));
      if (!dataLine) return;
      const event = JSON.parse(dataLine.slice(6));
      if (event.type === "token") {
        answer.textContent += event.text;
        responseState.textContent = "Writing…";
      } else if (event.type === "done") {
        completed = true;
        responseState.textContent = answer.textContent ? "Complete" : "No answer returned";
      } else if (event.type === "error") {
        throw new Error(event.detail || "The agent could not complete your request.");
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const events = buffer.split("\n\n");
      buffer = events.pop() || "";
      for (const eventText of events) handleEvent(eventText);
      if (done) break;
    }
    if (buffer.trim()) handleEvent(buffer);
    if (!completed) throw new Error("The connection ended before the agent finished.");
  } catch (error) {
    responseState.textContent = "Unable to answer";
    responseError.textContent = error instanceof Error ? error.message : "A network error occurred. Please try again.";
    responseError.hidden = false;
  } finally {
    askButton.disabled = false;
    buttonLabel.textContent = "Ask TalkToBroker";
    responsePanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
});

const refreshButton = document.querySelector("#portfolio-refresh");
const refreshLabel = document.querySelector("#portfolio-refresh-label");
const portfolioError = document.querySelector("#portfolio-error");
const refreshedLabel = document.querySelector("#portfolio-refreshed");
const holdingsBody = document.querySelector("#holdings-body");
const holdingsCount = document.querySelector("#holdings-count");
const currencyFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});
const quantityFormatter = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
let portfolioHoldings = [];
let sortColumn = "market_value";
let sortDirection = -1;

const formatMoney = (value) => currencyFormatter.format(Number(value) || 0);
const formatPercent = (value) => `${(Number(value) || 0).toFixed(2)}%`;
const valueTone = (value) => (Number(value) > 0 ? "gain" : Number(value) < 0 ? "loss" : "neutral");

function renderPortfolio(data) {
  const summary = data.summary || {};
  document.querySelector("#metric-investment").textContent = formatMoney(summary.total_investment);
  document.querySelector("#metric-value").textContent = formatMoney(summary.current_value);

  const profitLoss = document.querySelector("#metric-profit-loss");
  profitLoss.textContent = formatMoney(summary.profit_loss);
  profitLoss.className = valueTone(summary.profit_loss);

  const totalReturn = document.querySelector("#metric-return");
  totalReturn.textContent = formatPercent(summary.return_percent);
  totalReturn.className = valueTone(summary.return_percent);

  portfolioHoldings = Array.isArray(data.holdings) ? data.holdings : [];
  holdingsCount.textContent = `${portfolioHoldings.length} ${portfolioHoldings.length === 1 ? "holding" : "holdings"}`;
  renderHoldings();

  const refreshedAt = new Date(data.refreshed_at);
  refreshedLabel.textContent = Number.isNaN(refreshedAt.getTime())
    ? "Updated just now"
    : `Last refreshed ${refreshedAt.toLocaleString()}`;

  if (typeof data.sync_warning === "string" && data.sync_warning) {
    const lastUpdated = new Date(data.refreshed_at);
    const lastUpdatedText = Number.isNaN(lastUpdated.getTime())
      ? data.refreshed_at
      : lastUpdated.toLocaleString();
    portfolioError.textContent = `Could not update from Zerodha. Showing saved portfolio values last updated ${lastUpdatedText}.`;
    portfolioError.classList.add("portfolio-warning");
    portfolioError.hidden = false;
  } else {
    portfolioError.classList.remove("portfolio-warning");
    portfolioError.hidden = true;
  }
}

function renderHoldings() {
  const sorted = [...portfolioHoldings].sort((left, right) => {
    const a = left[sortColumn];
    const b = right[sortColumn];
    const comparison = typeof a === "string" ? a.localeCompare(b) : Number(a) - Number(b);
    return comparison * sortDirection;
  });
  holdingsBody.replaceChildren();

  if (!sorted.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 8;
    cell.className = "empty-holdings";
    cell.textContent = "No current holdings were returned by Zerodha.";
    row.append(cell);
    holdingsBody.append(row);
    return;
  }

  for (const holding of sorted) {
    const row = document.createElement("tr");
    const cells = [
      `${holding.name} · ${holding.symbol}`,
      quantityFormatter.format(Number(holding.quantity) || 0),
      formatMoney(holding.average_price),
      formatMoney(holding.current_price),
      formatMoney(holding.investment),
      formatMoney(holding.market_value),
      formatMoney(holding.profit_loss),
      formatPercent(holding.profit_loss_percent),
    ];
    cells.forEach((value, index) => {
      const cell = document.createElement("td");
      cell.textContent = value;
      if (index === 6 || index === 7) cell.className = valueTone(holding.profit_loss);
      if (index === 0) cell.className = "stock-cell";
      row.append(cell);
    });
    holdingsBody.append(row);
  }

  document.querySelectorAll("[data-sort]").forEach((button) => {
    const active = button.dataset.sort === sortColumn;
    button.querySelector("span").textContent = active ? (sortDirection > 0 ? "↑" : "↓") : "";
    button.setAttribute("aria-sort", active ? (sortDirection > 0 ? "ascending" : "descending") : "none");
  });
}

document.querySelectorAll("[data-sort]").forEach((button) => {
  button.addEventListener("click", () => {
    const column = button.dataset.sort;
    if (column === sortColumn) sortDirection *= -1;
    else {
      sortColumn = column;
      sortDirection = column === "name" ? 1 : -1;
    }
    renderHoldings();
  });
});

async function loadPortfolio(syncFromZerodha = false) {
  if (syncFromZerodha) {
    refreshButton.disabled = true;
    refreshLabel.textContent = "Syncing…";
  }
  portfolioError.hidden = true;
  try {
    const response = await fetch(syncFromZerodha ? "/api/portfolio/refresh" : "/api/portfolio", {
      method: syncFromZerodha ? "POST" : "GET",
      cache: "no-store",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Could not load the saved portfolio.");
    renderPortfolio(data);
  } catch (error) {
    portfolioError.textContent = error instanceof Error ? error.message : "A network error occurred. Please try again.";
    portfolioError.classList.remove("portfolio-warning");
    portfolioError.hidden = false;
    if (refreshedLabel.textContent === "No saved snapshot") {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 8;
      cell.className = "empty-holdings";
      cell.textContent = "No saved holdings yet. Select Sync from Zerodha to load them.";
      row.append(cell);
      holdingsBody.replaceChildren(row);
    }
  } finally {
    if (syncFromZerodha) {
      refreshButton.disabled = false;
      refreshLabel.textContent = "Sync from Zerodha";
    }
  }
}

refreshButton.addEventListener("click", () => loadPortfolio(true));
loadPortfolio();
