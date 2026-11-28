/**
 * Paipong (ไพ่ผ่องไทย) Game Engine in JavaScript (Node.js)
 * Implements the full 120-card Thai Paipong rules, 4-7 players,
 * เก็ง, ผ่อง, all WinRank tiers, and chip settlement.
 */

const CARD_DEFINITIONS = [
  // เอี่ยวใหญ่ (3)
  [1, "เอี่ยวใหญ่", "เอี่ยวพญา", "#B71C1C"],
  [1, "เอี่ยวใหญ่", "เอี่ยวนาง", "#C62828"],
  [1, "เอี่ยวใหญ่", "เอี่ยวหนู", "#D32F2F"],
  // เอี่ยวเล็ก (3)
  [1, "เอี่ยวเล็ก", "เอี่ยวเกือก", "#AD1457"],
  [1, "เอี่ยวเล็ก", "เอี่ยวยาว", "#C2185B"],
  [1, "เอี่ยวเล็ก", "เอี่ยวชี", "#D81B60"],
  // สอง (3)
  [2, "สอง", "สองคณฑ์", "#1565C0"],
  [2, "สอง", "สองตาโต", "#1976D2"],
  [2, "สอง", "สององคต", "#1E88E5"],
  // สาม (3)
  [3, "สาม", "สามคณฑ์", "#00695C"],
  [3, "สาม", "สามตาโต", "#00796B"],
  [3, "สาม", "สามนก", "#00897B"],
  // สี่ (3)
  [4, "สี่", "สี่คณฑ์", "#2E7D32"],
  [4, "สี่", "สี่มะเขือ", "#388E3C"],
  [4, "สี่", "สี่นม", "#43A047"],
  // ห้า (3)
  [5, "ห้า", "ห้าคณฑ์", "#EF6C00"],
  [5, "ห้า", "ห้านก", "#F57C00"],
  [5, "ห้า", "ห้าแตงโม", "#FB8C00"],
  // หก (3)
  [6, "หก", "หกคณฑ์", "#4E342E"],
  [6, "หก", "หกตาโต", "#5D4037"],
  [6, "หก", "หกละเอียด", "#6D4C41"],
  // เจ็ด (3)
  [7, "เจ็ด", "เจ็ดคณฑ์", "#4527A0"],
  [7, "เจ็ด", "เจ็ดพัด", "#512DA8"],
  [7, "เจ็ด", "เจ็ดนก", "#5E35B1"],
  // แปด (3)
  [8, "แปด", "แปดคณฑ์", "#283593"],
  [8, "แปด", "แปดตาโต", "#303F9F"],
  [8, "แปด", "แปดละเอียด", "#3949AB"],
  // เก้า (3)
  [9, "เก้า", "เก้าคณฑ์", "#6A1B9A"],
  [9, "เก้า", "เก้าจัน", "#7B1FA2"],
  [9, "เก้า", "เก้าแดง", "#8E24AA"],
];

const GENG_ELIGIBLE_FACES = CARD_DEFINITIONS.filter((d) => d[0] !== 1).map((d) => d[2]);

const WIN_RANK = {
  KIN_CHONG: 10,
  KIN_THOK_CHONG: 15,
  KIN_KHEOW_WAN: 20,
  KIN_THOK_KHEOW_WAN: 25,
  KIN_GENG: 30,
  KIN_THOK_GENG: 35,
  KIN_SI_TUA: 40,
  KIN_SIAN: 50,
  KIN_THOK_SIAN: 55,
  KIN_SI_TONG: 60,
  KIN_THOK_SI_TONG: 65,
  KIN_THOK_SI_TUA: 70,
  KIN_KHEOW_WAN_GENG: 75,
  KIN_SI_TUA_GENG: 80,
  KIN_SIAN_GENG: 85,
  KIN_SI_TONG_GENG: 90,
  KIN_SI_TONG_MUED: 100,
  KIN_SI_TONG_MUED_GENG: 110,
  KIN_LOM_AIAO: 120,
};

const PAYOUT_MULTIPLIERS = {
  [WIN_RANK.KIN_CHONG]: 1,
  [WIN_RANK.KIN_THOK_CHONG]: 2,
  [WIN_RANK.KIN_KHEOW_WAN]: 2,
  [WIN_RANK.KIN_THOK_KHEOW_WAN]: 3,
  [WIN_RANK.KIN_GENG]: 3,
  [WIN_RANK.KIN_THOK_GENG]: 4,
  [WIN_RANK.KIN_SI_TUA]: 3,
  [WIN_RANK.KIN_SIAN]: 4,
  [WIN_RANK.KIN_THOK_SIAN]: 5,
  [WIN_RANK.KIN_SI_TONG]: 4,
  [WIN_RANK.KIN_THOK_SI_TONG]: 5,
  [WIN_RANK.KIN_THOK_SI_TUA]: 5,
  [WIN_RANK.KIN_KHEOW_WAN_GENG]: 6,
  [WIN_RANK.KIN_SI_TUA_GENG]: 6,
  [WIN_RANK.KIN_SIAN_GENG]: 6,
  [WIN_RANK.KIN_SI_TONG_GENG]: 6,
  [WIN_RANK.KIN_SI_TONG_MUED]: 8,
  [WIN_RANK.KIN_SI_TONG_MUED_GENG]: 10,
  [WIN_RANK.KIN_LOM_AIAO]: 12,
};

function createDeck(shuffle = true) {
  const deck = [];
  let id = 0;
  for (let copy = 0; copy < 4; copy++) {
    for (const [rank, family, face, color] of CARD_DEFINITIONS) {
      deck.push({ id: id++, rank, family, face, color });
    }
  }
  if (shuffle) {
    for (let i = deck.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [deck[i], deck[j]] = [deck[j], deck[i]];
    }
  }
  return deck;
}

function isTong(cards) {
  return cards.length === 3 && cards[0].face === cards[1].face && cards[1].face === cards[2].face;
}

function isSian(cards) {
  if (cards.length !== 3) return false;
  if (!(cards[0].rank === cards[1].rank && cards[1].rank === cards[2].rank)) return false;
  return new Set(cards.map((c) => c.face)).size === 3;
}

function getMeldType(cards) {
  if (isTong(cards)) return "tong";
  if (isSian(cards)) return "sian";
  return null;
}

function sortCards(cards) {
  return [...cards].sort((a, b) => a.rank - b.rank || a.face.localeCompare(b.face) || a.id - b.id);
}

function partitionIntoMelds(cards) {
  if (cards.length === 0) return [[]];
  if (cards.length % 3 !== 0) return [];
  const sorted = sortCards(cards);
  const first = sorted[0];
  const rest = sorted.slice(1);
  const results = [];

  const sameRankIdx = [];
  rest.forEach((c, idx) => {
    if (c.rank === first.rank) sameRankIdx.push(idx);
  });

  const seenPairs = new Set();
  for (let a = 0; a < sameRankIdx.length; a++) {
    for (let b = a + 1; b < sameRankIdx.length; b++) {
      const i = sameRankIdx[a];
      const j = sameRankIdx[b];
      const ca = rest[i];
      const cb = rest[j];
      const key = `${ca.face}|${cb.face}`;
      if (seenPairs.has(key)) continue;
      const meld = [first, ca, cb];
      const mType = getMeldType(meld);
      if (!mType) continue;
      seenPairs.add(key);
      const rem = rest.filter((_, k) => k !== i && k !== j);
      for (const sub of partitionIntoMelds(rem)) {
        results.push([{ type: mType, cards: meld }, ...sub]);
      }
    }
  }
  return results;
}

function evaluateWin(hand, pongMelds, drawnCard, isSelfDraw, gengFace = null, allowKheowWan = true) {
  const flatPongs = pongMelds.flat();
  const total = [...hand, ...flatPongs, drawnCard];
  if (total.length !== 12) return null;

  const isGeng = gengFace !== null && drawnCard.face === gengFace;
  const hasPong = pongMelds.length > 0;
  const candidates = [];

  // 1. กินล้มเอี่ยว
  if (total.every((c) => c.rank === 1)) {
    candidates.push({
      rank: WIN_RANK.KIN_LOM_AIAO,
      name: "กินล้มเอี่ยว",
      isSelfDraw,
      isGeng,
      winningCard: drawnCard,
      melds: [...pongMelds, [...hand, drawnCard]],
    });
  }

  // 2. กินสี่ตัว
  const hpd = [...hand, drawnCard];
  const sameFace = hpd.filter((c) => c.face === drawnCard.face);
  if (sameFace.length === 4) {
    const otherSameRank = hpd.filter((c) => c.rank === drawnCard.rank && c.face !== drawnCard.face);
    let foundSiTua = false;
    for (let a = 0; a < otherSameRank.length && !foundSiTua; a++) {
      for (let b = a + 1; b < otherSameRank.length && !foundSiTua; b++) {
        const ca = otherSameRank[a];
        const cb = otherSameRank[b];
        const usedIds = new Set([...sameFace.map((c) => c.id), ca.id, cb.id]);
        const rem = hpd.filter((c) => !usedIds.has(c.id));
        const parts = partitionIntoMelds(rem);
        if (parts.length > 0) {
          let r = WIN_RANK.KIN_SI_TUA;
          let n = "กินสี่ตัว";
          if (isSelfDraw && isGeng) {
            r = WIN_RANK.KIN_SI_TUA_GENG;
            n = "กินถกสี่ตัวเก็ง";
          } else if (isSelfDraw) {
            r = WIN_RANK.KIN_THOK_SI_TUA;
            n = "กินถกสี่ตัว (กินล้ม)";
          }
          candidates.push({
            rank: r,
            name: n,
            isSelfDraw,
            isGeng,
            winningCard: drawnCard,
            melds: [...pongMelds, ...parts[0].map((m) => m.cards), [...sameFace, ca, cb]],
          });
          foundSiTua = true;
        }
      }
    }
  }

  // 3. 4-meld partitions
  const handParts = partitionIntoMelds(hpd);
  for (const part of handParts) {
    const allMelds = [...pongMelds.map((m) => ({ type: "tong", cards: m })), ...part];
    if (allMelds.length !== 4) continue;
    const tongCount = allMelds.filter((m) => m.type === "tong").length;
    const sianCount = allMelds.filter((m) => m.type === "sian").length;
    const meldCards = allMelds.map((m) => m.cards);

    let drawnMeldType = null;
    for (const m of part) {
      if (m.cards.some((c) => c.id === drawnCard.id)) {
        drawnMeldType = m.type;
        break;
      }
    }

    if (tongCount === 4) {
      let r, n;
      if (!hasPong) {
        r = isGeng ? WIN_RANK.KIN_SI_TONG_MUED_GENG : WIN_RANK.KIN_SI_TONG_MUED;
        n = isGeng
          ? isSelfDraw ? "กินถกสี่ตองมืดเก็ง" : "กินสี่ตองมืดเก็ง"
          : isSelfDraw ? "กินถกสี่ตองมืด" : "กินสี่ตองมืด";
      } else {
        if (isGeng) {
          r = WIN_RANK.KIN_SI_TONG_GENG;
          n = isSelfDraw ? "กินถกสี่ตองเก็ง" : "กินสี่ตองเก็ง";
        } else if (isSelfDraw) {
          r = WIN_RANK.KIN_THOK_SI_TONG;
          n = "กินถกสี่ตอง";
        } else {
          r = WIN_RANK.KIN_SI_TONG;
          n = "กินสี่ตอง";
        }
      }
      candidates.push({ rank: r, name: n, isSelfDraw, isGeng, winningCard: drawnCard, melds: meldCards });
    } else if (sianCount === 4) {
      let r, n;
      if (isGeng) {
        r = WIN_RANK.KIN_SIAN_GENG;
        n = isSelfDraw ? "กินถกเศียรเก็ง" : "กินเศียรเก็ง";
      } else if (isSelfDraw) {
        r = WIN_RANK.KIN_THOK_SIAN;
        n = "กินถกเศียร";
      } else {
        r = WIN_RANK.KIN_SIAN;
        n = "กินเศียร";
      }
      candidates.push({ rank: r, name: n, isSelfDraw, isGeng, winningCard: drawnCard, melds: meldCards });
    } else {
      const isKW =
        allowKheowWan &&
        ((sianCount === 3 && tongCount === 1 && drawnMeldType === "tong") ||
          (tongCount === 3 && sianCount === 1 && drawnMeldType === "sian"));
      if (isKW) {
        let r, n;
        if (isGeng) {
          r = WIN_RANK.KIN_KHEOW_WAN_GENG;
          n = isSelfDraw ? "กินถกเขียวหวานเก็ง" : "กินเขียวหวานเก็ง";
        } else if (isSelfDraw) {
          r = WIN_RANK.KIN_THOK_KHEOW_WAN;
          n = "กินถกเขียวหวาน";
        } else {
          r = WIN_RANK.KIN_KHEOW_WAN;
          n = "กินเขียวหวาน";
        }
        candidates.push({ rank: r, name: n, isSelfDraw, isGeng, winningCard: drawnCard, melds: meldCards });
      } else if (tongCount >= 1) {
        let r, n;
        if (isGeng) {
          r = isSelfDraw ? WIN_RANK.KIN_THOK_GENG : WIN_RANK.KIN_GENG;
          n = isSelfDraw ? "กินถกเก็ง" : "กินเก็ง";
        } else if (isSelfDraw) {
          r = WIN_RANK.KIN_THOK_CHONG;
          n = "กินถกช่อง";
        } else {
          r = WIN_RANK.KIN_CHONG;
          n = `กินช่อง (${tongCount} ตอง)`;
        }
        candidates.push({ rank: r, name: n, isSelfDraw, isGeng, winningCard: drawnCard, melds: meldCards });
      }
    }
  }

  if (candidates.length === 0) return null;
  return candidates.reduce((best, cur) => (cur.rank > best.rank ? cur : best));
}

function analyzeHandSummary(hand, pongMelds) {
  let tongs = pongMelds.length;
  let sians = 0;
  const usedIds = new Set();

  const faceGroups = {};
  for (const c of hand) {
    (faceGroups[c.face] ||= []).push(c);
  }
  for (const grp of Object.values(faceGroups)) {
    if (grp.length >= 3) {
      tongs++;
      grp.slice(0, 3).forEach((c) => usedIds.add(c.id));
    }
  }

  const rem1 = hand.filter((c) => !usedIds.has(c.id));
  const rankGroups = {};
  for (const c of rem1) {
    (rankGroups[c.rank] ||= []).push(c);
  }
  for (const grp of Object.values(rankGroups)) {
    const seen = new Map();
    for (const c of grp) {
      if (!seen.has(c.face)) seen.set(c.face, c);
    }
    if (seen.size >= 3) {
      sians++;
      [...seen.values()].slice(0, 3).forEach((c) => usedIds.add(c.id));
    }
  }

  const rem2 = hand.filter((c) => !usedIds.has(c.id));
  const remFaces = {};
  for (const c of rem2) {
    remFaces[c.face] = (remFaces[c.face] || 0) + 1;
  }
  const pairs = Object.values(remFaces).filter((cnt) => cnt >= 2).length;
  return { tongs, sians, pairs };
}

class PaipongGame {
  constructor(numPlayers = 6, allowKheowWan = true, baseBet = 10, allowDiscardPong = false) {
    if (![4, 5, 6, 7].includes(numPlayers)) {
      throw new Error("Paipong supports 4 to 7 players.");
    }
    this.numPlayers = numPlayers;
    this.allowKheowWan = allowKheowWan;
    this.baseBet = baseBet;
    this.allowDiscardPong = allowDiscardPong;
    this.players = Array.from({ length: numPlayers }, (_, i) => ({
      index: i,
      name: i === 0 ? "ผู้เล่น 1 (เจ้ามือ)" : `ผู้เล่น ${i + 1}`,
      isHuman: false,
      hand: [],
      pongMelds: [],
      gengFace: GENG_ELIGIBLE_FACES[0],
      score: 0,
      chips: 1000,
    }));
    this.deck = [];
    this.lastDiscard = null;
    this.currentTurn = 0;
    this.phase = "LOBBY";
    this.winner = null;
    this.logs = [];
  }

  log(msg) {
    this.logs.push(msg);
    if (this.logs.length > 60) this.logs.shift();
  }

  startRound() {
    this.deck = createDeck(true);
    this.lastDiscard = null;
    this.winner = null;
    this.logs = [];

    for (const p of this.players) {
      p.hand = [];
      p.pongMelds = [];
    }

    for (let r = 0; r < 6; r++) {
      for (const p of this.players) {
        p.hand.push(this.deck.shift());
      }
    }
    for (const p of this.players) {
      const cnt = p.index === 0 ? 6 : 5;
      for (let r = 0; r < cnt; r++) {
        p.hand.push(this.deck.shift());
      }
      p.hand = sortCards(p.hand);
      if (!p.isHuman) {
        const nonAiao = p.hand.filter((c) => c.rank !== 1).map((c) => c.face);
        p.gengFace = nonAiao.length
          ? nonAiao[Math.floor(Math.random() * nonAiao.length)]
          : GENG_ELIGIBLE_FACES[Math.floor(Math.random() * GENG_ELIGIBLE_FACES.length)];
      }
    }

    this.currentTurn = 0;
    this.phase = "DEALER_DISCARD";
    this.log(`แจกไพ่ครบ ${this.numPlayers} คนแล้ว (เจ้ามือ 12 ใบ, คนอื่น 11 ใบ) เหลือกองจั่ว ${this.deck.length} ใบ`);

    const dealer = this.players[0];
    const testCard = dealer.hand[dealer.hand.length - 1];
    const res = evaluateWin(dealer.hand.slice(0, -1), dealer.pongMelds, testCard, true, dealer.gengFace, this.allowKheowWan);
    if (res) {
      this.finishWin(dealer, res, testCard);
    }
  }

  settleChips(winner, winRes) {
    const mult = PAYOUT_MULTIPLIERS[winRes.rank] || 1;
    const due = this.baseBet * mult;
    let totalWon = 0;
    for (const p of this.players) {
      if (p.index === winner.index) continue;
      const paid = Math.min(p.chips, due);
      p.chips -= paid;
      totalWon += paid;
    }
    winner.chips += totalWon;
    return { totalWon, mult };
  }

  finishWin(winPlayer, winRes, winCard) {
    this.winner = { player: winPlayer, result: winRes };
    this.phase = "ROUND_OVER";
    winPlayer.score += winRes.rank;
    const { totalWon, mult } = this.settleChips(winPlayer, winRes);
    this.log(`🎉 ${winPlayer.name} ชนะ! ${winRes.name} (ไพ่ [${winCard.face}]) +${winRes.rank} แต้ม | 💰 +${totalWon} ชิป (x${mult})`);
  }

  discardCard(playerIndex, cardId) {
    if (!["DEALER_DISCARD", "MUST_DISCARD"].includes(this.phase)) {
      throw new Error(`Cannot discard in phase ${this.phase}`);
    }
    if (playerIndex !== this.currentTurn) throw new Error("Not your turn");
    const p = this.players[playerIndex];
    const card = p.hand.find((c) => c.id === cardId);
    if (!card) throw new Error("Card not in hand");
    p.hand = sortCards(p.hand.filter((c) => c.id !== cardId));
    this.lastDiscard = card;
    this.log(`${p.name} ตีไพ่ [${card.face}]`);
    this.currentTurn = (playerIndex + 1) % this.numPlayers;
    this.phase = "TURN_ACTION";
  }

  pickDiscard(playerIndex) {
    if (this.phase !== "TURN_ACTION" || !this.lastDiscard) throw new Error("No discard to pick");
    if (playerIndex !== this.currentTurn) throw new Error("Not your turn");
    const card = this.lastDiscard;
    this.lastDiscard = null;
    const p = this.players[playerIndex];
    p.hand = sortCards([...p.hand, card]);
    this.phase = "MUST_DISCARD";
    this.log(`${p.name} เก็บไพ่ [${card.face}]`);
    return card;
  }

  checkAllWinnersOnDraw(drawnCard, drawerIndex) {
    const winners = [];
    for (let offset = 0; offset < this.numPlayers; offset++) {
      const idx = (drawerIndex + offset) % this.numPlayers;
      const p = this.players[idx];
      const res = evaluateWin(p.hand, p.pongMelds, drawnCard, idx === drawerIndex, p.gengFace, this.allowKheowWan);
      if (res) winners.push({ offset, player: p, result: res });
    }
    if (winners.length === 0) return null;
    winners.sort((a, b) => b.result.rank - a.result.rank || a.offset - b.offset);
    return winners[0];
  }

  canPong(player, card) {
    return player.hand.filter((c) => c.face === card.face).length >= 2;
  }

  findDiscardPongPlayer(discardedCard, discarderIndex) {
    if (!this.allowDiscardPong || !discardedCard) return null;
    for (let offset = 1; offset < this.numPlayers; offset++) {
      const idx = (discarderIndex + offset) % this.numPlayers;
      if (this.canPong(this.players[idx], discardedCard)) {
        return idx;
      }
    }
    return null;
  }

  drawFromDeck(playerIndex) {
    if (this.phase !== "TURN_ACTION") throw new Error(`Cannot draw in phase ${this.phase}`);
    if (playerIndex !== this.currentTurn) throw new Error("Not your turn");
    if (this.deck.length === 0) {
      this.phase = "ROUND_OVER";
      this.log("ไพ่หมดกอง! เสมอกันในรอบนี้");
      return { event: "DECK_EMPTY", card: null };
    }

    const drawnCard = this.deck.shift();
    const drawer = this.players[playerIndex];
    this.log(`${drawer.name} จั่วไพ่จากกองได้ [${drawnCard.face}] (เหลือ ${this.deck.length} ใบ)`);

    const win = this.checkAllWinnersOnDraw(drawnCard, playerIndex);
    if (win) {
      this.finishWin(win.player, win.result, drawnCard);
      return { event: "WIN", card: drawnCard, winner: win.player, result: win.result };
    }

    for (let offset = 0; offset < this.numPlayers; offset++) {
      const idx = (playerIndex + offset) % this.numPlayers;
      if (this.canPong(this.players[idx], drawnCard)) {
        return { event: "CAN_PONG", card: drawnCard, pongPlayerIndex: idx };
      }
    }

    drawer.hand = sortCards([...drawer.hand, drawnCard]);
    this.phase = "MUST_DISCARD";
    return { event: "DRAWN", card: drawnCard };
  }

  executePong(pongPlayerIndex, drawnCard) {
    const p = this.players[pongPlayerIndex];
    const matching = p.hand.filter((c) => c.face === drawnCard.face).slice(0, 2);
    const usedIds = new Set(matching.map((c) => c.id));
    p.hand = sortCards(p.hand.filter((c) => !usedIds.has(c.id)));
    p.pongMelds.push([...matching, drawnCard]);
    this.currentTurn = pongPlayerIndex;
    this.phase = "MUST_DISCARD";
    this.log(`🔥 ${p.name} ผ่อง [${drawnCard.face}] เป็นตอง!`);
  }

  declinePong(drawerIndex, drawnCard) {
    const drawer = this.players[drawerIndex];
    drawer.hand = sortCards([...drawer.hand, drawnCard]);
    this.currentTurn = drawerIndex;
    this.phase = "MUST_DISCARD";
  }

  chooseAiDiscard(player) {
    const faceCounts = {};
    const rankCounts = {};
    for (const c of player.hand) {
      faceCounts[c.face] = (faceCounts[c.face] || 0) + 1;
      rankCounts[c.rank] = (rankCounts[c.rank] || 0) + 1;
    }
    const scoreOf = (c) => {
      const fc = faceCounts[c.face];
      const rc = rankCounts[c.rank];
      const geng = c.face === player.gengFace ? 1 : 0;
      const aiao = c.rank === 1 ? 1 : 0;
      return [fc * 3 + rc + geng * 2 + aiao, fc, -c.rank];
    };
    return player.hand.reduce((worst, cur) => {
      const sw = scoreOf(worst);
      const sc = scoreOf(cur);
      for (let i = 0; i < 3; i++) {
        if (sc[i] !== sw[i]) return sc[i] < sw[i] ? cur : worst;
      }
      return worst;
    });
  }

  shouldAiPickDiscard(player, card) {
    const sameFace = player.hand.filter((c) => c.face === card.face).length;
    if (sameFace >= 2) return true;
    if (card.face === player.gengFace && sameFace >= 1) return true;
    const sameRankFaces = new Set(player.hand.filter((c) => c.rank === card.rank && c.face !== card.face).map((c) => c.face));
    return sameRankFaces.size >= 2;
  }
}

module.exports = {
  CARD_DEFINITIONS,
  GENG_ELIGIBLE_FACES,
  WIN_RANK,
  PAYOUT_MULTIPLIERS,
  PaipongGame,
  createDeck,
  evaluateWin,
  analyzeHandSummary,
};
