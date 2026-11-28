const assert = require("assert");
const http = require("http");
const {
  CARD_DEFINITIONS,
  WIN_RANK,
  PaipongGame,
  createDeck,
  evaluateWin,
} = require("./paipongEngine");
const { createWebServer } = require("./server");

let nextId = 5000;
function makeCards(...faces) {
  const map = new Map(CARD_DEFINITIONS.map((d) => [d[2], d]));
  return faces.map((face) => {
    const [rank, family, f, color] = map.get(face);
    return { id: nextId++, rank, family, face: f, color };
  });
}

function testEngine() {
  const deck = createDeck(false);
  assert.strictEqual(deck.length, 120);

  const game = new PaipongGame(4, true, 10);
  game.startRound();
  assert.strictEqual(game.players[0].hand.length, 12);
  assert.strictEqual(game.players[1].hand.length, 11);

  const hand = makeCards(
    "สี่คณฑ์", "สี่มะเขือ", "สี่นม",
    "สองคณฑ์", "สองคณฑ์", "สองคณฑ์",
    "เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวเกือก",
    "เอี่ยวพญา", "เอี่ยวพญา"
  );
  const drawn = makeCards("เอี่ยวพญา")[0];
  const res = evaluateWin(hand, [], drawn, false);
  assert.ok(res);
  assert.strictEqual(res.rank, WIN_RANK.KIN_CHONG);

  const game2 = new PaipongGame(4, true, 10, true);
  const { totalWon } = game2.settleChips(game2.players[0], res);
  assert.strictEqual(totalWon, 30);
  assert.strictEqual(game2.players[0].chips, 1030);
  assert.strictEqual(game2.players.reduce((s, p) => s + p.chips, 0), 4000);

  // Test optional discard-pong rule
  game2.players[2].hand = makeCards("สี่นม", "สี่นม");
  assert.strictEqual(game2.findDiscardPongPlayer(makeCards("สี่นม")[0], 0), 2);
  console.log("✔ JS Engine tests passed");
}

function openSSE(url) {
  return new Promise((resolve, reject) => {
    const req = http.get(url, (res) => {
      let buf = "";
      const queue = [];
      const listeners = [];
      res.on("data", (chunk) => {
        buf += chunk.toString("utf8");
        while (buf.includes("\n\n")) {
          const idx = buf.indexOf("\n\n");
          const block = buf.slice(0, idx);
          buf = buf.slice(idx + 2);
          for (const line of block.split("\n")) {
            if (line.startsWith("data: ")) {
              const data = JSON.parse(line.slice(6));
              if (listeners.length) listeners.shift()(data);
              else queue.push(data);
            }
          }
        }
      });
      resolve({
        nextState: () =>
          queue.length ? Promise.resolve(queue.shift()) : new Promise((r) => listeners.push(r)),
        close: () => req.destroy(),
      });
    });
    req.on("error", reject);
  });
}

function postJson(url, body) {
  return new Promise((resolve, reject) => {
    const payload = Buffer.from(JSON.stringify(body), "utf8");
    const req = http.request(
      url,
      { method: "POST", headers: { "Content-Type": "application/json", "Content-Length": payload.length } },
      (res) => {
        let data = "";
        res.on("data", (c) => (data += c));
        res.on("end", () => resolve({ status: res.statusCode, body: JSON.parse(data) }));
      }
    );
    req.on("error", reject);
    req.write(payload);
    req.end();
  });
}

async function testServer() {
  const srv = createWebServer();
  await new Promise((r) => srv.listen(0, "127.0.0.1", r));
  const port = srv.address().port;
  const base = `http://127.0.0.1:${port}`;

  const c1 = await openSSE(`${base}/api/events?room=testroom&name=Alice`);
  const s1 = await c1.nextState();
  assert.strictEqual(s1.yourSeat, 0);
  assert.strictEqual(s1.phase, "LOBBY");

  const c2 = await openSSE(`${base}/api/events?room=testroom&name=Bob`);
  const s2 = await c2.nextState();
  assert.strictEqual(s2.yourSeat, 1);
  assert.strictEqual(s2.seats.filter((s) => s.isHuman).length, 2);

  // Start round
  const postRes = await postJson(`${base}/api/action`, {
    roomId: "testroom",
    playerId: s1.playerId,
    action: "START_ROUND",
    maxPlayers: 4,
    allowKheowWan: true,
    baseBet: 10,
  });
  assert.strictEqual(postRes.status, 200);

  let d2 = await c2.nextState();
  while (d2.phase === "LOBBY") d2 = await c2.nextState();
  if (d2.phase !== "ROUND_OVER") {
    assert.strictEqual(d2.myHand.length, 11);
  }

  // Verify card image endpoint
  const imgStatus = await new Promise((resolve) => {
    http.get(`${base}/cards/${encodeURIComponent("เอี่ยวพญา.png")}`, (res) => {
      res.resume();
      resolve(res.statusCode);
    });
  });
  assert.strictEqual(imgStatus, 200);

  // Test VOTE_ABORT (both Alice and Bob vote -> round aborts cleanly as draw)
  if (d2.phase !== "ROUND_OVER") {
    await postJson(`${base}/api/action`, { roomId: "testroom", playerId: s1.playerId, action: "VOTE_ABORT" });
    await postJson(`${base}/api/action`, { roomId: "testroom", playerId: s2.playerId, action: "VOTE_ABORT" });
    let aborted = await c1.nextState();
    while (aborted.phase !== "ROUND_OVER") aborted = await c1.nextState();
    assert.strictEqual(aborted.winner, null);
  }

  // Test RESET_ROOM
  const resetRes = await postJson(`${base}/api/action`, {
    roomId: "testroom",
    playerId: s1.playerId,
    action: "RESET_ROOM",
  });
  assert.strictEqual(resetRes.status, 200);
  let r1 = await c1.nextState();
  while (r1.phase !== "LOBBY") r1 = await c1.nextState();
  assert.strictEqual(r1.phase, "LOBBY");

  c1.close();
  c2.close();
  srv.closeAllConnections();
  await new Promise((r) => srv.close(r));
  console.log("✔ Web Server SSE + Room + Card Image tests passed");
}

(async () => {
  testEngine();
  await testServer();
})();
