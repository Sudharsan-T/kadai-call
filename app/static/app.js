(() => {
  "use strict";

  const SAMPLES = [
    "anna rendu kg arisi venum",
    "aama confirm",
    "paal irukka",
    "bhaiya do packet doodh chahiye",
    "haan confirm",
    "mera udhaar bakaya kitna hai",
    "ravi",
    "en kadan evlo, murugan",
    "sugar price evlo",
    "nandri"
  ];

  const GREETING_TEXT = "Vanakkam. Namaste. Hello. Tap a sample line, press DTMF, or type your own.";
  const DEFAULT_WIRE_TEXT = "Send a line or press a DTMF key to inspect the wire JSON.";
  const DEFAULT_WIRE_ROUTE = "POST /simulate or /relay";
  const DEBOUNCE_MS = 220;

  const log = document.getElementById("log");
  const logWrap = document.getElementById("logWrap");
  const wire = document.getElementById("wire");
  const wireStatus = document.getElementById("wireStatus");
  const wireRoute = document.getElementById("wireRoute");
  const copyWireBtn = document.getElementById("copyWireBtn");
  const sessionLabel = document.getElementById("sessionLabel");
  const turnCounter = document.getElementById("turnCounter");
  const form = document.getElementById("form");
  const textInput = document.getElementById("text");
  const composerFeedback = document.getElementById("composerFeedback");
  const sendBtn = document.getElementById("sendBtn");
  const runDemoBtn = document.getElementById("runDemoBtn");
  const resetBtn = document.getElementById("resetBtn");
  const keepCallBtn = document.getElementById("keepCallBtn");
  const confirmResetBtn = document.getElementById("confirmResetBtn");
  const modeSim = document.getElementById("modeSim");
  const modeRelay = document.getElementById("modeRelay");
  const pendingBanner = document.getElementById("pendingBanner");
  const pendingDetail = document.getElementById("pendingDetail");
  const pendingTotal = document.getElementById("pendingTotal");
  const confirmPendingBtn = document.getElementById("confirmPendingBtn");
  const cancelPendingBtn = document.getElementById("cancelPendingBtn");
  const ordersContainer = document.getElementById("ordersContainer");
  const ordersModeNote = document.getElementById("ordersModeNote");
  const orderCountPill = document.getElementById("orderCountPill");
  const samplesContainer = document.getElementById("samples");
  const ledgerDetails = document.getElementById("ledgerDetails");
  const ledgerBody = document.getElementById("ledgerBody");
  const ledgerSummary = document.getElementById("ledgerSummary");
  const twilioModePill = document.getElementById("twilioModePill");
  const twilioSigPill = document.getElementById("twilioSigPill");
  const statusTimeline = document.getElementById("statusTimeline");
  const twimlTabGather = document.getElementById("twimlTabGather");
  const twimlTabRelay = document.getElementById("twimlTabRelay");
  const twimlPreviewTag = document.getElementById("twimlPreviewTag");
  const copyTwimlBtn = document.getElementById("copyTwimlBtn");
  const twimlXml = document.getElementById("twimlXml");
  const healthPill = document.getElementById("healthPill");
  const healthText = document.getElementById("healthText");
  const resetDialog = document.getElementById("resetDialog");
  const toastEl = document.getElementById("toast");

  let mode = "sim";
  let session = newSessionId();
  let busy = false;
  let demoRunning = false;
  let lastActionKey = "";
  let lastActionAt = 0;
  let callerTurns = 0;
  let ordersByMode = { sim: [], relay: [] };
  let pendingByMode = { sim: {}, relay: {} };
  let lastTrace = null;
  let activeTwimlTab = "gather";
  let typingNode = null;
  let toastTimer = null;
  let copyTimer = null;
  let copyXmlTimer = null;

  function prefersReducedMotion() {
    return Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function newSessionId() {
    return "demo" + Math.random().toString(36).slice(2, 8);
  }

  function withinDebounce(key) {
    const now = Date.now();
    if (key === lastActionKey && now - lastActionAt < DEBOUNCE_MS) return true;
    lastActionKey = key;
    lastActionAt = now;
    return false;
  }

  function showToast(message, isError) {
    clearTimeout(toastTimer);
    toastEl.textContent = message;
    toastEl.classList.toggle("is-error", Boolean(isError));
    toastEl.classList.add("is-visible");
    toastTimer = setTimeout(() => {
      toastEl.classList.remove("is-visible");
    }, 2600);
  }

  function setComposerFeedback(message) {
    if (!message) {
      composerFeedback.hidden = true;
      composerFeedback.textContent = "";
      textInput.removeAttribute("aria-invalid");
      return;
    }
    composerFeedback.textContent = message;
    composerFeedback.hidden = false;
    textInput.setAttribute("aria-invalid", "true");
  }

  function updateBadge() {
    sessionLabel.textContent = "Session " + session + " · " + (mode === "sim" ? "Gather" : "Relay");
    turnCounter.textContent = callerTurns === 1 ? "1 caller turn" : callerTurns + " caller turns";
  }

  function setBusy(nextBusy) {
    busy = nextBusy;
    sendBtn.disabled = nextBusy;
    runDemoBtn.disabled = nextBusy;
    resetBtn.disabled = nextBusy;
    modeSim.disabled = nextBusy;
    modeRelay.disabled = nextBusy;
    log.setAttribute("aria-busy", String(nextBusy));
    document.querySelectorAll(".sample-chip, .dtmf-btn, .pending-actions button, .retry-btn").forEach(btn => {
      btn.disabled = nextBusy;
    });
    if (nextBusy) {
      showTyping();
    } else {
      hideTyping();
    }
  }

  function showTyping() {
    if (typingNode) return;
    const node = document.createElement("div");
    node.className = "typing-row";
    node.setAttribute("aria-label", "Waiting for shop reply");
    const dots = document.createElement("span");
    dots.className = "typing-dots";
    dots.setAttribute("aria-hidden", "true");
    for (let i = 0; i < 3; i += 1) {
      dots.appendChild(document.createElement("span"));
    }
    const label = document.createElement("span");
    label.textContent = "Shop is replying";
    node.appendChild(dots);
    node.appendChild(label);
    typingNode = node;
    log.appendChild(node);
    scrollLogToEnd();
  }

  function hideTyping() {
    if (typingNode && typingNode.parentNode) {
      typingNode.parentNode.removeChild(typingNode);
    }
    typingNode = null;
  }

  function scrollLogToEnd() {
    if (!logWrap) return;
    logWrap.scrollTo({
      top: logWrap.scrollHeight,
      behavior: prefersReducedMotion() ? "auto" : "smooth"
    });
  }

  function setMode(next, opts) {
    if (mode === next) return;
    const silent = Boolean(opts && opts.silent);
    mode = next;
    const isSim = mode === "sim";
    modeSim.classList.toggle("active", isSim);
    modeSim.setAttribute("aria-pressed", String(isSim));
    modeRelay.classList.toggle("active", !isSim);
    modeRelay.setAttribute("aria-pressed", String(!isSim));
    updateBadge();
    renderOrderSlip();
    if (!silent) {
      showToast("Switched to " + (isSim ? "Gather (/simulate)" : "ConversationRelay (/relay)"));
    }
  }

  function formatQty(qty) {
    const num = Number(qty);
    if (!Number.isFinite(num)) return String(qty);
    return String(Number.isInteger(num) ? Math.trunc(num) : num);
  }

  function hasAnyActiveOrder() {
    return (
      ordersByMode.sim.length > 0 ||
      ordersByMode.relay.length > 0 ||
      Boolean(pendingByMode.sim && pendingByMode.sim.item) ||
      Boolean(pendingByMode.relay && pendingByMode.relay.item)
    );
  }

  function updateOrderSlip(orders, pending, targetMode) {
    const key = targetMode === "relay" ? "relay" : "sim";
    ordersByMode[key] = Array.isArray(orders) ? orders : [];
    pendingByMode[key] = (pending && typeof pending === "object") ? pending : {};
    renderOrderSlip();
  }

  function renderOrderSlip() {
    const currentOrders = ordersByMode[mode] || [];
    const currentPending = pendingByMode[mode] || {};
    const otherMode = mode === "sim" ? "relay" : "sim";
    const otherCount = (ordersByMode[otherMode] || []).length;

    ordersModeNote.textContent = mode === "sim"
      ? "Gather session (/simulate)"
      : "Relay session (/relay)";

    const hasPending = Boolean(currentPending && currentPending.item);
    pendingBanner.hidden = !hasPending;
    if (hasPending) {
      pendingDetail.textContent = formatQty(currentPending.qty) + " × " + currentPending.item;
      pendingTotal.textContent = "₹" + currentPending.total;
    }

    const count = currentOrders.length;
    orderCountPill.textContent = count === 1 ? "1 order" : count + " orders";
    orderCountPill.classList.toggle("pill-olive", count > 0);
    orderCountPill.classList.toggle("pill-amber", count === 0 && hasPending);

    ordersContainer.textContent = "";
    if (count === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      if (hasPending) {
        empty.textContent = "Confirm the pending item above to add it to this session's order slip.";
      } else if (otherCount > 0) {
        const otherLabel = otherMode === "sim" ? "Gather (/simulate)" : "Relay (/relay)";
        empty.textContent = "No orders in this session yet. " + otherCount + (otherCount === 1 ? " order is" : " orders are") + " saved in " + otherLabel + ".";
      } else {
        empty.textContent = "No orders confirmed in this call yet. Try ordering rice or milk from the sample phrases.";
      }
      ordersContainer.appendChild(empty);
      return;
    }

    const list = document.createElement("ul");
    list.className = "orders-list";
    currentOrders.forEach(order => {
      const li = document.createElement("li");
      li.className = "order-item";

      const idSpan = document.createElement("span");
      idSpan.className = "order-id";
      idSpan.textContent = order.id !== undefined ? "#" + order.id : "#";

      const descSpan = document.createElement("span");
      descSpan.className = "order-desc";
      descSpan.textContent = formatQty(order.qty) + " × " + order.item;

      const totalSpan = document.createElement("span");
      totalSpan.className = "order-total";
      totalSpan.textContent = "₹" + order.total;

      li.appendChild(idSpan);
      li.appendChild(descSpan);
      li.appendChild(totalSpan);
      list.appendChild(li);
    });
    ordersContainer.appendChild(list);

    if (otherCount > 0) {
      const note = document.createElement("p");
      note.className = "orders-other-note";
      const otherLabel = otherMode === "sim" ? "Gather (/simulate)" : "Relay (/relay)";
      note.textContent = "Also " + otherCount + (otherCount === 1 ? " order" : " orders") + " in " + otherLabel + ".";
      ordersContainer.appendChild(note);
    }
  }

  function makeAlertIcon() {
    const ns = "http://www.w3.org/2000/svg";
    const icon = document.createElementNS(ns, "svg");
    icon.setAttribute("class", "icon");
    icon.setAttribute("viewBox", "0 0 24 24");
    icon.setAttribute("fill", "none");
    icon.setAttribute("stroke", "currentColor");
    icon.setAttribute("stroke-width", "2");
    icon.setAttribute("stroke-linecap", "round");
    icon.setAttribute("stroke-linejoin", "round");
    icon.setAttribute("aria-hidden", "true");
    const circle = document.createElementNS(ns, "circle");
    circle.setAttribute("cx", "12");
    circle.setAttribute("cy", "12");
    circle.setAttribute("r", "10");
    const line1 = document.createElementNS(ns, "line");
    line1.setAttribute("x1", "12");
    line1.setAttribute("y1", "8");
    line1.setAttribute("x2", "12");
    line1.setAttribute("y2", "12");
    const line2 = document.createElementNS(ns, "line");
    line2.setAttribute("x1", "12");
    line2.setAttribute("y1", "16");
    line2.setAttribute("x2", "12.01");
    line2.setAttribute("y2", "16");
    icon.appendChild(circle);
    icon.appendChild(line1);
    icon.appendChild(line2);
    return icon;
  }

  function addMessage(text, who, opts) {
    const options = opts || {};
    const row = document.createElement("div");
    row.className = "msg-row " + who;

    const bubble = document.createElement("div");
    if (who === "err") {
      bubble.className = "msg err";
      bubble.setAttribute("role", "alert");

      const left = document.createElement("div");
      left.className = "msg-err-left";
      left.appendChild(makeAlertIcon());

      const body = document.createElement("div");
      body.className = "msg-err-body";
      const main = document.createElement("span");
      main.textContent = text;
      const hint = document.createElement("span");
      hint.className = "msg-err-hint";
      hint.textContent = "Check that python3 -m app.server is running, then retry.";
      body.appendChild(main);
      body.appendChild(hint);
      left.appendChild(body);
      bubble.appendChild(left);

      if (typeof options.onRetry === "function") {
        const retry = document.createElement("button");
        retry.type = "button";
        retry.className = "retry-btn";
        retry.textContent = "Retry";
        retry.addEventListener("click", () => {
          if (busy || withinDebounce("retry")) return;
          row.remove();
          options.onRetry();
        });
        bubble.appendChild(retry);
      }
    } else {
      const meta = document.createElement("span");
      meta.className = "msg-meta";
      const routeTag = options.route ? " · " + options.route : "";
      meta.textContent = (who === "caller" ? "Caller" : "Shop") + routeTag;
      row.appendChild(meta);

      bubble.className = "msg " + who + (options.dtmf ? " is-dtmf" : "");
      bubble.textContent = text;
    }

    row.appendChild(bubble);
    log.appendChild(row);
    scrollLogToEnd();
  }

  function resetWirePreview() {
    wireRoute.textContent = DEFAULT_WIRE_ROUTE;
    wireStatus.textContent = "Waiting";
    wire.textContent = DEFAULT_WIRE_TEXT;
  }

  async function postJson(url, payload) {
    wireRoute.textContent = "POST " + url;
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    let data = {};
    try {
      data = await res.json();
    } catch (_) {
      data = {};
    }
    wire.textContent = JSON.stringify({ request: { url, payload }, status: res.status, body: data }, null, 2);
    wireStatus.textContent = res.ok ? res.status + " OK" : "HTTP " + res.status;
    if (!res.ok) {
      throw new Error(data.error || ("HTTP " + res.status));
    }
    return data;
  }

  async function refreshCatalog() {
    try {
      const res = await fetch("/catalog");
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();
      renderCatalog(data);
    } catch (_) {
      ledgerBody.textContent = "";
      const err = document.createElement("div");
      err.className = "empty-state";
      err.textContent = "Could not load live shop ledger.";
      ledgerBody.appendChild(err);
    }
  }

  function renderCatalog(data) {
    const items = Array.isArray(data && data.items) ? data.items : [];
    const udhaar = Array.isArray(data && data.udhaar) ? data.udhaar : [];
    ledgerSummary.textContent = items.length + " items · " + udhaar.length + " udhaar";
    ledgerBody.textContent = "";

    const stockWrap = document.createElement("div");
    const stockTitle = document.createElement("p");
    stockTitle.className = "ledger-heading";
    stockTitle.textContent = "Live stock & prices";
    stockWrap.appendChild(stockTitle);

    const table = document.createElement("table");
    table.className = "ledger-table";
    const thead = document.createElement("thead");
    const hRow = document.createElement("tr");
    ["Item", "Rate", "Stock"].forEach((label, idx) => {
      const th = document.createElement("th");
      th.textContent = label;
      if (idx > 0) th.className = "num";
      hRow.appendChild(th);
    });
    thead.appendChild(hRow);
    table.appendChild(thead);

    const tbody = document.createElement("tbody");
    items.forEach(item => {
      const tr = document.createElement("tr");
      const nameTd = document.createElement("td");
      nameTd.textContent = item.name + " (" + item.aliases.slice(0, 2).join(", ") + ")";

      const priceTd = document.createElement("td");
      priceTd.className = "num";
      priceTd.textContent = "₹" + item.price + "/" + item.unit;

      const stockTd = document.createElement("td");
      stockTd.className = item.stock <= 5 ? "num stock-low" : "num";
      stockTd.textContent = formatQty(item.stock);

      tr.appendChild(nameTd);
      tr.appendChild(priceTd);
      tr.appendChild(stockTd);
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    stockWrap.appendChild(table);
    ledgerBody.appendChild(stockWrap);

    const udhaarWrap = document.createElement("div");
    const udhaarTitle = document.createElement("p");
    udhaarTitle.className = "ledger-heading";
    udhaarTitle.textContent = "Sample udhaar names";
    udhaarWrap.appendChild(udhaarTitle);

    const chips = document.createElement("div");
    chips.className = "udhaar-chips";
    udhaar.forEach(entry => {
      const span = document.createElement("span");
      span.className = entry.balance === 0 ? "udhaar-chip is-clear" : "udhaar-chip";
      span.textContent = entry.name + ": ₹" + entry.balance;
      chips.appendChild(span);
    });
    udhaarWrap.appendChild(chips);
    ledgerBody.appendChild(udhaarWrap);
  }

  async function say(text, isRetry) {
    const clean = (text || "").trim();
    if (!clean || busy) return;
    setComposerFeedback("");
    const activeMode = mode;
    const route = activeMode === "relay" ? "/relay" : "/simulate";
    if (!isRetry) {
      callerTurns += 1;
      updateBadge();
      addMessage(clean, "caller", { route });
    }
    setBusy(true);
    try {
      if (activeMode === "relay") {
        const data = await postJson("/relay", { session, type: "prompt", voicePrompt: clean });
        hideTyping();
        const token = data.response && data.response.token;
        addMessage(token || "(no spoken reply)", "shop", { route: "/relay" });
        updateOrderSlip(data.orders, data.pending, "relay");
      } else {
        const data = await postJson("/simulate", { session, text: clean });
        hideTyping();
        addMessage(data.reply, "shop", { route: "/simulate" });
        updateOrderSlip(data.orders, data.pending, "sim");
      }
      refreshCatalog();
    } catch (err) {
      hideTyping();
      addMessage("Request failed: " + err.message, "err", {
        onRetry: () => say(clean, true)
      });
      showToast("Request failed: " + err.message, true);
    } finally {
      setBusy(false);
    }
  }

  async function sendDtmf(digit, isRetry) {
    if (busy) return;
    setComposerFeedback("");
    if (mode !== "relay") {
      setMode("relay", { silent: true });
      showToast("Switched to Relay (/relay) for keypad turn");
    }
    if (!isRetry) {
      callerTurns += 1;
      updateBadge();
      addMessage("[DTMF " + digit + "]", "caller", { route: "/relay", dtmf: true });
    }
    setBusy(true);
    try {
      const data = await postJson("/relay", { session, type: "dtmf", digit });
      hideTyping();
      const token = data.response && data.response.token;
      addMessage(token || "(no spoken reply)", "shop", { route: "/relay" });
      updateOrderSlip(data.orders, data.pending, "relay");
    } catch (err) {
      hideTyping();
      addMessage("DTMF failed: " + err.message, "err", {
        onRetry: () => sendDtmf(digit, true)
      });
      showToast("DTMF failed: " + err.message, true);
    } finally {
      setBusy(false);
    }
  }

  function requestResetCall() {
    if (busy) return;
    if (hasAnyActiveOrder() && typeof resetDialog.showModal === "function") {
      resetDialog.showModal();
      return;
    }
    resetCall();
  }

  function closeResetDialog() {
    if (resetDialog.open) resetDialog.close();
    resetBtn.focus();
  }

  async function resetCall() {
    setBusy(true);
    try {
      await postJson("/simulate/reset", { session });
    } catch (_) {
      // Proceed resetting local simulator state even if the old session was already cleared.
    }
    hideTyping();
    session = newSessionId();
    callerTurns = 0;
    log.textContent = "";
    ordersByMode = { sim: [], relay: [] };
    pendingByMode = { sim: {}, relay: {} };
    setComposerFeedback("");
    resetWirePreview();
    renderOrderSlip();
    updateBadge();
    addMessage(GREETING_TEXT, "shop", { route: "ready" });
    refreshCatalog();
    refreshTwilioTrace();
    setBusy(false);
    showToast("New call started");
    textInput.focus();
  }

  function renderTwimlBox() {
    if (!lastTrace) return;
    const isRelay = activeTwimlTab === "relay";
    twimlTabGather.classList.toggle("active", !isRelay);
    twimlTabGather.setAttribute("aria-pressed", String(!isRelay));
    twimlTabRelay.classList.toggle("active", isRelay);
    twimlTabRelay.setAttribute("aria-pressed", String(isRelay));
    const xml = isRelay ? lastTrace.relay_twiml : lastTrace.gather_twiml;
    twimlXml.textContent = xml || "(empty TwiML)";
    twimlPreviewTag.hidden = !(isRelay && lastTrace.relay_twiml_preview_only);
  }

  function renderTwilioTrace(data) {
    lastTrace = data || null;
    const isLive = Boolean(data && data.mode === "LIVE");
    twilioModePill.textContent = isLive ? "LIVE · no calls placed" : "MOCK · no Twilio creds";
    twilioModePill.classList.toggle("pill-olive", isLive);
    twilioModePill.classList.toggle("pill-amber", !isLive);
    twilioSigPill.textContent = (data && data.signature_enforced)
      ? "Sig: HMAC-SHA1 enforced"
      : "Sig: bypassed (mock)";

    statusTimeline.textContent = "";
    const events = Array.isArray(data && data.status_events) ? data.status_events : [];
    if (events.length === 0) {
      const emptyPill = document.createElement("span");
      emptyPill.className = "pill";
      emptyPill.textContent = "No status events yet — click Run 30s Demo";
      statusTimeline.appendChild(emptyPill);
    } else {
      events.forEach(ev => {
        const pill = document.createElement("span");
        const isDone = ev.status === "completed";
        pill.className = "pill " + (isDone ? "pill-olive" : "pill-amber");
        pill.textContent = ev.status + " (" + ev.mode + ")";
        statusTimeline.appendChild(pill);
      });
    }
    renderTwimlBox();
  }

  async function refreshTwilioTrace() {
    try {
      const res = await fetch("/twilio/trace?callSid=" + encodeURIComponent(session));
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();
      renderTwilioTrace(data);
    } catch (_) {
      twimlXml.textContent = "Could not load /twilio/trace.";
    }
  }

  async function postMockStatus(status) {
    try {
      const res = await fetch("/voice/status", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ CallSid: session, CallStatus: status })
      });
      if (res.ok) {
        await refreshTwilioTrace();
      }
    } catch (_) {
      // Non-fatal in mock UI preview.
    }
  }

  function waitMs(ms) {
    return new Promise(resolve => setTimeout(resolve, prefersReducedMotion() ? 40 : ms));
  }

  async function runGoldenDemo() {
    if (busy || demoRunning) return;
    demoRunning = true;
    runDemoBtn.disabled = true;
    try {
      try {
        await fetch("/simulate/reset", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session })
        });
      } catch (_) {
        // Proceed with a fresh demo call id.
      }
      session = newSessionId();
      callerTurns = 0;
      log.textContent = "";
      ordersByMode = { sim: [], relay: [] };
      pendingByMode = { sim: {}, relay: {} };
      setMode("sim", { silent: true });
      setComposerFeedback("");
      resetWirePreview();
      renderOrderSlip();
      updateBadge();
      if (ledgerDetails) ledgerDetails.open = true;
      addMessage(GREETING_TEXT, "shop", { route: "ready" });

      await postMockStatus("initiated");
      await waitMs(180);
      await postMockStatus("ringing");
      await waitMs(180);
      await postMockStatus("in-progress");

      const demoLines = [
        "anna rendu kg arisi venum",
        "aama confirm",
        "mera udhaar bakaya kitna hai",
        "ravi"
      ];
      for (let i = 0; i < demoLines.length; i += 1) {
        await say(demoLines[i], false);
        await waitMs(280);
      }

      await postMockStatus("completed");
      await refreshCatalog();
      showToast("30s demo complete — order #101 noted, stock updated, status completed");
    } finally {
      demoRunning = false;
      runDemoBtn.disabled = busy;
    }
  }

  async function copyText(value, okMsg, failMsg, btn, defaultLabel, setTimer) {
    if (!value.trim()) return;
    let ok = false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(value);
        ok = true;
      } else {
        throw new Error("clipboard unavailable");
      }
    } catch (_) {
      try {
        const ta = document.createElement("textarea");
        ta.value = value;
        ta.setAttribute("readonly", "");
        ta.className = "clipboard-helper";
        document.body.appendChild(ta);
        ta.select();
        ok = document.execCommand("copy");
        document.body.removeChild(ta);
      } catch (__) {
        ok = false;
      }
    }
    if (ok) {
      showToast(okMsg);
      btn.textContent = "Copied";
      setTimer(setTimeout(() => {
        btn.textContent = defaultLabel;
      }, 1600));
    } else {
      showToast(failMsg, true);
    }
  }

  async function copyWirePayload() {
    clearTimeout(copyTimer);
    await copyText(
      wire.textContent || "",
      "JSON payload copied",
      "Could not copy JSON payload",
      copyWireBtn,
      "Copy JSON",
      t => { copyTimer = t; }
    );
  }

  async function copyTwimlXml() {
    clearTimeout(copyXmlTimer);
    await copyText(
      twimlXml.textContent || "",
      "TwiML XML copied",
      "Could not copy TwiML XML",
      copyTwimlBtn,
      "Copy XML",
      t => { copyXmlTimer = t; }
    );
  }

  async function checkHealth() {
    try {
      const res = await fetch("/health");
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();
      if (data && data.ok) {
        healthPill.classList.remove("is-warn");
        if (data.conversation_relay_ready) {
          healthText.textContent = data.demo_mode ? "MOCK · Relay WS set" : "LIVE · sig enforced";
        } else {
          healthText.textContent = data.demo_mode ? "MOCK · no Twilio creds" : "LIVE · sig enforced";
        }
        return;
      }
      throw new Error("not ok");
    } catch (_) {
      healthPill.classList.add("is-warn");
      healthText.textContent = "Health check unavailable";
    }
  }

  // Wire up sample phrase chips
  SAMPLES.forEach(phrase => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "sample-chip";
    chip.textContent = phrase;
    chip.addEventListener("click", () => {
      if (busy || withinDebounce("sample:" + phrase)) return;
      say(phrase);
    });
    samplesContainer.appendChild(chip);
  });

  // Wire up static controls
  modeSim.addEventListener("click", () => {
    if (busy || withinDebounce("mode:sim")) return;
    setMode("sim");
  });
  modeRelay.addEventListener("click", () => {
    if (busy || withinDebounce("mode:relay")) return;
    setMode("relay");
  });

  document.querySelectorAll(".dtmf-btn[data-dtmf]").forEach(btn => {
    btn.addEventListener("click", () => {
      const digit = btn.getAttribute("data-dtmf");
      if (busy || withinDebounce("dtmf:" + digit)) return;
      sendDtmf(digit);
    });
  });

  confirmPendingBtn.addEventListener("click", () => {
    if (busy || withinDebounce("pending:confirm")) return;
    say("confirm");
  });
  cancelPendingBtn.addEventListener("click", () => {
    if (busy || withinDebounce("pending:cancel")) return;
    say("cancel");
  });

  runDemoBtn.addEventListener("click", runGoldenDemo);
  resetBtn.addEventListener("click", requestResetCall);
  twimlTabGather.addEventListener("click", () => {
    activeTwimlTab = "gather";
    renderTwimlBox();
  });
  twimlTabRelay.addEventListener("click", () => {
    activeTwimlTab = "relay";
    renderTwimlBox();
  });
  copyTwimlBtn.addEventListener("click", copyTwimlXml);
  keepCallBtn.addEventListener("click", closeResetDialog);
  confirmResetBtn.addEventListener("click", () => {
    if (resetDialog.open) resetDialog.close();
    resetCall();
  });
  resetDialog.addEventListener("cancel", () => {
    resetBtn.focus();
  });
  resetDialog.addEventListener("click", event => {
    if (event.target === resetDialog) closeResetDialog();
  });

  copyWireBtn.addEventListener("click", copyWirePayload);

  textInput.addEventListener("input", () => {
    if (!composerFeedback.hidden && textInput.value.trim()) {
      setComposerFeedback("");
    }
  });
  textInput.addEventListener("keydown", event => {
    if (event.key === "Escape" && !composerFeedback.hidden) {
      setComposerFeedback("");
    }
  });

  form.addEventListener("submit", event => {
    event.preventDefault();
    if (busy) return;
    const value = textInput.value;
    if (!value.trim()) {
      setComposerFeedback("Type a line or tap a sample phrase to send.");
      textInput.focus();
      return;
    }
    if (withinDebounce("submit:" + value.trim())) return;
    textInput.value = "";
    say(value);
  });

  updateBadge();
  renderOrderSlip();
  addMessage(GREETING_TEXT, "shop", { route: "ready" });
  checkHealth();
  refreshCatalog();
  refreshTwilioTrace();
})();
