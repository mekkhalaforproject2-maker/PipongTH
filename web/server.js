/**
 * Zero-dependency Node.js HTTP + SSE Web Server for Thai Paipong Online
 * - Serves 16:9 mobile-landscape web app (web/public/)
 * - Serves crisp card images from ../paipong_cards/
 * - Supports multiple rooms (?room=xxx), 1..7 online humans + AI bots
 */

const crypto = require("crypto");
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const { URL } = require("url");

const { GENG_ELIGIBLE_FACES, PaipongGame } = require("./paipongEngine");

const PUBLIC_DIR = path.join(__dirname, "public");
const CARDS_DIR = path.join(__dirname, "..", "paipong_cards");
const TURN_TIMEOUT_MS = 180000;
const PONG_TIMEOUT_MS = 45000;
const RECONNECT_GRACE_MS = 45000;
const BOT_MIN_DELAY_MS = 5000;
const BOT_MAX_DELAY_MS = 9000;

function randomBotDelayMs() {
  return BOT_MIN_DELAY_MS + Math.floor(Math.random() * (BOT_MAX_DELAY_MS - BOT_MIN_DELAY_MS + 1));
}

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".json": "application/json; charset=utf-8",
};

class Room {
  constructor(id, maxPlayers = 6) {
    this.id = id;
    this.maxPlayers = maxPlayers;
    this.allowKheowWan = true;
    this.allowDiscardPong = false;
    this.baseBet = 10;
    this.clients = new Map(); // playerId -> { id, name, seat, gengFace, res }
    this.seats = new Map();   // seatIndex -> playerId
    this.game = null;
    this.pendingPongCard = null;
    this.pendingPongPlayer = null;
    this.pendingDrawerIndex = null;
    this.pendingPongSource = null; // "DRAW" or "DISCARD"
    this.turnDeadline = null;
    this.botNextActionAt = null;
    this.abortVotes = new Set();        // set of seatIndex voting to abort round
    this.disconnectedSeats = new Map(); // name -> { seat, timer }
  }

  refreshTurnDeadline() {
    if (!this.game || this.game.phase === "ROUND_OVER" || this.game.phase === "LOBBY") {
      this.turnDeadline = null;
      this.botNextActionAt = null;
      return;
    }
    if (this.pendingPongCard !== null && this.pendingPongPlayer !== null) {
      this.turnDeadline = this.seats.has(this.pendingPongPlayer) ? Date.now() + PONG_TIMEOUT_MS : null;
      this.botNextActionAt = null;
      return;
    }
    if (this.seats.has(this.game.currentTurn)) {
      this.turnDeadline = Date.now() + TURN_TIMEOUT_MS;
      this.botNextActionAt = null;
    } else {
      this.turnDeadline = null;
      this.botNextActionAt = Date.now() + randomBotDelayMs();
    }
  }

  assignSeat(client) {
    // 1. Reclaim disconnected seat if same name reconnects within grace period
    const held = this.disconnectedSeats.get(client.name);
    if (held !== undefined) {
      clearTimeout(held.timer);
      this.disconnectedSeats.delete(client.name);
      this.seats.set(held.seat, client.id);
      client.seat = held.seat;
      client.reclaimed = true;
      return held.seat;
    }
    // 2. Otherwise assign first open bot seat
    for (let i = 0; i < this.maxPlayers; i++) {
      if (!this.seats.has(i) && !this.isSeatHeld(i)) {
        this.seats.set(i, client.id);
        client.seat = i;
        return i;
      }
    }
    return null;
  }

  isSeatHeld(seatIdx) {
    for (const h of this.disconnectedSeats.values()) {
      if (h.seat === seatIdx) return true;
    }
    return false;
  }

  syncNames() {
    if (!this.game) return;
    for (let i = 0; i < this.game.players.length; i++) {
      const pid = this.seats.get(i);
      const client = pid ? this.clients.get(pid) : null;
      const tag = i === 0 ? " (เจ้ามือ)" : "";
      if (client) {
        this.game.players[i].isHuman = true;
        this.game.players[i].name = `${client.name}${tag}`;
        if (typeof client.initialChips === "number") {
          this.game.players[i].chips = client.initialChips;
          client.initialChips = null;
        }
        if (typeof client.initialScore === "number") {
          this.game.players[i].score = client.initialScore;
          client.initialScore = null;
        }
      } else {
        this.game.players[i].isHuman = false;
        this.game.players[i].name = `บอท ${i + 1}${tag}`;
      }
    }
  }

  startRound(opts = {}) {
    if ([4, 5, 6, 7].includes(opts.maxPlayers)) {
      this.maxPlayers = opts.maxPlayers;
      for (const [seat, pid] of [...this.seats.entries()]) {
        if (seat >= this.maxPlayers) {
          const c = this.clients.get(pid);
          if (c) c.seat = null;
          this.seats.delete(seat);
        }
      }
    }
    if (typeof opts.allowKheowWan === "boolean") this.allowKheowWan = opts.allowKheowWan;
    if (typeof opts.allowDiscardPong === "boolean") this.allowDiscardPong = opts.allowDiscardPong;
    if ([10, 20, 50, 100].includes(opts.baseBet)) this.baseBet = opts.baseBet;

    const oldScores = this.game && this.game.players.length === this.maxPlayers
      ? this.game.players.map((p) => p.score)
      : null;
    const oldChips = this.game && this.game.players.length === this.maxPlayers
      ? this.game.players.map((p) => p.chips)
      : null;

    this.game = new PaipongGame(this.maxPlayers, this.allowKheowWan, this.baseBet, this.allowDiscardPong);
    if (oldScores && oldChips) {
      this.game.players.forEach((p, idx) => {
        p.score = oldScores[idx];
        p.chips = oldChips[idx];
      });
    }

    this.pendingPongCard = null;
    this.pendingPongPlayer = null;
    this.pendingDrawerIndex = null;
    this.pendingPongSource = null;
    this.abortVotes.clear();
    this.syncNames();
    this.game.startRound();

    for (const [seat, pid] of this.seats.entries()) {
      const c = this.clients.get(pid);
      if (c && seat < this.game.players.length && GENG_ELIGIBLE_FACES.includes(c.gengFace)) {
        this.game.players[seat].gengFace = c.gengFace;
      }
    }
    this.refreshTurnDeadline();
  }

  resetRoom() {
    this.game = null;
    this.pendingPongCard = null;
    this.pendingPongPlayer = null;
    this.pendingDrawerIndex = null;
    this.turnDeadline = null;
    this.abortVotes.clear();
    for (const h of this.disconnectedSeats.values()) clearTimeout(h.timer);
    this.disconnectedSeats.clear();
    for (const c of this.clients.values()) {
      c.initialChips = 1000;
      c.initialScore = 0;
    }
  }

  abortRound() {
    if (!this.game || ["LOBBY", "ROUND_OVER"].includes(this.game.phase)) return;
    this.game.phase = "ROUND_OVER";
    this.game.winner = null;
    this.pendingPongCard = null;
    this.pendingPongPlayer = null;
    this.pendingDrawerIndex = null;
    this.turnDeadline = null;
    this.abortVotes.clear();
    this.game.log("🚫 ยุติรอบกลางคัน (เสมอ) — ชิปและคะแนนคงเดิม กด 'เริ่มเกมใหม่' เพื่อแจกไพ่ต่อ");
  }

  handleDiscardWithOptionalPong(discarderIndex, cardId) {
    this.game.discardCard(discarderIndex, cardId);
    const discarded = this.game.lastDiscard;
    const pongIdx = this.game.findDiscardPongPlayer(discarded, discarderIndex);
    if (pongIdx !== null) {
      if (this.seats.has(pongIdx)) {
        this.pendingPongCard = discarded;
        this.pendingPongPlayer = pongIdx;
        this.pendingDrawerIndex = null;
        this.pendingPongSource = "DISCARD";
      } else {
        this.game.lastDiscard = null;
        this.game.executePong(pongIdx, discarded);
      }
    }
  }

  resolveAcceptPong(seat) {
    const card = this.pendingPongCard;
    const src = this.pendingPongSource;
    this.pendingPongCard = null;
    this.pendingPongPlayer = null;
    this.pendingDrawerIndex = null;
    this.pendingPongSource = null;
    if (src === "DISCARD") {
      this.game.lastDiscard = null;
    }
    this.game.executePong(seat, card);
  }

  resolveDeclinePong() {
    const card = this.pendingPongCard;
    const drawer = this.pendingDrawerIndex;
    const src = this.pendingPongSource;
    this.pendingPongCard = null;
    this.pendingPongPlayer = null;
    this.pendingDrawerIndex = null;
    this.pendingPongSource = null;
    if (src !== "DISCARD" && drawer !== null) {
      this.game.declinePong(drawer, card);
    }
  }

  buildStateForClient(client) {
    const seatIdx = client.seat;
    const seatsInfo = [];
    for (let i = 0; i < this.maxPlayers; i++) {
      const pid = this.seats.get(i);
      const occupant = pid ? this.clients.get(pid) : null;
      if (this.game) {
        const p = this.game.players[i];
        seatsInfo.push({
          index: i,
          name: p.name,
          isHuman: Boolean(occupant),
          handCount: p.hand.length,
          pongMelds: p.pongMelds,
          gengFace: p.gengFace,
          score: p.score,
          chips: p.chips,
        });
      } else {
        const tag = i === 0 ? " (เจ้ามือ)" : "";
        seatsInfo.push({
          index: i,
          name: occupant ? `${occupant.name}${tag}` : `บอท ${i + 1}${tag}`,
          isHuman: Boolean(occupant),
          handCount: 0,
          pongMelds: [],
          gengFace: occupant ? occupant.gengFace : null,
          score: 0,
          chips: 1000,
        });
      }
    }

    const myHand = this.game && seatIdx !== null && seatIdx < this.game.players.length
      ? this.game.players[seatIdx].hand
      : [];

    let aiDiscardHint = null;
    let aiShouldPick = false;
    if (this.game && seatIdx !== null && this.game.currentTurn === seatIdx) {
      const me = this.game.players[seatIdx];
      if (["DEALER_DISCARD", "MUST_DISCARD"].includes(this.game.phase) && me.hand.length > 0 && !this.pendingPongCard) {
        aiDiscardHint = this.game.chooseAiDiscard(me);
      } else if (this.game.phase === "TURN_ACTION" && this.game.lastDiscard) {
        aiShouldPick = this.game.shouldAiPickDiscard(me, this.game.lastDiscard);
      }
    }

    return {
      type: "STATE",
      roomId: this.id,
      playerId: client.id,
      yourSeat: seatIdx,
      maxPlayers: this.maxPlayers,
      allowKheowWan: this.allowKheowWan,
      allowDiscardPong: this.allowDiscardPong,
      baseBet: this.baseBet,
      phase: this.game ? this.game.phase : "LOBBY",
      currentTurn: this.game ? this.game.currentTurn : 0,
      deckCount: this.game ? this.game.deck.length : 120,
      lastDiscard: this.game ? this.game.lastDiscard : null,
      myHand,
      seats: seatsInfo,
      pendingPongCard: this.pendingPongPlayer === seatIdx ? this.pendingPongCard : null,
      turnDeadline: this.turnDeadline,
      serverNow: Date.now(),
      abortVotes: this.abortVotes.size,
      abortNeeded: Math.floor(this.seats.size / 2) + 1,
      myAbortVoted: this.abortVotes.has(seatIdx),
      aiDiscardHint,
      aiShouldPick,
      winner: this.game && this.game.winner
        ? {
            playerIndex: this.game.winner.player.index,
            playerName: this.game.winner.player.name,
            winName: this.game.winner.result.name,
            rank: this.game.winner.result.rank,
            winningCard: this.game.winner.result.winningCard,
            melds: this.game.winner.result.melds,
            chips: this.game.winner.player.chips,
          }
        : null,
      logs: this.game
        ? this.game.logs
        : [`ห้อง ${this.id}: ออนไลน์ ${this.seats.size} คน + บอท ${this.maxPlayers - this.seats.size} ตัว — กด 'เริ่มเกมใหม่' ได้เลย`],
    };
  }

  broadcast() {
    for (const client of this.clients.values()) {
      if (!client.res || client.res.writableEnded) continue;
      const data = JSON.stringify(this.buildStateForClient(client));
      client.res.write(`data: ${data}\n\n`);
    }
  }
}

function createWebServer() {
  const rooms = new Map();
  const getRoom = (roomId) => {
    const clean = (roomId || "room1").replace(/[^a-zA-Z0-9_-]/g, "").slice(0, 24) || "room1";
    if (!rooms.has(clean)) rooms.set(clean, new Room(clean, 6));
    return rooms.get(clean);
  };

  // Bot & Turn-Timeout loop every 500ms across all active rooms
  const botTimer = setInterval(() => {
    for (const room of rooms.values()) {
      if (!room.game || room.game.phase === "ROUND_OVER") continue;

      // 1. Check human turn/pong timeout
      if (room.turnDeadline && Date.now() >= room.turnDeadline) {
        if (room.pendingPongCard !== null && room.pendingPongPlayer !== null) {
          const pName = room.game.players[room.pendingPongPlayer]?.name || "ผู้เล่น";
          room.resolveDeclinePong();
          room.game.log(`⏱️ หมดเวลาผ่อง! ${pName} ผ่านอัตโนมัติ`);
          room.refreshTurnDeadline();
          room.broadcast();
          continue;
        }
        const idx = room.game.currentTurn;
        if (room.seats.has(idx)) {
          const hp = room.game.players[idx];
          if (["DEALER_DISCARD", "MUST_DISCARD"].includes(room.game.phase)) {
            const c = room.game.chooseAiDiscard(hp);
            room.game.log(`⏱️ หมดเวลา! ระบบตีไพ่ [${c.face}] ให้ ${hp.name} อัตโนมัติ`);
            room.handleDiscardWithOptionalPong(idx, c.id);
          } else if (room.game.phase === "TURN_ACTION") {
            room.game.log(`⏱️ หมดเวลา! ระบบจั่วไพ่ให้ ${hp.name} อัตโนมัติ`);
            const res = room.game.drawFromDeck(idx);
            if (res.event === "CAN_PONG") {
              if (room.seats.has(res.pongPlayerIndex)) {
                room.pendingPongCard = res.card;
                room.pendingPongPlayer = res.pongPlayerIndex;
                room.pendingDrawerIndex = idx;
                room.pendingPongSource = "DRAW";
              } else {
                room.game.executePong(res.pongPlayerIndex, res.card);
              }
            }
          }
          room.refreshTurnDeadline();
          room.broadcast();
          continue;
        }
      }

      if (room.pendingPongCard !== null) continue;
      const idx = room.game.currentTurn;
      if (room.seats.has(idx)) continue; // Human's turn
      if (!room.botNextActionAt) {
        room.botNextActionAt = Date.now() + randomBotDelayMs();
        continue;
      }
      if (Date.now() < room.botNextActionAt) continue;

      const bot = room.game.players[idx];
      if (["DEALER_DISCARD", "MUST_DISCARD"].includes(room.game.phase)) {
        const c = room.game.chooseAiDiscard(bot);
        room.handleDiscardWithOptionalPong(idx, c.id);
      } else if (room.game.phase === "TURN_ACTION") {
        if (room.game.lastDiscard && room.game.shouldAiPickDiscard(bot, room.game.lastDiscard)) {
          room.game.pickDiscard(idx);
        } else {
          const res = room.game.drawFromDeck(idx);
          if (res.event === "CAN_PONG") {
            if (room.seats.has(res.pongPlayerIndex)) {
              room.pendingPongCard = res.card;
              room.pendingPongPlayer = res.pongPlayerIndex;
              room.pendingDrawerIndex = idx;
              room.pendingPongSource = "DRAW";
            } else {
              room.game.executePong(res.pongPlayerIndex, res.card);
            }
          }
        }
      }
      room.refreshTurnDeadline();
      room.broadcast();
    }
  }, 500);

  const server = http.createServer((req, res) => {
    const urlObj = new URL(req.url, `http://${req.headers.host || "localhost"}`);
    const pathname = decodeURIComponent(urlObj.pathname);

    // 1. SSE Event Stream: /api/events?room=...&name=...&geng=...
    if (req.method === "GET" && pathname === "/api/events") {
      const room = getRoom(urlObj.searchParams.get("room"));
      const name = (urlObj.searchParams.get("name") || "ผู้เล่น").trim().slice(0, 20) || "ผู้เล่น";
      const gengFace = urlObj.searchParams.get("geng") || GENG_ELIGIBLE_FACES[0];
      const rawChips = Number(urlObj.searchParams.get("chips"));
      const rawScore = Number(urlObj.searchParams.get("score"));
      const initialChips = Number.isFinite(rawChips) ? Math.max(0, Math.min(1000000, Math.floor(rawChips))) : 1000;
      const initialScore = Number.isFinite(rawScore) ? Math.max(0, Math.floor(rawScore)) : 0;
      const playerId = crypto.randomUUID();

      const client = { id: playerId, name, seat: null, gengFace, initialChips, initialScore, res };
      const seat = room.assignSeat(client);
      if (seat === null) {
        res.writeHead(409, { "Content-Type": "application/json; charset=utf-8" });
        res.end(JSON.stringify({ error: "ห้องเต็มแล้ว" }));
        return;
      }
      room.clients.set(playerId, client);
      room.syncNames();
      if (room.game) {
        room.game.log(
          client.reclaimed
            ? `🔄 ${name} กลับเข้าสู่โต๊ะแล้ว (ที่นั่ง ${seat + 1})`
            : `🌐 ${name} เข้าร่วมโต๊ะ (ที่นั่ง ${seat + 1})`
        );
      }

      res.writeHead(200, {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache",
        Connection: "keep-alive",
      });
      room.broadcast();

      req.on("close", () => {
        room.clients.delete(playerId);
        if (client.seat !== null && room.seats.get(client.seat) === playerId) {
          const leftSeat = client.seat;
          room.seats.delete(leftSeat);
          room.abortVotes.delete(leftSeat);
          if (room.pendingPongPlayer === leftSeat && room.pendingPongCard) {
            const card = room.pendingPongCard;
            const drawer = room.pendingDrawerIndex;
            room.pendingPongCard = null;
            room.pendingPongPlayer = null;
            room.pendingDrawerIndex = null;
            if (room.game && drawer !== null) room.game.declinePong(drawer, card);
          }

          if (room.game && !["LOBBY", "ROUND_OVER"].includes(room.game.phase)) {
            room.game.log(`⏳ ${client.name} หลุดการเชื่อมต่อ (รอ 45 วินาทีก่อนให้บอทเล่นแทน)`);
            const timer = setTimeout(() => {
              room.disconnectedSeats.delete(client.name);
              room.syncNames();
              if (room.game) room.game.log(`🤖 หมดเวลารอ ${client.name} — บอทเข้าเล่นแทนที่นั่ง ${leftSeat + 1}`);
              room.refreshTurnDeadline();
              room.broadcast();
            }, RECONNECT_GRACE_MS);
            room.disconnectedSeats.set(client.name, { seat: leftSeat, timer });
          } else {
            room.syncNames();
            if (room.game) room.game.log(`🔌 ${client.name} ออกจากห้อง`);
          }
          room.broadcast();
        }
      });
      return;
    }

    // 2. Player Actions: POST /api/action
    if (req.method === "POST" && pathname === "/api/action") {
      let body = "";
      req.on("data", (chunk) => {
        body += chunk;
        if (body.length > 1e5) req.destroy();
      });
      req.on("end", () => {
        try {
          const msg = JSON.parse(body || "{}");
          const room = getRoom(msg.roomId);
          const client = room.clients.get(msg.playerId);
          if (!client) {
            res.writeHead(404, { "Content-Type": "application/json" });
            res.end(JSON.stringify({ error: "Player not found" }));
            return;
          }

          const action = msg.action;
          if (action === "START_ROUND") {
            room.startRound({
              maxPlayers: Number(msg.maxPlayers),
              allowKheowWan: Boolean(msg.allowKheowWan),
              allowDiscardPong: Boolean(msg.allowDiscardPong),
              baseBet: Number(msg.baseBet),
            });
          } else if (action === "RESET_ROOM") {
            room.resetRoom();
          } else if (action === "VOTE_ABORT" && room.game && client.seat !== null) {
            if (!["LOBBY", "ROUND_OVER"].includes(room.game.phase)) {
              room.abortVotes.add(client.seat);
              const needed = Math.floor(room.seats.size / 2) + 1;
              if (room.abortVotes.size >= needed) {
                room.abortRound();
              } else {
                room.game.log(`🗳️ ${client.name} เสนอล้มรอบ (${room.abortVotes.size}/${needed} เสียง)`);
              }
            }
          } else if (action === "SET_GENG") {
            if (GENG_ELIGIBLE_FACES.includes(msg.gengFace)) {
              client.gengFace = msg.gengFace;
              if (room.game && client.seat !== null) {
                room.game.players[client.seat].gengFace = msg.gengFace;
              }
            }
          } else if (action === "REFILL_CHIPS" && room.game && client.seat !== null) {
            room.game.players[client.seat].chips += 1000;
            room.game.log(`💰 ${client.name} เติมชิป +1,000`);
          } else if (room.game && client.seat !== null) {
            const seat = client.seat;
            if (action === "ACCEPT_PONG" && room.pendingPongPlayer === seat && room.pendingPongCard) {
              room.resolveAcceptPong(seat);
            } else if (action === "DECLINE_PONG" && room.pendingPongPlayer === seat && room.pendingPongCard) {
              room.resolveDeclinePong();
            } else if (action === "DISCARD") {
              room.handleDiscardWithOptionalPong(seat, Number(msg.cardId));
            } else if (action === "PICK_DISCARD") {
              room.game.pickDiscard(seat);
            } else if (action === "DRAW") {
              const dr = room.game.drawFromDeck(seat);
              if (dr.event === "CAN_PONG") {
                if (room.seats.has(dr.pongPlayerIndex)) {
                  room.pendingPongCard = dr.card;
                  room.pendingPongPlayer = dr.pongPlayerIndex;
                  room.pendingDrawerIndex = seat;
                  room.pendingPongSource = "DRAW";
                } else {
                  room.game.executePong(dr.pongPlayerIndex, dr.card);
                }
              }
            }
          }
          room.refreshTurnDeadline();
          room.broadcast();
          res.writeHead(200, { "Content-Type": "application/json" });
          res.end(JSON.stringify({ ok: true }));
        } catch (err) {
          res.writeHead(400, { "Content-Type": "application/json; charset=utf-8" });
          res.end(JSON.stringify({ error: err.message }));
        }
      });
      return;
    }

    // 3. Card Images: /cards/<face>.png
    if (req.method === "GET" && pathname.startsWith("/cards/")) {
      const fileName = path.basename(pathname);
      const fullPath = path.join(CARDS_DIR, fileName);
      if (fs.existsSync(fullPath)) {
        res.writeHead(200, { "Content-Type": "image/png", "Cache-Control": "public, max-age=86400" });
        fs.createReadStream(fullPath).pipe(res);
        return;
      }
    }

    // 4. Static Web Files
    let relPath = pathname === "/" ? "index.html" : pathname.replace(/^\/+/, "");
    const filePath = path.join(PUBLIC_DIR, relPath);
    if (filePath.startsWith(PUBLIC_DIR) && fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
      const ext = path.extname(filePath);
      const cacheHeader = [".html", ".css", ".js"].includes(ext)
        ? "no-store, must-revalidate"
        : "public, max-age=3600";
      res.writeHead(200, {
        "Content-Type": MIME_TYPES[ext] || "application/octet-stream",
        "Cache-Control": cacheHeader,
      });
      fs.createReadStream(filePath).pipe(res);
      return;
    }

    res.writeHead(404);
    res.end("Not Found");
  });

  server.on("close", () => clearInterval(botTimer));
  return server;
}

if (require.main === module) {
  const port = Number(process.env.PORT || 3000);
  const server = createWebServer();
  server.listen(port, "0.0.0.0", () => {
    const nets = os.networkInterfaces();
    const ips = [];
    for (const list of Object.values(nets)) {
      for (const item of list || []) {
        if (item.family === "IPv4" && !item.internal) ips.push(item.address);
      }
    }
    console.log(`\n🃏 ไพ่ผ่องไทย Web Server พร้อมเล่นแล้ว!`);
    console.log(`   ในเครื่องนี้ : http://localhost:${port}`);
    for (const ip of ips) {
      console.log(`   แชร์ให้เพื่อน (Wi-Fi เดียวกัน): http://${ip}:${port}`);
    }
    console.log("");
  });
}

module.exports = { createWebServer };
