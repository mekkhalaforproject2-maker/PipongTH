const GENG_FACES = [
  "สองคณฑ์", "สองตาโต", "สององคต",
  "สามคณฑ์", "สามตาโต", "สามนก",
  "สี่คณฑ์", "สี่มะเขือ", "สี่นม",
  "ห้าคณฑ์", "ห้านก", "ห้าแตงโม",
  "หกคณฑ์", "หกตาโต", "หกละเอียด",
  "เจ็ดคณฑ์", "เจ็ดพัด", "เจ็ดนก",
  "แปดคณฑ์", "แปดตาโต", "แปดละเอียด",
  "เก้าคณฑ์", "เก้าจัน", "เก้าแดง",
];

const els = {
  roomInput: document.getElementById("roomInput"),
  nameInput: document.getElementById("nameInput"),
  joinBtn: document.getElementById("joinBtn"),
  copyLinkBtn: document.getElementById("copyLinkBtn"),
  playerCountSelect: document.getElementById("playerCountSelect"),
  betSelect: document.getElementById("betSelect"),
  gengSelect: document.getElementById("gengSelect"),
  kheowWanChk: document.getElementById("kheowWanChk"),
  discardPongChk: document.getElementById("discardPongChk"),
  tutorialChk: document.getElementById("tutorialChk"),
  refillBtn: document.getElementById("refillBtn"),
  startBtn: document.getElementById("startBtn"),
  abortVoteBtn: document.getElementById("abortVoteBtn"),
  resetRoomBtn: document.getElementById("resetRoomBtn"),
  rulesBtn: document.getElementById("rulesBtn"),
  rotateBtn: document.getElementById("rotateBtn"),
  fullscreenBtn: document.getElementById("fullscreenBtn"),
  seatsRow: document.getElementById("seatsRow"),
  statusText: document.getElementById("statusText"),
  turnTimerBadge: document.getElementById("turnTimerBadge"),
  deckPileBtn: document.getElementById("deckPileBtn"),
  deckCount: document.getElementById("deckCount"),
  discardSlot: document.getElementById("discardSlot"),
  pickBtn: document.getElementById("pickBtn"),
  drawBtn: document.getElementById("drawBtn"),
  discardConfirmBtn: document.getElementById("discardConfirmBtn"),
  pongBtn: document.getElementById("pongBtn"),
  passPongBtn: document.getElementById("passPongBtn"),
  meldsBox: document.getElementById("meldsBox"),
  logBox: document.getElementById("logBox"),
  tutorialBanner: document.getElementById("tutorialBanner"),
  handHeader: document.getElementById("handHeader"),
  sortHandBtn: document.getElementById("sortHandBtn"),
  handScroll: document.getElementById("handScroll"),
  modalOverlay: document.getElementById("modalOverlay"),
  modalTitle: document.getElementById("modalTitle"),
  modalBody: document.getElementById("modalBody"),
  modalCloseBtn: document.getElementById("modalCloseBtn"),
};

GENG_FACES.forEach((f) => {
  const opt = document.createElement("option");
  opt.value = f;
  opt.textContent = `เก็ง: ${f}`;
  els.gengSelect.appendChild(opt);
});

// Pre-fill room from ?room=... URL query
const urlParams = new URLSearchParams(window.location.search);
if (urlParams.get("room")) {
  els.roomInput.value = urlParams.get("room");
}

let eventSource = null;
let currentState = null;
let lastWinnerKey = null;
let serverClockOffset = 0;
let selectedCardId = null;
let sortMode = 0; // 0: rank, 1: pairs/tongs first, 2: red/aiao first
const SORT_LABELS = ["🔀 เรียง: ตามแต้ม", "🔀 เรียง: จับกลุ่มตอง/คู่", "🔀 เรียง: ไพ่แดง/เอี่ยวก่อน"];
const RED_FACES = new Set(["เอี่ยวพญา", "เอี่ยวนาง", "เก้าแดง"]);

function sortHandCards(cards) {
  const arr = [...cards];
  if (sortMode === 1) {
    const counts = {};
    for (const c of arr) counts[c.face] = (counts[c.face] || 0) + 1;
    arr.sort((a, b) => counts[b.face] - counts[a.face] || a.rank - b.rank || a.face.localeCompare(b.face) || a.id - b.id);
  } else if (sortMode === 2) {
    arr.sort((a, b) => {
      const ra = RED_FACES.has(a.face) ? 0 : 1;
      const rb = RED_FACES.has(b.face) ? 0 : 1;
      return ra - rb || a.rank - b.rank || a.face.localeCompare(b.face) || a.id - b.id;
    });
  } else {
    arr.sort((a, b) => a.rank - b.rank || a.face.localeCompare(b.face) || a.id - b.id);
  }
  return arr;
}

function loadLocalProfile() {
  try {
    return JSON.parse(localStorage.getItem("paipong_web_profile") || "{}");
  } catch {
    return {};
  }
}

function saveLocalProfile(name, chips, score) {
  try {
    localStorage.setItem("paipong_web_profile", JSON.stringify({ name, chips, score }));
  } catch {}
}

const savedProfile = loadLocalProfile();
if (savedProfile.name) {
  els.nameInput.value = savedProfile.name;
}

function showModal(title, body) {
  els.modalTitle.textContent = title;
  els.modalBody.textContent = body;
  els.modalOverlay.classList.remove("hidden");
}

els.modalCloseBtn.onclick = () => els.modalOverlay.classList.add("hidden");

const appShell = document.querySelector(".app-shell");
let layoutMode = "auto"; // auto -> portrait -> landscape

if (els.rotateBtn && appShell) {
  els.rotateBtn.onclick = async () => {
    if (layoutMode === "auto") {
      layoutMode = window.innerWidth <= 700 ? "landscape" : "portrait";
    } else {
      layoutMode = layoutMode === "portrait" ? "landscape" : "portrait";
    }
    appShell.classList.toggle("force-portrait", layoutMode === "portrait");
    appShell.classList.toggle("force-landscape", layoutMode === "landscape");
    els.rotateBtn.textContent = layoutMode === "portrait" ? "🔄 แนวตั้ง" : "🔄 แนวนอน";

    // Also try physical screen orientation lock if in fullscreen on mobile
    if (document.fullscreenElement && screen.orientation && screen.orientation.lock) {
      screen.orientation.lock(layoutMode === "portrait" ? "portrait" : "landscape").catch(() => {});
    }
  };
}

if (els.fullscreenBtn) {
  els.fullscreenBtn.onclick = async () => {
    try {
      if (!document.fullscreenElement) {
        await document.documentElement.requestFullscreen();
        if (screen.orientation && screen.orientation.lock) {
          screen.orientation.lock("landscape").catch(() => {});
        }
      } else {
        await document.exitFullscreen();
      }
    } catch {
      showModal("โหมดเต็มจอ", "เบราว์เซอร์นี้ไม่รองรับการกดเต็มจออัตโนมัติ (สามารถกดเมนู ⋮ → เพิ่มลงหน้าจอหลัก เพื่อเล่นแบบเต็มจอได้ครับ)");
    }
  };
  document.addEventListener("fullscreenchange", () => {
    els.fullscreenBtn.textContent = document.fullscreenElement ? "✕ ออกเต็มจอ" : "⛶ เต็มจอ";
  });
}

els.rulesBtn.onclick = () => {
  showModal(
    "วิธีเล่นไพ่ผ่องไทย (4–7 คน)",
    "1. แจกไพ่: เจ้ามือ 12 ใบ, คนอื่น 11 ใบ (จากสำรับ 120 ใบ / 30 หน้า)\n" +
      "2. จัดชุดไพ่บนมือให้ครบ 4 ชุด (ชุดละ 3 ใบ = 12 ใบ):\n" +
      "   • ตอง = หน้าเดียวกัน 3 ใบ\n" +
      "   • เศียร = แต้มเดียวกัน 3 ใบที่ไม่ซ้ำหน้า (เอี่ยวผสมกันได้)\n" +
      "3. ในตาของคุณ: เลือก 'เก็บไพ่ที่ตี' หรือ 'จั่วไพ่จากกอง' แล้วคลิกตีไพ่ 1 ใบ\n" +
      "4. ผ่อง: เมื่อมีคนจั่วได้ไพ่ตรงกับคู่ในมือ กด 'ผ่อง (ตอง)!' ได้ทันที\n" +
      "5. ชนะ: กินช่อง, กินเขียวหวาน, กินเก็ง, กินสี่ตัว, กินเศียร, กินสี่ตอง, กินสี่ตองมืด, กินล้มเอี่ยว\n" +
      "6. ระบบชิป: ผู้แพ้ทุกคนจ่ายชิปให้ผู้ชนะตาม (เดิมพัน × ตัวคูณศักดิ์ไพ่)"
  );
};

els.copyLinkBtn.onclick = async () => {
  const room = els.roomInput.value.trim() || "room1";
  const shareUrl = `${window.location.origin}/?room=${encodeURIComponent(room)}`;
  try {
    await navigator.clipboard.writeText(shareUrl);
    showModal("คัดลอกลิงก์ชวนเพื่อนแล้ว", `ส่งลิงก์นี้ให้เพื่อนเปิดบนมือถือหรือคอม:\n${shareUrl}`);
  } catch {
    showModal("ลิงก์ชวนเพื่อน", shareUrl);
  }
};

async function sendAction(payload) {
  if (!currentState) return;
  await fetch("/api/action", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      roomId: currentState.roomId,
      playerId: currentState.playerId,
      ...payload,
    }),
  });
}

els.joinBtn.onclick = () => {
  if (eventSource) eventSource.close();
  const room = encodeURIComponent(els.roomInput.value.trim() || "room1");
  const rawName = els.nameInput.value.trim() || "ผู้เล่น";
  const name = encodeURIComponent(rawName);
  const geng = encodeURIComponent(els.gengSelect.value);
  const prof = loadLocalProfile();
  const chipsParam = prof.name === rawName && typeof prof.chips === "number" ? prof.chips : 1000;
  const scoreParam = prof.name === rawName && typeof prof.score === "number" ? prof.score : 0;

  eventSource = new EventSource(
    `/api/events?room=${room}&name=${name}&geng=${geng}&chips=${chipsParam}&score=${scoreParam}`
  );
  eventSource.onmessage = (ev) => {
    currentState = JSON.parse(ev.data);
    if (typeof currentState.serverNow === "number") {
      serverClockOffset = currentState.serverNow - Date.now();
    }
    const me = currentState.seats?.[currentState.yourSeat];
    if (me) {
      saveLocalProfile(rawName, me.chips, me.score);
    }
    renderState();
  };
  eventSource.onerror = () => {
    els.statusText.textContent = "การเชื่อมต่อขาดหาย กำลังเชื่อมต่อใหม่...";
  };
  els.startBtn.disabled = false;
  if (els.resetRoomBtn) els.resetRoomBtn.disabled = false;
  els.joinBtn.textContent = "เปลี่ยนห้อง/ชื่อ";
};

els.startBtn.onclick = () => {
  lastWinnerKey = null;
  sendAction({
    action: "START_ROUND",
    maxPlayers: Number(els.playerCountSelect.value),
    allowKheowWan: els.kheowWanChk.checked,
    allowDiscardPong: els.discardPongChk ? els.discardPongChk.checked : false,
    baseBet: Number(els.betSelect.value),
  });
};

els.gengSelect.onchange = () => sendAction({ action: "SET_GENG", gengFace: els.gengSelect.value });
els.refillBtn.onclick = () => sendAction({ action: "REFILL_CHIPS" });
if (els.abortVoteBtn) {
  els.abortVoteBtn.onclick = () => sendAction({ action: "VOTE_ABORT" });
}
if (els.resetRoomBtn) {
  els.resetRoomBtn.onclick = () => {
    lastWinnerKey = null;
    saveLocalProfile(els.nameInput.value.trim() || "ผู้เล่น", 1000, 0);
    sendAction({ action: "RESET_ROOM" });
  };
}
els.pickBtn.onclick = () => sendAction({ action: "PICK_DISCARD" });
els.drawBtn.onclick = () => sendAction({ action: "DRAW" });
if (els.deckPileBtn) {
  els.deckPileBtn.onclick = () => sendAction({ action: "DRAW" });
}
if (els.discardConfirmBtn) {
  els.discardConfirmBtn.onclick = () => {
    if (selectedCardId !== null) {
      const cid = selectedCardId;
      selectedCardId = null;
      sendAction({ action: "DISCARD", cardId: cid });
    }
  };
}
if (els.sortHandBtn) {
  els.sortHandBtn.onclick = () => {
    sortMode = (sortMode + 1) % SORT_LABELS.length;
    els.sortHandBtn.textContent = SORT_LABELS[sortMode];
    renderState();
  };
}
els.pongBtn.onclick = () => sendAction({ action: "ACCEPT_PONG" });
els.passPongBtn.onclick = () => sendAction({ action: "DECLINE_PONG" });
els.tutorialChk.onchange = () => renderState();

function makeCardButton(card, { clickable = false, isGeng = false, isRecommended = false, isSelected = false } = {}) {
  const btn = document.createElement("button");
  btn.className = "card-btn";
  if (isGeng) btn.classList.add("geng");
  if (isRecommended) btn.classList.add("recommended");
  if (isSelected) btn.classList.add("selected");
  btn.disabled = !clickable;
  btn.title = `${card.face} (${card.family})${isGeng ? " ★ เก็ง" : ""}${isRecommended ? " 💡 แนะนำให้ตี" : ""}`;

  const img = document.createElement("img");
  img.src = `/cards/${encodeURIComponent(card.face)}.png`;
  img.alt = card.face;
  btn.appendChild(img);
  return btn;
}

function renderState() {
  const st = currentState;
  if (!st) return;

  const mySeat = st.yourSeat;
  const phase = st.phase;
  const curTurn = st.currentTurn;
  const seats = st.seats;

  // 1. Seats
  els.seatsRow.innerHTML = "";
  for (const s of seats) {
    const div = document.createElement("div");
    div.className = "seat-card";
    if (s.index === mySeat) div.classList.add("me");
    if (s.index === curTurn && !["LOBBY", "ROUND_OVER"].includes(phase)) div.classList.add("turn");
    const role = s.index === mySeat ? "คุณ" : s.isHuman ? "ออนไลน์" : "🤖 บอท";
    div.innerHTML = `<strong>${s.name}</strong> [${role}]<br/>ไพ่: ${s.handCount} | ผ่อง: ${s.pongMelds.length} | 💰 ${s.chips.toLocaleString()}`;
    els.seatsRow.appendChild(div);
  }

  // 2. Deck & Last Discard (both clickable when it's your TURN_ACTION!)
  const isMyTurn = curTurn === mySeat;
  const pendingPong = st.pendingPongCard;
  const canPickDiscard = isMyTurn && phase === "TURN_ACTION" && Boolean(st.lastDiscard) && !pendingPong;
  const canDrawDeck = isMyTurn && phase === "TURN_ACTION" && !pendingPong;

  els.deckCount.textContent = `${st.deckCount} ใบ`;
  if (els.deckPileBtn) els.deckPileBtn.disabled = !canDrawDeck;

  els.discardSlot.innerHTML = "";
  if (st.lastDiscard) {
    els.discardSlot.className = "";
    const discardBtn = makeCardButton(st.lastDiscard, { clickable: canPickDiscard });
    if (canPickDiscard) {
      discardBtn.title = `คลิกเพื่อเก็บไพ่ [${st.lastDiscard.face}]`;
      discardBtn.onclick = () => sendAction({ action: "PICK_DISCARD" });
    }
    els.discardSlot.appendChild(discardBtn);
  } else {
    els.discardSlot.className = "discard-empty";
    els.discardSlot.innerHTML = "ไพ่ที่ตีล่าสุด<br/>(ว่าง)";
  }

  // 3. My Melds
  const me = seats[mySeat];
  els.meldsBox.innerHTML = "";
  if (!me || me.pongMelds.length === 0) {
    els.meldsBox.textContent = "(ไม่มี)";
  } else {
    for (const m of me.pongMelds) {
      const pill = document.createElement("span");
      pill.className = "meld-pill";
      pill.textContent = m.map((c) => c.face).join(" | ");
      els.meldsBox.appendChild(pill);
    }
  }

  // 4. My Hand & Tutorial Hint
  const canDiscard = curTurn === mySeat && ["DEALER_DISCARD", "MUST_DISCARD"].includes(phase) && !pendingPong;
  if (!canDiscard || !st.myHand.some((c) => c.id === selectedCardId)) {
    selectedCardId = null;
  }
  const tutorialOn = els.tutorialChk.checked;
  const recId = tutorialOn && canDiscard && st.aiDiscardHint ? st.aiDiscardHint.id : null;
  const sortedHand = sortHandCards(st.myHand);

  els.handScroll.innerHTML = "";
  for (const c of sortedHand) {
    const isSel = c.id === selectedCardId;
    const btn = makeCardButton(c, {
      clickable: canDiscard,
      isGeng: me && c.face === me.gengFace,
      isRecommended: c.id === recId,
      isSelected: isSel,
    });
    if (canDiscard) {
      btn.onclick = () => {
        if (selectedCardId === c.id) {
          // Tap selected card a 2nd time -> confirm discard
          selectedCardId = null;
          sendAction({ action: "DISCARD", cardId: c.id });
        } else {
          selectedCardId = c.id;
          renderState();
        }
      };
    }
    els.handScroll.appendChild(btn);
  }

  if (els.discardConfirmBtn) {
    els.discardConfirmBtn.classList.toggle("hidden", !canDiscard);
    els.discardConfirmBtn.disabled = selectedCardId === null;
    const selCard = sortedHand.find((c) => c.id === selectedCardId);
    els.discardConfirmBtn.textContent = selCard ? `🗑️ ตีไพ่ [${selCard.face}]` : "🗑️ กดเลือกไพ่ที่จะตี";
  }

  els.handHeader.textContent = me
    ? `ไพ่บนมือของคุณ (${st.myHand.length} ใบ | เก็ง: ${me.gengFace || "-"} | 💰 ${me.chips.toLocaleString()} ชิป | คะแนน: ${me.score}):`
    : "ไพ่บนมือของคุณ:";

  // 5. Buttons & Status
  els.pickBtn.disabled = !canPickDiscard;
  els.drawBtn.disabled = !canDrawDeck;
  if (els.abortVoteBtn) {
    const canAbort = !["LOBBY", "ROUND_OVER"].includes(phase) && !st.myAbortVoted;
    els.abortVoteBtn.disabled = !canAbort;
    els.abortVoteBtn.textContent = st.abortVotes > 0 ? `🗳️ ล้มรอบ (${st.abortVotes}/${st.abortNeeded})` : "🗳️ ล้มรอบ";
  }
  els.pongBtn.classList.toggle("hidden", !pendingPong);
  els.passPongBtn.classList.toggle("hidden", !pendingPong);

  if (pendingPong) {
    els.statusText.textContent = `มีไพ่ [${pendingPong.face}] จั่วขึ้นมา! ต้องการ 'ผ่อง (ตอง)' หรือไม่?`;
  } else if (phase === "LOBBY") {
    const onlineCnt = seats.filter((s) => s.isHuman).length;
    els.statusText.textContent = `ห้อง ${st.roomId}: ออนไลน์ ${onlineCnt} คน + บอท ${seats.length - onlineCnt} ตัว — กด 'เริ่มเกมใหม่' ได้เลย`;
  } else if (phase === "ROUND_OVER") {
    if (st.winner) {
      els.statusText.textContent = `🎉 จบรอบ! ${st.winner.playerName} ชนะด้วย ${st.winner.winName}`;
      const key = `${st.winner.playerIndex}:${st.winner.winName}:${st.winner.chips}`;
      if (lastWinnerKey !== key) {
        lastWinnerKey = key;
        const meldsTxt = st.winner.melds.map((m) => "• " + m.map((c) => c.face).join(" - ")).join("\n");
        showModal(
          "จบรอบ - มีผู้ชนะ!",
          `ผู้ชนะ: ${st.winner.playerName}\nรูปแบบ: ${st.winner.winName}\nไพ่ที่กิน: ${st.winner.winningCard.face}\n💰 ชิปคงเหลือ: ${st.winner.chips.toLocaleString()}\n\nชุดไพ่:\n${meldsTxt}`
        );
      }
    } else {
      els.statusText.textContent = "จบรอบ! ไพ่หมดกอง (เสมอ)";
    }
  } else if (isMyTurn) {
    els.statusText.textContent = canDiscard
      ? "ตาของคุณ — คลิกเลือกไพ่ 1 ใบเพื่อ 'ตี' ทิ้ง"
      : "ตาของคุณ — เลือก 'เก็บไพ่ที่ตี' หรือ 'จั่วไพ่จากกอง'";
  } else {
    els.statusText.textContent = `กำลังรอ ${seats[curTurn]?.name || "ผู้เล่นอื่น"} เล่น...`;
  }

  // 6. Tutorial banner
  if (!tutorialOn) {
    els.tutorialBanner.classList.add("hidden");
  } else {
    els.tutorialBanner.classList.remove("hidden");
    if (pendingPong) {
      els.tutorialBanner.textContent = `💡 สอนเล่น: กด 'ผ่อง (ตอง)!' เพื่อรวม [${pendingPong.face}] เป็นตอง 3 ใบทันที`;
    } else if (canDiscard && st.aiDiscardHint) {
      els.tutorialBanner.textContent = `💡 สอนเล่น: แนะนำให้คลิกตีไพ่กรอบฟ้า [${st.aiDiscardHint.face}] ทิ้ง`;
    } else if (isMyTurn && phase === "TURN_ACTION") {
      els.tutorialBanner.textContent = st.aiShouldPick && st.lastDiscard
        ? `💡 สอนเล่น: แนะนำให้กด 'เก็บไพ่ที่ตี' เพราะ [${st.lastDiscard.face}] ช่วยเข้าชุดได้!`
        : "💡 สอนเล่น: แนะนำให้กด 'จั่วไพ่จากกอง'";
    } else if (phase === "LOBBY") {
      els.tutorialBanner.textContent = "💡 สอนเล่น: กด '🔗 ชวนเพื่อน' เพื่อส่งลิงก์ให้เพื่อน หรือกด 'เริ่มเกมใหม่' เล่นกับบอทได้เลย";
    } else {
      els.tutorialBanner.textContent = "💡 สอนเล่น: สังเกตไพ่ที่ผู้เล่นอื่นตี/จั่ว เพื่อรอจังหวะ 'ผ่อง' หรือ 'กิน'";
    }
  }

  // 7. Logs
  els.logBox.innerHTML = st.logs.map((l) => `<div>${l}</div>`).join("");
  els.logBox.scrollTop = els.logBox.scrollHeight;
  updateTurnTimerBadge();
}

function updateTurnTimerBadge() {
  if (!els.turnTimerBadge) return;
  if (!currentState || !currentState.turnDeadline || ["LOBBY", "ROUND_OVER"].includes(currentState.phase)) {
    els.turnTimerBadge.classList.add("hidden");
    return;
  }
  const leftSec = Math.max(0, Math.ceil((currentState.turnDeadline - (Date.now() + serverClockOffset)) / 1000));
  els.turnTimerBadge.classList.remove("hidden");
  els.turnTimerBadge.textContent = `⏱️ ${leftSec}s`;
  els.turnTimerBadge.classList.toggle("urgent", leftSec <= 5);
}

setInterval(updateTurnTimerBadge, 250);
