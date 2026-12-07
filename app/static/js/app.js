const money = value => `₹${Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
let serverClockOffset = 0;

const savedTheme = localStorage.getItem("securebid-theme");
if (savedTheme) document.documentElement.setAttribute("data-bs-theme", savedTheme);

document.querySelector("[data-theme-toggle]")?.addEventListener("click", event => {
  const next = document.documentElement.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-bs-theme", next);
  localStorage.setItem("securebid-theme", next);
  event.currentTarget.querySelector("i").className = next === "dark" ? "bi bi-sun" : "bi bi-moon-stars";
});

function tickCountdowns() {
  document.querySelectorAll(".countdown[data-end]").forEach(el => {
    const end = new Date(el.dataset.end).getTime();
    const syncedNow = Date.now() + serverClockOffset;
    const diff = Math.max(0, end - syncedNow);
    const days = Math.floor(diff / 86400000);
    const hours = Math.floor((diff % 86400000) / 3600000);
    const mins = Math.floor((diff % 3600000) / 60000);
    const secs = Math.floor((diff % 60000) / 1000);
    el.textContent = days > 0
      ? `${days}d ${String(hours).padStart(2, "0")}h`
      : `${String(hours).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
    if (diff === 0 && !el.dataset.finished) {
      el.dataset.finished = "true";
      el.classList.add("ended");
      document.querySelectorAll(".bid-form input, .bid-form button, [data-live-bid]").forEach(control => control.disabled = true);
    }
  });
}

function showToast(title, message) {
  const wrap = document.querySelector(".toast-wrap") || document.body;
  const toast = document.createElement("div");
  toast.className = "app-toast alert alert-info shadow-lg";
  toast.innerHTML = `<strong>${title}</strong><br><span>${message}</span>`;
  wrap.appendChild(toast);
  setTimeout(() => toast.remove(), 4200);
}

tickCountdowns();
setInterval(tickCountdowns, 1000);
setTimeout(() => document.querySelectorAll(".app-toast").forEach(t => t.remove()), 5000);

document.querySelectorAll(".reveal").forEach((el, index) => {
  el.style.animationDelay = `${index * 80}ms`;
});

const detail = document.querySelector(".auction-detail[data-auction-id]");
if (detail && window.io) {
  const socket = io();
  const auctionId = detail.dataset.auctionId;
  socket.emit("join_auction", { auction_id: auctionId });
  setInterval(() => socket.emit("sync_countdown", { auction_id: auctionId }), 30000);

  document.querySelector("[data-live-bid]")?.addEventListener("click", () => {
    const input = document.querySelector("input[name='amount']");
    if (!input?.value) return showToast("Bid amount needed", "Enter an amount first.");
    socket.emit("place_bid", { auction_id: auctionId, amount: input.value });
  });

  socket.on("bid_update", data => {
    if (data.server_now) serverClockOffset = new Date(data.server_now).getTime() - Date.now();
    document.querySelectorAll(`.countdown[data-end]`).forEach(el => {
      if (data.ends_at) el.dataset.end = data.ends_at;
    });
    document.querySelector("#currentBid").textContent = money(data.amount);
    const bidInput = document.querySelector("input[name='amount']");
    if (bidInput && data.minimum_next_bid) bidInput.min = data.minimum_next_bid;
    const minNote = document.querySelector(".min-bid-note strong");
    if (minNote && data.minimum_next_bid) minNote.textContent = money(data.minimum_next_bid);
    const stream = document.querySelector("#bidStream");
    const row = document.createElement("div");
    row.className = "activity-item";
    row.innerHTML = `<i class="bi bi-broadcast"></i><div><strong>${money(data.amount)}</strong><span>${data.bidder} - just now</span></div>`;
    stream.prepend(row);
    showToast("New live bid", `${data.bidder} placed ${money(data.amount)}.`);
  });

  socket.on("countdown_sync", data => {
    if (data.server_now) serverClockOffset = new Date(data.server_now).getTime() - Date.now();
    document.querySelectorAll(".countdown[data-end]").forEach(el => {
      if (data.ends_at) {
        el.dataset.end = data.ends_at;
        delete el.dataset.finished;
      }
    });
    tickCountdowns();
  });

  socket.on("outbid_alert", data => {
    showToast("You were outbid", `${data.bidder} raised ${data.title} to ${money(data.amount)}.`);
    const bidInput = document.querySelector("input[name='amount']");
    if (bidInput && data.minimum_next_bid) {
      bidInput.min = data.minimum_next_bid;
      bidInput.value = data.minimum_next_bid;
      bidInput.focus();
    }
  });

  socket.on("bid_error", data => showToast("Bid rejected", data.message));
  socket.on("toast", data => showToast(data.title, data.message));
}
