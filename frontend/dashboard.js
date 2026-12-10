const byId = (id) => document.getElementById(id);
const content = byId("content");
const dialog = byId("detail");
const detail = byId("detail-content");
const inr = new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR", maximumFractionDigits: 0});
const day = new Intl.DateTimeFormat("en-IN", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"});
const month = new Intl.DateTimeFormat("en-IN", {month: "short", year: "2-digit", timeZone: "UTC"});
const labels = {
  inactive: "Inactive ordering", payment_delay: "Payment delays", lost_key_product: "Key product loss",
  category_decline: "Category decline", broad_decline: "Broad decline", seasonal_dip: "Seasonal dip",
  undetermined: "Undetermined", pending: "Awaiting approval", open: "Open", escalated: "Escalated",
  approved: "Approved", rejected: "Rejected", engaged: "Engaged", recovered: "Recovered",
  clock_advanced: "Demo date advanced", unresolved: "Unresolved", opened: "Opened",
  email: "Email", whatsapp: "WhatsApp", tanks: "Water tanks", upvc_pipes: "uPVC pipes",
  cpvc_pipes: "CPVC pipes", fittings: "Fittings", solvents: "Solvents",
};
const PAGE_SIZE = 12;
const state = {
  view: "overview", date: "", summary: null, detections: [], cases: [], outbox: [],
  employees: new Map(), dealerLimit: PAGE_SIZE, caseFilter: "all", ready: false,
};
const views = {overview: "Dealer recovery", cases: "Recovery cases", outbox: "Simulated outbox"};

const escape = (value) => String(value ?? "").replace(/[&<>"']/g, (symbol) =>
  ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[symbol]);
const label = (value) => escape(labels[value] ?? value);
const money = (value) => value == null ? "—" : inr.format(value);
const dateText = (value) => value ? day.format(new Date(value)) : "—";
const dateMonth = (value) => month.format(new Date(value + "-01"));
const percentage = (value) => value == null ? "—" : (value > 0 ? "+" : "") + value.toFixed(1) + "%";
const pill = (value) => '<span class="pill" data-status="' + escape(value) + '">' + label(value) + "</span>";
const employee = (id) => {
  const person = state.employees.get(id);
  return person ? escape(person.name) + ' <span class="cell-detail">' + escape(person.title) + '</span>' : escape(id);
};

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const message = typeof error.detail === "string" ? error.detail : "Request failed (" + response.status + ").";
    throw new Error(message);
  }
  return response.json();
}

function tell(message = "", error = false) {
  byId("notice").textContent = message;
  byId("notice").dataset.error = error;
}

function metric(title, value, detailText, tone = "primary") {
  return '<dl class="metric" data-tone="' + tone + '"><dt>' + title + '</dt><dd>' + value +
    '<small>' + detailText + "</small></dd></dl>";
}

function empty(text) {
  return '<p class="empty">' + escape(text) + "</p>";
}

function table(headers, rows) {
  return '<div class="table-wrap"><table><thead><tr>' +
    headers.map((header) => '<th scope="col">' + header + "</th>").join("") +
    "</tr></thead><tbody>" + rows.join("") + "</tbody></table></div>";
}

function chart() {
  const data = state.summary.monthly_revenue.filter((entry) => {
    const [year, month] = entry.month.split("-").map(Number);
    const end = new Date(Date.UTC(year, month, 0)).toISOString().slice(0, 10);
    return end <= state.date;
  }).slice(-12);
  if (!data.length) return empty("No completed month is available at this date.");
  const peak = Math.max(...data.map((entry) => entry.revenue));
  const caption = data.map((entry) => dateMonth(entry.month) + " " + money(entry.revenue)).join(", ");
  return '<div class="chart" role="img" aria-label="' + escape(caption) + '">' +
    data.map((entry) => '<div title="' + escape(dateMonth(entry.month) + " · " + money(entry.revenue)) +
      '" style="height:' + (peak === 0 ? 0 : entry.revenue / peak * 100).toFixed(2) + '%"></div>').join("") +
    '</div><p class="chart-meta"><span>' + dateMonth(data[0].month) + '</span><span class="chart-current">' +
    dateMonth(data.at(-1).month) + " · " + money(data.at(-1).revenue) + "</span></p>";
}

function renderOverview() {
  const risk = state.detections.reduce((total, item) => total + (item.revenue_shortfall ?? 0), 0);
  const reviews = state.cases.filter((item) => item.review_status === "pending" && item.status !== "recovered").length;
  byId("nav-count").textContent = reviews ? String(reviews) : "";
  content.innerHTML = '<div class="kpis">' +
    metric("Dealers at risk", state.detections.length, "of " + state.summary.counts.dealers + " in the portfolio") +
    metric("Seasonal revenue shortfall", money(risk), "Across flagged dealers", "loss") +
    metric("Drafts awaiting review", reviews, "Across open cases", "review") +
    '</div><section class="panel"><div class="panel-head"><div><h2>Monthly invoice sales</h2>' +
    '<p>Up to 12 completed months through the analysis date</p></div></div>' + chart() + '</section>' +
    '<section class="panel"><div class="panel-head"><div><h2>Dealers at risk</h2><p>Ranked by priority: annualised revenue at risk × recovery likelihood. Weaker declines stay on the field officer\'s watchlist.</p></div>' +
    '<form id="dealer-lookup" class="controls"><label>Find a dealer<input name="query" id="dealer-query" type="search" placeholder="Name or ID, e.g. D0171" maxlength="90"></label><button>Inspect ID</button></form>' +
    '</div><div id="dealer-results"></div></section>';
  renderDealerRows();
}

function renderDealerRows(query = "") {
  const filtered = state.detections.filter((item) =>
    (item.dealer_id + " " + item.dealer_name).toLowerCase().includes(query.trim().toLowerCase()));
  const shown = filtered.slice(0, state.dealerLimit);
  byId("dealer-results").innerHTML = filtered.length ?
    table(["Dealer", "Seasonal change", "Revenue shortfall", "Priority", "Confidence", "Likely cause"], shown.map((item) =>
      '<tr><td><button type="button" class="row-link" data-dealer="' + escape(item.dealer_id) + '">' +
      escape(item.dealer_name) + '</button><span class="cell-detail">' + escape(item.dealer_id) + ' · ' + escape(item.tier) +
      '</span></td><td>' + percentage(item.recent.seasonal_change_pct) + '</td><td class="loss">' +
      money(item.revenue_shortfall) + '</td><td title="' +
      escape(item.priority ? money(item.priority.revenue_at_risk) + " at risk per year × " +
        Math.round(item.priority.recovery_likelihood * 100) + "% likely to recover" : "") + '">' +
      (item.priority ? money(item.priority.score) : "–") + '</td><td>' + escape(item.confidence ?? "–") +
      '</td><td>' + pill(item.hypothesis) + "</td></tr>")) +
    '<div class="table-footer"><span aria-live="polite">Showing ' + shown.length + ' of ' + filtered.length +
    ' dealers</span>' + (shown.length < filtered.length ? '<button type="button" id="more-dealers">Show more dealers</button>' : '') +
    '</div>' :
    empty("No flagged dealers match. You can inspect any dealer by ID.");
}

function renderCases() {
  const filters = {"all": "All cases", "pending": "Awaiting approval", "escalated": "Escalated", "recovered": "Recovered"};
  const pending = (item) => item.review_status === "pending" && item.status !== "recovered";
  const cases = state.cases.filter((item) => state.caseFilter === "all" ||
    (state.caseFilter === "pending" ? pending(item) : item.status === state.caseFilter));
  content.innerHTML = '<section class="panel"><div class="panel-head"><div><h2>Case queue</h2>' +
    '<p>Review draft outreach, check ownership, and record follow-up outcomes.</p></div>' +
    '<label class="case-filter">Filter cases<select id="case-filter">' + Object.entries(filters).map(([value, text]) =>
      '<option value="' + value + '">' + text + '</option>').join("") + '</select></label></div><div id="case-results">' +
    (cases.length ? table(["Dealer", "Owner", "Case status", "Draft review", "Follow-up"], cases.map((item) =>
      '<tr><td><button class="row-link" data-case="' + escape(item.case_id) + '">' + escape(item.detection.dealer_name) +
      '</button><span class="cell-detail">' + escape(item.dealer_id) + ' · ' + dateText(item.opened_on) +
      '</span></td><td>' + employee(item.owner_id) + '</td><td>' + pill(item.status) + '</td><td>' +
      pill(item.review_status) + '</td><td>' + dateText(item.followup_due_on) + '</td></tr>')) :
      empty(state.cases.length ? "No cases match this filter." :
        "No cases yet. Open a flagged dealer from Overview to prepare a draft.")) + "</div></section>";
  byId("case-filter").value = state.caseFilter;
}

function renderOutbox() {
  content.innerHTML = '<section class="panel"><div class="panel-head"><div><h2>Approved messages</h2>' +
    '<p>Messages are captured for this demo. No email or WhatsApp messages leave the app.</p></div></div>' +
    (state.outbox.length ? table(["Queued on", "Case", "Channel", "Approved by"], state.outbox.map((item, index) =>
      '<tr><td>' + dateText(item.queued_on) + '</td><td><button class="row-link" data-message="' + index + '">' +
      escape(item.case_id) + '</button></td><td>' + label(item.channel) + '</td><td>' +
      escape(item.approved_by) + '</td></tr>')) : empty("The outbox is empty. Approved messages will appear here.")) + "</section>";
}

function render() {
  byId("title").textContent = views[state.view];
  byId("snapshot-form").hidden = state.view !== "overview";
  for (const link of document.querySelectorAll("[data-view]")) {
    if (link.dataset.view === state.view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (state.view === "overview") renderOverview();
  else if (state.view === "cases") renderCases();
  else renderOutbox();
}

function detailHeading(title, subtitle) {
  return '<header class="detail-head"><div><h2 id="detail-title" tabindex="-1">' + escape(title) + '</h2><p>' +
    escape(subtitle) + '</p></div><form method="dialog"><button aria-label="Close details">Close</button></form></header>';
}

function showDetail(markup) {
  detail.innerHTML = markup + '<p id="detail-error" class="detail-error" role="alert"></p>';
  if (!dialog.open) dialog.showModal();
  byId("detail-title").focus();
}

function period(title, actual, seasonal, target) {
  return '<dl class="period"><dt><strong>' + title + '</strong></dt><dd>' + money(actual) +
    '</dd><dt>Same period last year</dt><dd>' + money(seasonal) +
    '</dd><dt>Target</dt><dd>' + money(target) + '</dd></dl>';
}

function detectionDetail(item) {
  const evidence = item.evidence;
  const periods = [["Month to date", item.mtd], ["Quarter to date", item.qtd], ["Year to date", item.ytd]];
  const sales = periods.map(([title, values]) => period(title, values.actual.revenue, values.seasonal.revenue, values.target)).join("");
  const changes = [...evidence.categories, ...evidence.skus.slice(0, 4)];
  const rows = changes.map((row) =>
    "<tr><td>" + label(row.key) + "</td><td>" + money(row.actual) + "</td><td>" + money(row.seasonal) +
    "</td><td>" + percentage(row.change_pct) + "</td></tr>");
  const subtitle = item.dealer_id + " · " + item.tier + " · " + dateText(item.as_of);
  showDetail(detailHeading(item.dealer_name, subtitle) +
    '<p>' + pill(item.flagged ? item.hypothesis : item.hypothesis === "seasonal_dip" ? "seasonal_dip" : "No case recommended") + '</p>' +
    '<p>' + escape(item.explanation) + '</p><div class="periods">' + sales + '</div>' +
    '<section class="detail-section"><h3>90-day ordering and payments</h3><p>' +
    money(item.recent.actual.revenue) + ' current sales · ' + percentage(item.recent.seasonal_change_pct) +
    ' vs last year · ' + percentage(item.previous_change_pct) + ' vs preceding period</p><p>Orders ' +
    escape(item.recent.actual.orders ?? "—") + " vs " + escape(item.recent.seasonal.orders ?? "—") +
    " last year · Last order " + dateText(evidence.last_order) + " · Overdue balance " + money(evidence.overdue_balance) +
    '</p></section><section class="detail-section"><h3>Product evidence</h3>' +
    (rows.length ? table(["Category or SKU", "Current sales", "Matched sales", "Change"], rows) :
      empty("Comparable product history is unavailable.")) + '</section>' +
    (item.flagged ? '<div class="controls"><button class="primary" data-open-case="' +
      escape(item.dealer_id) + '" data-date="' + escape(item.as_of) + '">Open recovery case</button></div>' : ""));
}

function draftPanel(message) {
  return '<div class="draft"><h3>' + label(message.channel) + '</h3><p class="muted">' + escape(message.recipient) +
    '</p>' + (message.subject ? '<p><strong>' + escape(message.subject) + '</strong></p>' : '') +
    '<p class="message">' + escape(message.body) + '</p></div>';
}

function caseDetail(item) {
  const canReview = item.review_status === "pending" && item.status !== "recovered";
  const offer = item.review.offer ? "Offer · " + escape(item.review.offer.name) : "Check-in draft";
  const history = item.history.map((entry) => '<li><strong>' + label(entry.event) + '</strong> · ' +
    dateText(entry.on) + ' · ' + escape(entry.actor) + ' · ' + escape(entry.owner_id) +
    (entry.note ? '<br>' + escape(entry.note) : '') + '</li>').join("");
  const suggestedDate = item.clock_on < item.followup_due_on ? item.followup_due_on :
    item.next_escalation_on ?? item.clock_on;
  const followup = '<form id="followup-form" data-case-id="' + escape(item.case_id) + '">' +
    '<div class="controls"><label>Demo date<input name="on" type="date" min="' + escape(item.clock_on) +
    '" value="' + escape(suggestedDate) + '" required></label>' +
    '<label>Outcome<select name="outcome"><option value="advance">Advance date</option><option value="unresolved">Still unresolved</option><option value="recovered">Recovered</option></select></label>' +
    '<label>Reviewer<input name="reviewer" required maxlength="80" autocomplete="name"></label></div>' +
    '<div class="controls"><label>Follow-up note<input name="note" maxlength="500" placeholder="Required when recovered"></label>' +
    '<button type="submit">Record follow-up</button></div></form>';
  showDetail(detailHeading(item.detection.dealer_name, item.case_id) + pill(item.status) +
    '<div class="controls"><p><strong>Owner</strong> ' + employee(item.owner_id) + '</p><p><strong>Follow-up</strong> ' +
    dateText(item.followup_due_on) + '</p><p><strong>Next escalation</strong> ' + dateText(item.next_escalation_on) + '</p></div>' +
    '<section class="detail-section"><h3>' + offer + '</h3><p>' + label(item.review_status) + '</p>' +
    item.review.messages.map(draftPanel).join("") +
    (canReview ? '<form id="review-form" data-case-id="' + escape(item.case_id) + '" data-revision="' + escape(item.review.revision) +
      '" class="controls"><label>Reviewer<input name="reviewer" required maxlength="80" autocomplete="name"></label>' +
      '<button type="submit" name="decision" value="approve" class="primary">Approve to simulated outbox</button>' +
      '<button type="submit" name="decision" value="reject">Reject draft</button></form>' : '') + '</section>' +
    (item.status !== "recovered" ? '<section class="detail-section"><h3>Follow-up</h3><p>Current demo date ' +
      dateText(item.clock_on) + '</p>' + followup + '</section>' : '') +
    '<section class="detail-section"><h3>Case history</h3><ol class="history">' + history + '</ol></section>');
}

async function refreshCases() {
  state.cases = await api("/api/recovery/cases?limit=300");
  const count = state.cases.filter((item) => item.review_status === "pending" && item.status !== "recovered").length;
  byId("nav-count").textContent = count ? String(count) : "";
}

async function changeView() {
  const next = location.hash.slice(1);
  state.view = Object.hasOwn(views, next) ? next : "overview";
  if (!state.ready) return;
  tell();
  try {
    if (state.view === "cases") await refreshCases();
    if (state.view === "outbox") state.outbox = await api("/api/recovery/outbox?limit=200");
    render();
  } catch (error) {
    tell(error.message, true);
  }
}

async function loadDetection(id, date = state.date) {
  const query = new URLSearchParams();
  if (date) query.set("as_of", date);
  if (id) query.set("dealer_id", id);
  const rows = await api("/api/recovery/detections?" + query);
  if (!id) state.detections = rows;
  return rows;
}

async function buttonAction(button, operation, onError = (error) => tell(error.message, true)) {
  button.disabled = true;
  try {
    await operation();
  } catch (error) {
    onError(error);
  } finally {
    button.disabled = false;
  }
}

async function inspectDealer(id, button) {
  const known = state.detections.find((item) => item.dealer_id === id);
  if (known) detectionDetail(known);
  else await buttonAction(button, async () => detectionDetail((await loadDetection(id))[0]));
}

window.addEventListener("hashchange", changeView);
byId("snapshot-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!state.ready) return;
  buttonAction(event.submitter, async () => {
    const date = byId("snapshot").value;
    tell("Analyzing dealer sales…");
    await loadDetection(null, date);
    state.date = date;
    state.dealerLimit = PAGE_SIZE;
    render();
    tell("Analysis updated for " + dateText(date) + ".");
  });
});
content.addEventListener("input", (event) => {
  if (event.target.id === "dealer-query") {
    state.dealerLimit = PAGE_SIZE;
    renderDealerRows(event.target.value);
  }
});
content.addEventListener("change", (event) => {
  if (event.target.id !== "case-filter") return;
  state.caseFilter = event.target.value;
  renderCases();
  byId("case-filter").focus();
});
content.addEventListener("submit", (event) => {
  if (event.target.id !== "dealer-lookup") return;
  event.preventDefault();
  const id = byId("dealer-query").value.trim().toUpperCase();
  if (!/^D\d{4}$/.test(id)) {
    tell("Enter a dealer ID like D0171 to inspect a specific dealer.", true);
    return;
  }
  tell();
  inspectDealer(id, event.submitter);
});
content.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  tell();
  if (button.id === "more-dealers") {
    const firstNew = state.dealerLimit;
    state.dealerLimit += PAGE_SIZE;
    renderDealerRows(byId("dealer-query").value);
    document.querySelectorAll("#dealer-results [data-dealer]")[firstNew]?.focus();
  }
  if (button.dataset.dealer) inspectDealer(button.dataset.dealer, button);
  if (button.dataset.case) buttonAction(button, async () => caseDetail(await api("/api/recovery/cases/" + encodeURIComponent(button.dataset.case))));
  if (button.dataset.message !== undefined) {
    const item = state.outbox[Number(button.dataset.message)];
    showDetail(detailHeading("Simulated message", item.case_id + " · " + dateText(item.queued_on)) + draftPanel(item));
  }
});

const detailError = (error) => { byId("detail-error").textContent = error.message; };
detail.addEventListener("click", (event) => {
  const button = event.target.closest("[data-open-case]");
  if (!button) return;
  buttonAction(button, async () => {
    const item = await api("/api/recovery/cases", {dealer_id: button.dataset.openCase, as_of: button.dataset.date});
    await refreshCases();
    if (state.view === "overview") render();
    caseDetail(item);
  }, detailError);
});

detail.addEventListener("submit", (event) => {
  const form = event.target;
  if (!["review-form", "followup-form"].includes(form.id)) return;
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  const review = form.id === "review-form";
  const payload = review ? {reviewer: data.reviewer, revision: form.dataset.revision, decision: event.submitter.value} : data;
  const action = review ? "/review" : "/followup";
  const buttons = [...form.querySelectorAll("button")];
  buttons.forEach((button) => { button.disabled = true; });
  byId("detail-error").textContent = "";
  api("/api/recovery/cases/" + encodeURIComponent(form.dataset.caseId) + action, payload)
    .then(async (updated) => {
      caseDetail(updated);
      await refreshCases();
      if (state.view !== "outbox") render();
    })
    .catch(detailError)
    .finally(() => buttons.forEach((button) => { button.disabled = false; }));
});

async function start() {
  try {
    const [summary, hierarchy, , detections] = await Promise.all([
      api("/api/summary"), api("/api/hierarchy"), refreshCases(), loadDetection(),
    ]);
    state.summary = summary;
    state.employees = new Map(hierarchy.map((person) => [person.employee_id, person]));
    state.date = detections[0]?.as_of ?? summary.data_window.last;
    const snapshot = byId("snapshot");
    snapshot.value = state.date;
    snapshot.min = summary.data_window.first;
    snapshot.max = state.date;
    state.ready = true;
    await changeView();
  } catch (error) {
    content.innerHTML = '<p class="empty">Could not load dealer data. <button id="retry">Retry</button></p>';
    byId("retry").addEventListener("click", () => location.reload());
    tell(error.message, true);
  }
}

start();
