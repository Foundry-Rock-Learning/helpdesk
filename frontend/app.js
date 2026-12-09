// The whole frontend: fetch JSON from the backend, draw it, send changes back.
// There is no build step. A real company frontend is usually a React or Angular
// app with its own package.json; this one stays plain so the course stays on Python.

const API = window.HELPDESK_CONFIG.apiBaseUrl;
const el = (id) => document.getElementById(id);

async function api(path, options = {}) {
  // Only requests that carry a body need to say what format the body is in.
  const headers = options.body ? { "Content-Type": "application/json" } : {};
  const response = await fetch(API + path, { headers, ...options });
  const body = await response.json();
  if (!response.ok) {
    // FastAPI puts the reason in "detail": a string, or a list for validation errors.
    const detail = Array.isArray(body.detail) ? body.detail.map((d) => d.msg).join("; ") : body.detail;
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return body;
}

function showError(message) {
  el("error").textContent = message;
  el("error").hidden = !message;
}

function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text; // textContent, never innerHTML: ticket titles are user input
  if (className) td.className = className;
  return td;
}

function button(label, onClick) {
  const b = document.createElement("button");
  b.textContent = label;
  b.className = "small";
  b.addEventListener("click", onClick);
  return b;
}

// The AI's suggestion sits beside what the requester chose. It never replaces it:
// a person reads both and decides.
function suggestionCell(ticket) {
  const td = document.createElement("td");
  td.className = "suggestion";
  if (!ticket.suggestion) {
    td.append(button("Suggest", () => suggestFor(ticket.id)));
    return td;
  }
  const s = ticket.suggestion;
  const labels = document.createElement("strong");
  labels.textContent = `${s.priority} · ${s.category}`;
  if (s.priority !== ticket.priority) labels.className = "differs"; // disagrees with the requester
  const summary = document.createElement("span");
  summary.textContent = s.summary; // model output is untrusted text too: textContent again
  td.append(labels, summary);
  td.title = `Suggested by ${ticket.suggested_by}`;
  return td;
}

function renderTickets(tickets) {
  const rows = tickets.map((ticket) => {
    const tr = document.createElement("tr");
    const status = ticket.overdue ? "overdue" : ticket.status;
    const title = cell(ticket.title);
    title.title = ticket.description;
    tr.append(
      cell(ticket.id),
      title,
      cell(ticket.requester),
      cell(ticket.priority, `badge ${ticket.priority}`),
      suggestionCell(ticket),
      cell(status, ticket.overdue ? "warn" : ""),
    );
    const action = document.createElement("td");
    if (ticket.status === "open") action.append(button("Close", () => closeTicket(ticket.id)));
    tr.append(action);
    return tr;
  });
  el("tickets").replaceChildren(...rows);
  el("empty").hidden = tickets.length > 0;
}

async function refresh() {
  try {
    const filter = el("filter").value;
    const [tickets, summary, health] = await Promise.all([
      api("/api/tickets" + (filter ? `?status=${filter}` : "")),
      api("/api/summary"),
      api("/health"),
    ]);
    renderTickets(tickets);
    el("count-open").textContent = summary.open;
    el("count-overdue").textContent = summary.overdue;
    el("count-closed").textContent = summary.closed;
    el("connection").textContent =
      `Connected to ${API} (${health.env}) · AI suggestions from: ${health.triage_model}`;
    showError("");
  } catch (error) {
    el("connection").textContent = "Not connected";
    const unreachable = error instanceof TypeError; // fetch could not reach the server at all
    showError(
      unreachable
        ? `Cannot reach the API at ${API}. Is the backend running (python -m backend), and is this page's address listed in FRONTEND_ORIGINS in .env?`
        : error.message,
    );
  }
}

async function closeTicket(id) {
  try {
    await api(`/api/tickets/${id}/close`, { method: "POST" });
  } catch (error) {
    showError(error.message);
    return;
  }
  refresh();
}

async function suggestFor(id) {
  try {
    await api(`/api/tickets/${id}/triage`, { method: "POST" });
  } catch (error) {
    showError(`No AI suggestion for ticket ${id}: ${error.message}`);
    return;
  }
  refresh();
}

el("new-ticket").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const data = Object.fromEntries(new FormData(form));
  try {
    await api("/api/tickets", { method: "POST", body: JSON.stringify(data) });
    form.reset();
  } catch (error) {
    showError(error.message);
    return;
  }
  refresh();
});

el("filter").addEventListener("change", refresh);
refresh();
