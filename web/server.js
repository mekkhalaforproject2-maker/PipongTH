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
    this.baseBet = 10;
    this.clients = new Map(); // playerId -> { id, name, seat, gengFace, res }
    this.seats = new Map();   // seatIndex -> playerId
    this.game = null;
    this.pendingPongCard = null;
    this.pendingPongPlayer = null;
    this.pendingDrawerIndex = null;
  }

  assignSeat(client) {
    for (let i = 0; i < this.maxPlayers; i++) {
      if (!this.seats.has(i)) {
        this.seats.set(i, client.id);
        client.seat = i;
        return i;
      }
    }
    return null;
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
    if ([10, 20, 50, 100].includes(opts.baseBet)) this.baseBet = opts.baseBet;

    const oldScores = this.game && this.game.players.length === this.maxPlayers
      ? this.game.players.map((p) => p.score)
      : null;
    const oldChips = this.game && this.game.players.length === this.maxPlayers
      ? this.game.players.map((p) => p.chips)
      : null;

    this.game = new PaipongGame(this.maxPlayers, this.allowKheowWan, this.baseBet);
    if (oldScores && oldChips) {
      this.game.players.forEach((p, idx) => {
        p.score = oldScores[idx];
        p.chips = oldChips[idx];
      });
    }

    this.pendingPongCard = null;
    this.pendingPongPlayer = null;
    this.pendingDrawerIndex = null;
    this.syncNames();
    this.game.startRound();

    for (const [seat, pid] of this.seats.entries()) {
      const c = this.clients.get(pid);
      if (c && seat < this.game.players.length && GENG_ELIGIBLE_FACES.includes(c.gengFace)) {
        this.game.players[seat].gengFace = c.gengFace;
      }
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
      baseBet: this.baseBet,
      phase: this.game ? this.game.phase : "LOBBY",
      currentTurn: this.game ? this.game.currentTurn : 0,
      deckCount: this.game ? this.game.deck.length : 120,
      lastDiscard: this.game ? this.game.lastDiscard : null,
      myHand,
      seats: seatsInfo,
      pendingPongCard: this.pendingPongPlayer === seatIdx ? this.pendingPongCard : null,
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

  // Bot loop every 650ms across all active rooms
  const botTimer = setInterval(() => {
    for (const room of rooms.values()) {
      if (!room.game || room.game.phase === "ROUND_OVER") continue;
      if (room.pendingPongCard !== null) continue;
      const idx = room.game.currentTurn;
      if (room.seats.has(idx)) continue; // Human's turn

      const bot = room.game.players[idx];
      if (["DEALER_DISCARD", "MUST_DISCARD"].includes(room.game.phase)) {
        const c = room.game.chooseAiDiscard(bot);
        room.game.discardCard(idx, c.id);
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
            } else {
              room.game.executePong(res.pongPlayerIndex, res.card);
            }
          }
        }
      }
      room.broadcast();
    }
  }, 650);

  const server = http.createServer((req, res) => {
    const urlObj = new URL(req.url, `http://${req.headers.host || "localhost"}`);
    const pathname = decodeURIComponent(urlObj.pathname);

    // 1. SSE Event Stream: /api/events?room=...&name=...&geng=...
    if (req.method === "GET" && pathname === "/api/events") {
      const room = getRoom(urlObj.searchParams.get("room"));
      const name = (urlObj.searchParams.get("name") || "ผู้เล่น").trim().slice(0, 20) || "ผู้เล่น";
      const gengFace = urlObj.searchParams.get("geng") || GENG_ELIGIBLE_FACES[0];
      const playerId = crypto.randomUUID();

      const client = { id: playerId, name, seat: null, gengFace, res };
      const seat = room.assignSeat(client);
      if (seat === null) {
        res.writeHead(409, { "Content-Type": "application/json; charset=utf-8" });
        res.end(JSON.stringify({ error: "ห้องเต็มแล้ว" }));
        return;
      }
      room.clients.set(playerId, client);
      room.syncNames();
      if (room.game) {
        room.game.log(`🌐 ${name} เข้าร่วมโต๊ะ (ที่นั่ง ${seat + 1})`);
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
          room.seats.delete(client.seat);
          if (room.pendingPongPlayer === client.seat && room.pendingPongCard) {
            const card = room.pendingPongCard;
            const drawer = room.pendingDrawerIndex;
            room.pendingPongCard = null;
            room.pendingPongPlayer = null;
            room.pendingDrawerIndex = null;
            if (room.game && drawer !== null) room.game.declinePong(drawer, card);
          }
          room.syncNames();
          if (room.game) room.game.log(`🔌 ${client.name} ออกจากห้อง (บอทเล่นแทนที่นั่ง ${client.seat + 1})`);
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
              baseBet: Number(msg.baseBet),
            });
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
              const card = room.pendingPongCard;
              room.pendingPongCard = null;
              room.pendingPongPlayer = null;
              room.pendingDrawerIndex = null;
              room.game.executePong(seat, card);
            } else if (action === "DECLINE_PONG" && room.pendingPongPlayer === seat && room.pendingPongCard) {
              const card = room.pendingPongCard;
              const drawer = room.pendingDrawerIndex;
              room.pendingPongCard = null;
              room.pendingPongPlayer = null;
              room.pendingDrawerIndex = null;
              if (drawer !== null) room.game.declinePong(drawer, card);
            } else if (action === "DISCARD") {
              room.game.discardCard(seat, Number(msg.cardId));
            } else if (action === "PICK_DISCARD") {
              room.game.pickDiscard(seat);
            } else if (action === "DRAW") {
              const dr = room.game.drawFromDeck(seat);
              if (dr.event === "CAN_PONG") {
                if (room.seats.has(dr.pongPlayerIndex)) {
                  room.pendingPongCard = dr.card;
                  room.pendingPongPlayer = dr.pongPlayerIndex;
                  room.pendingDrawerIndex = seat;
                } else {
                  room.game.executePong(dr.pongPlayerIndex, dr.card);
                }
              }
            }
          }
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
      res.writeHead(200, { "Content-Type": MIME_TYPES[ext] || "application/octet-stream" });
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
