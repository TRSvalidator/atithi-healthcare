const $ = (selector) => document.querySelector(selector);

const DEPARTMENTS = [
  "housekeeping", "dietary", "maintenance", "nursing",
  "rapid_response", "front_desk", "telehealth", "ai_assistant",
];

const titleCase = (value) =>
  value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

const age = (isoString) => {
  const seconds = Math.max(0, (Date.now() - new Date(isoString).getTime()) / 1000);
  if (seconds < 60) return `${Math.floor(seconds)}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  return `${Math.floor(seconds / 3600)}h`;
};

function bubble(text, kind, meta) {
  const node = document.createElement("div");
  node.className = `bubble ${kind}`;
  node.textContent = text;
  if (meta) {
    const span = document.createElement("span");
    span.className = "meta";
    span.textContent = meta;
    node.appendChild(span);
  }
  $("#conversation").appendChild(node);
  $("#conversation").scrollTop = $("#conversation").scrollHeight;
}

async function sendMessage() {
  const body = $("#message").value.trim();
  if (!body) return;
  bubble(body, "patient");
  $("#message").value = "";
  const response = await fetch("/webhooks/whatsapp/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ from: $("#patient").value, body }),
  });
  const data = await response.json();
  const c = data.classification;
  bubble(
    data.reply,
    "system",
    `${data.ticket.id} · ${titleCase(c.intent)} · ${c.priority} · ${titleCase(c.department)} · ${Math.round(c.confidence * 100)}% · ${c.language}`,
  );
  refresh();
}

async function act(ticketId, action) {
  await fetch(`/api/tickets/${ticketId}/${action}?actor=dashboard`, { method: "POST" });
  refresh();
}

function renderTickets(tickets) {
  const body = $("#tickets");
  body.innerHTML = "";
  if (!tickets.length) {
    body.innerHTML = '<tr><td class="empty" colspan="9">No requests yet — send one from the simulator.</td></tr>';
    return;
  }
  for (const ticket of tickets) {
    const row = document.createElement("tr");
    row.innerHTML = `
      <td>${ticket.id}</td>
      <td><span class="pill ${ticket.priority}">${ticket.priority}</span></td>
      <td>${titleCase(ticket.department)}</td>
      <td>${ticket.room}</td>
      <td class="msg">${ticket.message}</td>
      <td>${ticket.assignee}${ticket.escalated_to ? `<br><small>→ ${ticket.escalated_to}</small>` : ""}</td>
      <td><span class="status ${ticket.status}">${titleCase(ticket.status)}</span></td>
      <td>${age(ticket.created_at)}</td>
      <td class="row-actions"></td>`;
    const actions = row.querySelector(".row-actions");
    if (["open", "escalated"].includes(ticket.status)) {
      const ack = document.createElement("button");
      ack.textContent = "Ack";
      ack.onclick = () => act(ticket.id, "acknowledge");
      actions.appendChild(ack);
    }
    if (!["resolved", "auto_answered"].includes(ticket.status)) {
      const done = document.createElement("button");
      done.textContent = "Resolve";
      done.onclick = () => act(ticket.id, "resolve");
      actions.appendChild(done);
    }
    body.appendChild(row);
  }
}

function renderStats(stats) {
  $("#stats").innerHTML = `
    <div class="stat"><b>${stats.total_tickets}</b><span>Requests</span></div>
    <div class="stat"><b>${Math.round(stats.auto_answer_rate * 100)}%</b><span>Auto-answered</span></div>
    <div class="stat"><b>${stats.critical_open}</b><span>Critical open</span></div>
    <div class="stat"><b>${stats.escalations}</b><span>SLA escalations</span></div>`;
}

async function refresh() {
  const department = $("#filter").value;
  const query = department ? `?department=${department}` : "";
  const [ticketsResponse, statsResponse] = await Promise.all([
    fetch(`/api/tickets${query}`),
    fetch("/api/analytics"),
  ]);
  if (ticketsResponse.status === 401 || statsResponse.status === 401) {
    window.location.href = "/login";
    return;
  }
  const [tickets, stats] = await Promise.all([
    ticketsResponse.json(),
    statsResponse.json(),
  ]);
  renderTickets(tickets);
  renderStats(stats);
}

function init() {
  for (const dept of DEPARTMENTS) {
    const option = document.createElement("option");
    option.value = dept;
    option.textContent = titleCase(dept);
    $("#filter").appendChild(option);
  }
  $("#send").onclick = sendMessage;
  $("#signout").onclick = async () => {
    await fetch("/auth/logout", { method: "POST" });
    window.location.href = "/login";
  };
  $("#filter").onchange = refresh;
  $("#sweep").onclick = async () => {
    await fetch("/api/escalations/sweep", { method: "POST" });
    refresh();
  };
  document.querySelectorAll(".chip").forEach((chip) => {
    chip.onclick = () => {
      $("#message").value = chip.textContent;
    };
  });
  $("#message").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  });
  refresh();
  setInterval(refresh, 5000);
}

init();
