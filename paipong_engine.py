"""
Paipong (ไพ่ผ่องไทย) Game Engine
Implements the traditional Thai Paipong rules based on คู่มือเล่น-ไพ่ผ่องไทย-2024.pdf:
- 120-card deck (2 ขอน x 60 cards = 30 distinct faces x 4 copies each)
- 6 or 7 players (Dealer gets 12 cards, others get 11 cards)
- Turn flow: Discard (ตี), Pick up (เก็บ), Draw from deck (จั่ว), Pong (ผ่อง)
- Special prediction card (เก็ง)
- Full winning hand evaluation & ranking (ศักดิ์) + turn-order tie-breaking (เหนือมือ)
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import IntEnum
import random
from typing import List, Optional, Tuple, Dict


@dataclass(frozen=True)
class Card:
    """Represents a single Thai Paipong card."""
    id: int          # Unique card ID (0..119)
    rank: int        # 1..9 (1 = เอี่ยว)
    family: str      # e.g., 'เอี่ยวใหญ่', 'เอี่ยวเล็ก', 'สอง', ..., 'เก้า'
    face: str        # e.g., 'เอี่ยวพญา', 'สี่นม', 'ห้าคณฑ์'
    color: str       # Visual accent color for UI

    @property
    def is_aiao(self) -> bool:
        return self.rank == 1

    def __str__(self) -> str:
        return self.face


# 30 distinct faces in 1 ขอน (2 copies per ขอน = 60 cards; 2 ขอน = 120 cards total)
CARD_DEFINITIONS: List[Tuple[int, str, str, str]] = [
    # เอี่ยวใหญ่ (3 faces)
    (1, "เอี่ยวใหญ่", "เอี่ยวพญา", "#B71C1C"),
    (1, "เอี่ยวใหญ่", "เอี่ยวนาง", "#C62828"),
    (1, "เอี่ยวใหญ่", "เอี่ยวหนู", "#D32F2F"),
    # เอี่ยวเล็ก (3 faces)
    (1, "เอี่ยวเล็ก", "เอี่ยวเกือก", "#AD1457"),
    (1, "เอี่ยวเล็ก", "เอี่ยวยาว", "#C2185B"),
    (1, "เอี่ยวเล็ก", "เอี่ยวชี", "#D81B60"),
    # สอง (3 faces)
    (2, "สอง", "สองคณฑ์", "#1565C0"),
    (2, "สอง", "สองตาโต", "#1976D2"),
    (2, "สอง", "สององคต", "#1E88E5"),
    # สาม (3 faces)
    (3, "สาม", "สามคณฑ์", "#00695C"),
    (3, "สาม", "สามตาโต", "#00796B"),
    (3, "สาม", "สามนก", "#00897B"),
    # สี่ (3 faces)
    (4, "สี่", "สี่คณฑ์", "#2E7D32"),
    (4, "สี่", "สี่มะเขือ", "#388E3C"),
    (4, "สี่", "สี่นม", "#43A047"),
    # ห้า (3 faces)
    (5, "ห้า", "ห้าคณฑ์", "#EF6C00"),
    (5, "ห้า", "ห้านก", "#F57C00"),
    (5, "ห้า", "ห้าแตงโม", "#FB8C00"),
    # หก (3 faces)
    (6, "หก", "หกคณฑ์", "#4E342E"),
    (6, "หก", "หกตาโต", "#5D4037"),
    (6, "หก", "หกละเอียด", "#6D4C41"),
    # เจ็ด (3 faces)
    (7, "เจ็ด", "เจ็ดคณฑ์", "#4527A0"),
    (7, "เจ็ด", "เจ็ดพัด", "#512DA8"),
    (7, "เจ็ด", "เจ็ดนก", "#5E35B1"),
    # แปด (3 faces)
    (8, "แปด", "แปดคณฑ์", "#283593"),
    (8, "แปด", "แปดตาโต", "#303F9F"),
    (8, "แปด", "แปดละเอียด", "#3949AB"),
    # เก้า (3 faces)
    (9, "เก้า", "เก้าคณฑ์", "#6A1B9A"),
    (9, "เก้า", "เก้าจัน", "#7B1FA2"),
    (9, "เก้า", "เก้าแดง", "#8E24AA"),
]

FACE_TO_DEF: Dict[str, Tuple[int, str, str, str]] = {
    face: (rank, family, face, color)
    for rank, family, face, color in CARD_DEFINITIONS
}

GENG_ELIGIBLE_FACES: List[str] = [
    face for rank, _, face, _ in CARD_DEFINITIONS if rank != 1
]


def create_deck(shuffle: bool = True) -> List[Card]:
    """Creates a full 120-card Thai Paipong deck (4 copies of each of the 30 faces)."""
    deck: List[Card] = []
    cid = 0
    for _ in range(4):
        for rank, family, face, color in CARD_DEFINITIONS:
            deck.append(Card(id=cid, rank=rank, family=family, face=face, color=color))
            cid += 1
    if shuffle:
        random.shuffle(deck)
    return deck


class WinRank(IntEnum):
    """Winning hand ranks ordered by ศักดิ์ (priority/payout tier)."""
    KIN_CHONG = 10               # กินช่อง
    KIN_THOK_CHONG = 15          # กินถกช่อง
    KIN_KHEOW_WAN = 20           # กินเขียวหวาน
    KIN_THOK_KHEOW_WAN = 25      # กินถกเขียวหวาน
    KIN_GENG = 30                # กินเก็ง
    KIN_THOK_GENG = 35           # กินถกเก็ง
    KIN_SI_TUA = 40              # กินสี่ตัว
    KIN_SIAN = 50                # กินเศียร
    KIN_THOK_SIAN = 55           # กินถกเศียร
    KIN_SI_TONG = 60             # กินสี่ตอง
    KIN_THOK_SI_TONG = 65        # กินถกสี่ตอง
    KIN_THOK_SI_TUA = 70         # กินถกสี่ตัว (กินล้ม)
    KIN_KHEOW_WAN_GENG = 75      # กินเขียวหวานเก็ง
    KIN_SI_TUA_GENG = 80         # กินถกสี่ตัวเก็ง
    KIN_SIAN_GENG = 85           # กินเศียรเก็ง
    KIN_SI_TONG_GENG = 90        # กินสี่ตองเก็ง
    KIN_SI_TONG_MUED = 100       # กินสี่ตองมืด
    KIN_SI_TONG_MUED_GENG = 110  # กินสี่ตองมืดเก็ง
    KIN_LOM_AIAO = 120           # กินล้มเอี่ยว


PAYOUT_MULTIPLIERS: Dict[WinRank, int] = {
    WinRank.KIN_CHONG: 1,
    WinRank.KIN_THOK_CHONG: 2,
    WinRank.KIN_KHEOW_WAN: 2,
    WinRank.KIN_THOK_KHEOW_WAN: 3,
    WinRank.KIN_GENG: 3,
    WinRank.KIN_THOK_GENG: 4,
    WinRank.KIN_SI_TUA: 3,
    WinRank.KIN_SIAN: 4,
    WinRank.KIN_THOK_SIAN: 5,
    WinRank.KIN_SI_TONG: 4,
    WinRank.KIN_THOK_SI_TONG: 5,
    WinRank.KIN_THOK_SI_TUA: 5,
    WinRank.KIN_KHEOW_WAN_GENG: 6,
    WinRank.KIN_SI_TUA_GENG: 6,
    WinRank.KIN_SIAN_GENG: 6,
    WinRank.KIN_SI_TONG_GENG: 6,
    WinRank.KIN_SI_TONG_MUED: 8,
    WinRank.KIN_SI_TONG_MUED_GENG: 10,
    WinRank.KIN_LOM_AIAO: 12,
}


def get_payout_multiplier(rank: WinRank) -> int:
    """Returns the chip payout multiplier for a given WinRank."""
    return PAYOUT_MULTIPLIERS.get(rank, 1)


@dataclass
class WinResult:
    """Result of evaluating a winning hand."""
    rank: WinRank
    name: str
    is_self_draw: bool
    is_geng: bool
    winning_card: Card
    melds: List[List[Card]]


def is_tong(cards: List[Card]) -> bool:
    """3 identical faces."""
    return len(cards) == 3 and cards[0].face == cards[1].face == cards[2].face


def is_sian(cards: List[Card]) -> bool:
    """3 cards of the same rank (1..9) with 3 distinct faces."""
    if len(cards) != 3:
        return False
    if not (cards[0].rank == cards[1].rank == cards[2].rank):
        return False
    faces = {c.face for c in cards}
    return len(faces) == 3


def is_valid_meld(cards: List[Card]) -> Optional[str]:
    """Returns 'tong', 'sian', or None."""
    if is_tong(cards):
        return "tong"
    if is_sian(cards):
        return "sian"
    return None


def _partition_into_melds(cards: List[Card]) -> List[List[Tuple[str, List[Card]]]]:
    """
    Finds all valid ways to partition `cards` (len must be multiple of 3)
    into valid melds ('tong' or 'sian').
    Returns a list of partitions, each partition is a list of (meld_type, [c1, c2, c3]).
    """
    n = len(cards)
    if n == 0:
        return [[]]
    if n % 3 != 0:
        return []

    # Sort by rank then face for deterministic pruning
    sorted_cards = sorted(cards, key=lambda c: (c.rank, c.face, c.id))
    first = sorted_cards[0]
    rest = sorted_cards[1:]
    results: List[List[Tuple[str, List[Card]]]] = []

    # Try forming a meld containing `first` with two cards from `rest` of the same rank
    same_rank_indices = [i for i, c in enumerate(rest) if c.rank == first.rank]
    seen_pairs = set()
    for idx_a in range(len(same_rank_indices)):
        for idx_b in range(idx_a + 1, len(same_rank_indices)):
            i = same_rank_indices[idx_a]
            j = same_rank_indices[idx_b]
            c_a, c_b = rest[i], rest[j]
            pair_key = (c_a.face, c_b.face)
            if pair_key in seen_pairs:
                continue
            meld = [first, c_a, c_b]
            m_type = is_valid_meld(meld)
            if m_type is None:
                continue
            seen_pairs.add(pair_key)
            remaining = [c for k, c in enumerate(rest) if k != i and k != j]
            for sub in _partition_into_melds(remaining):
                results.append([(m_type, meld)] + sub)
    return results


def evaluate_win(
    hand: List[Card],
    pong_melds: List[List[Card]],
    drawn_card: Card,
    is_self_draw: bool,
    geng_face: Optional[str] = None,
    allow_kheow_wan: bool = True,
) -> Optional[WinResult]:
    """
    Evaluates if `hand + pong_melds + [drawn_card]` (total 12 cards) is a winning hand.
    Returns the highest-ranking WinResult, or None if not a winning hand.
    """
    total_cards = hand + [c for m in pong_melds for c in m] + [drawn_card]
    if len(total_cards) != 12:
        return None

    is_geng = geng_face is not None and drawn_card.face == geng_face
    has_pong = len(pong_melds) > 0
    candidates: List[WinResult] = []

    # 1. Check กินล้มเอี่ยว (all 12 cards are เอี่ยว)
    if all(c.is_aiao for c in total_cards):
        candidates.append(WinResult(
            rank=WinRank.KIN_LOM_AIAO,
            name="กินล้มเอี่ยว",
            is_self_draw=is_self_draw,
            is_geng=is_geng,
            winning_card=drawn_card,
            melds=pong_melds + [hand + [drawn_card]],
        ))

    # 2. Check กินสี่ตัว (2 valid melds + 4 identical faces of drawn_card + 2 other cards of same rank)
    hand_plus_draw = hand + [drawn_card]
    same_face_in_hpd = [c for c in hand_plus_draw if c.face == drawn_card.face]
    if len(same_face_in_hpd) == 4:
        # Need 2 other cards of the same rank in hand_plus_draw
        other_same_rank = [
            c for c in hand_plus_draw
            if c.rank == drawn_card.rank and c.face != drawn_card.face
        ]
        # Try picking 2 cards of same rank (not same face) + remaining must form valid melds
        if len(other_same_rank) >= 2:
            for idx_a in range(len(other_same_rank)):
                for idx_b in range(idx_a + 1, len(other_same_rank)):
                    c_a, c_b = other_same_rank[idx_a], other_same_rank[idx_b]
                    used_ids = {c.id for c in same_face_in_hpd} | {c_a.id, c_b.id}
                    rem = [c for c in hand_plus_draw if c.id not in used_ids]
                    partitions = _partition_into_melds(rem)
                    if partitions:
                        if is_self_draw and is_geng:
                            r, n = WinRank.KIN_SI_TUA_GENG, "กินถกสี่ตัวเก็ง"
                        elif is_self_draw:
                            r, n = WinRank.KIN_THOK_SI_TUA, "กินถกสี่ตัว (กินล้ม)"
                        else:
                            r, n = WinRank.KIN_SI_TUA, "กินสี่ตัว"
                        meld_list = pong_melds + [m for _, m in partitions[0]] + [same_face_in_hpd + [c_a, c_b]]
                        candidates.append(WinResult(
                            rank=r,
                            name=n,
                            is_self_draw=is_self_draw,
                            is_geng=is_geng,
                            winning_card=drawn_card,
                            melds=meld_list,
                        ))
                        break
                if candidates and candidates[-1].rank in (WinRank.KIN_SI_TUA, WinRank.KIN_THOK_SI_TUA, WinRank.KIN_SI_TUA_GENG):
                    break

    # 3. Check 4-meld partitions (3-card melds from hand + drawn_card, combined with pong_melds)
    hand_partitions = _partition_into_melds(hand_plus_draw)
    for part in hand_partitions:
        # Combine with pong_melds (all pong_melds are 'tong')
        all_melds = [("tong", m) for m in pong_melds] + part
        if len(all_melds) != 4:
            continue

        tong_count = sum(1 for t, _ in all_melds if t == "tong")
        sian_count = sum(1 for t, _ in all_melds if t == "sian")
        meld_cards = [m for _, m in all_melds]

        # Determine which meld contains drawn_card
        drawn_meld_type = None
        for t, m in part:
            if any(c.id == drawn_card.id for c in m):
                drawn_meld_type = t
                break

        if tong_count == 4:
            if not has_pong:
                if is_geng:
                    r = WinRank.KIN_SI_TONG_MUED_GENG
                    n = "กินถกสี่ตองมืดเก็ง" if is_self_draw else "กินสี่ตองมืดเก็ง"
                else:
                    r = WinRank.KIN_SI_TONG_MUED
                    n = "กินถกสี่ตองมืด" if is_self_draw else "กินสี่ตองมืด"
            else:
                if is_geng:
                    r = WinRank.KIN_SI_TONG_GENG
                    n = "กินถกสี่ตองเก็ง" if is_self_draw else "กินสี่ตองเก็ง"
                elif is_self_draw:
                    r, n = WinRank.KIN_THOK_SI_TONG, "กินถกสี่ตอง"
                else:
                    r, n = WinRank.KIN_SI_TONG, "กินสี่ตอง"
            candidates.append(WinResult(r, n, is_self_draw, is_geng, drawn_card, meld_cards))

        elif sian_count == 4:
            if is_geng:
                r = WinRank.KIN_SIAN_GENG
                n = "กินถกเศียรเก็ง" if is_self_draw else "กินเศียรเก็ง"
            elif is_self_draw:
                r, n = WinRank.KIN_THOK_SIAN, "กินถกเศียร"
            else:
                r, n = WinRank.KIN_SIAN, "กินเศียร"
            candidates.append(WinResult(r, n, is_self_draw, is_geng, drawn_card, meld_cards))

        else:
            # Mix of tong and sian (1-3 tong)
            is_kheow_wan_pattern = allow_kheow_wan and (
                (sian_count == 3 and tong_count == 1 and drawn_meld_type == "tong")
                or (tong_count == 3 and sian_count == 1 and drawn_meld_type == "sian")
            )
            if is_kheow_wan_pattern:
                if is_geng:
                    r = WinRank.KIN_KHEOW_WAN_GENG
                    n = "กินถกเขียวหวานเก็ง" if is_self_draw else "กินเขียวหวานเก็ง"
                elif is_self_draw:
                    r, n = WinRank.KIN_THOK_KHEOW_WAN, "กินถกเขียวหวาน"
                else:
                    r, n = WinRank.KIN_KHEOW_WAN, "กินเขียวหวาน"
                candidates.append(WinResult(r, n, is_self_draw, is_geng, drawn_card, meld_cards))
            elif tong_count >= 1:
                if is_geng:
                    r = WinRank.KIN_THOK_GENG if is_self_draw else WinRank.KIN_GENG
                    n = "กินถกเก็ง" if is_self_draw else "กินเก็ง"
                elif is_self_draw:
                    r, n = WinRank.KIN_THOK_CHONG, "กินถกช่อง"
                else:
                    r, n = WinRank.KIN_CHONG, f"กินช่อง ({tong_count} ตอง)"
                candidates.append(WinResult(r, n, is_self_draw, is_geng, drawn_card, meld_cards))

    if not candidates:
        return None
    return max(candidates, key=lambda w: w.rank)


@dataclass
class Player:
    """Represents a player at the Paipong table."""
    index: int
    name: str
    is_human: bool = False
    hand: List[Card] = field(default_factory=list)
    pong_melds: List[List[Card]] = field(default_factory=list)
    geng_face: Optional[str] = None
    score: int = 0
    chips: int = 1000

    def can_pong(self, card: Card) -> bool:
        """True if player has 2 identical cards matching `card` in hand."""
        return sum(1 for c in self.hand if c.face == card.face) >= 2

    def do_pong(self, card: Card) -> List[Card]:
        """Moves 2 matching cards from hand + `card` into `pong_melds`."""
        matching = [c for c in self.hand if c.face == card.face][:2]
        if len(matching) < 2:
            raise ValueError("Cannot pong without 2 matching cards in hand.")
        used_ids = {c.id for c in matching}
        self.hand = [c for c in self.hand if c.id not in used_ids]
        meld = matching + [card]
        self.pong_melds.append(meld)
        return meld

    def sort_hand(self) -> None:
        self.hand.sort(key=lambda c: (c.rank, c.face, c.id))


class PaipongGame:
    """
    Manages a full round of Thai Paipong for 6 or 7 players.
    Turn order: 0 (เจ้ามือ) -> 1 -> 2 -> ... -> num_players-1 -> 0
    """

    def __init__(self, num_players: int = 6, allow_kheow_wan: bool = True, human_index: int = 0, base_bet: int = 10):
        if num_players not in (4, 5, 6, 7):
            raise ValueError("Paipong supports 4 to 7 players.")
        self.num_players = num_players
        self.allow_kheow_wan = allow_kheow_wan
        self.human_index = human_index
        self.base_bet = base_bet
        self.players: List[Player] = [
            Player(
                index=i,
                name="คุณ (เจ้ามือ)" if i == human_index and i == 0 else (
                    "คุณ" if i == human_index else (
                        f"ผู้เล่น {i + 1} (เจ้ามือ)" if i == 0 else f"ผู้เล่น {i + 1}"
                    )
                ),
                is_human=(i == human_index),
            )
            for i in range(num_players)
        ]
        self.deck: List[Card] = []
        self.discard_pile: List[Card] = []
        self.last_discard: Optional[Card] = None
        self.last_discard_by: Optional[int] = None
        self.current_turn: int = 0
        self.phase: str = "SETUP"  # SETUP, DEALER_DISCARD, TURN_ACTION, MUST_DISCARD, ROUND_OVER
        self.winner: Optional[Tuple[Player, WinResult]] = None
        self.logs: List[str] = []

    def log(self, msg: str) -> None:
        self.logs.append(msg)

    def start_round(self, human_geng: Optional[str] = None) -> None:
        """Deals cards in 2 rounds (6 + 6/5) and sets เก็ง cards."""
        self.deck = create_deck(shuffle=True)
        self.discard_pile.clear()
        self.last_discard = None
        self.last_discard_by = None
        self.winner = None
        self.logs.clear()

        for p in self.players:
            p.hand.clear()
            p.pong_melds.clear()

        # Round 1: 6 cards each
        for _ in range(6):
            for p in self.players:
                p.hand.append(self.deck.pop(0))

        # Round 2: 6 cards for dealer (index 0), 5 cards for others
        for p in self.players:
            count = 6 if p.index == 0 else 5
            for _ in range(count):
                p.hand.append(self.deck.pop(0))
            p.sort_hand()

        # Assign เก็ง cards
        for p in self.players:
            if p.is_human and human_geng in GENG_ELIGIBLE_FACES:
                p.geng_face = human_geng
            else:
                # Pick a non-aiao face present in hand if possible, else random
                non_aiao = [c.face for c in p.hand if not c.is_aiao]
                p.geng_face = random.choice(non_aiao) if non_aiao else random.choice(GENG_ELIGIBLE_FACES)

        self.current_turn = 0
        self.phase = "DEALER_DISCARD"
        self.log(f"แจกไพ่ครบ {self.num_players} คนแล้ว (เจ้ามือ 12 ใบ, ผู้เล่นอื่น 11 ใบ) เหลือกองจั่ว {len(self.deck)} ใบ")

        # Check if dealer wins immediately on deal (12 cards)
        dealer = self.players[0]
        test_card = dealer.hand[-1]
        res = evaluate_win(
            dealer.hand[:-1],
            dealer.pong_melds,
            test_card,
            is_self_draw=True,
            geng_face=dealer.geng_face,
            allow_kheow_wan=self.allow_kheow_wan,
        )
        if res is not None:
            self.winner = (dealer, res)
            self.phase = "ROUND_OVER"
            dealer.score += int(res.rank)
            won_chips = self.settle_chips(dealer, res)
            self.log(f"🎉 {dealer.name} ชนะทันทีตั้งแต่แจกไพ่! ({res.name}) +{won_chips} ชิป")

    def settle_chips(self, winner: Player, win_result: WinResult) -> int:
        """Transfers chips from all losing players to `winner` based on `base_bet * multiplier`."""
        mult = get_payout_multiplier(win_result.rank)
        per_player_due = self.base_bet * mult
        total_won = 0
        for p in self.players:
            if p.index == winner.index:
                continue
            paid = min(p.chips, per_player_due)
            p.chips -= paid
            total_won += paid
        winner.chips += total_won
        return total_won

    def discard_card(self, player_index: int, card_id: int) -> None:
        """Player discards 1 card to the right (next player)."""
        if self.phase not in ("DEALER_DISCARD", "MUST_DISCARD"):
            raise ValueError(f"Cannot discard in phase {self.phase}")
        if player_index != self.current_turn:
            raise ValueError("Not this player's turn to discard.")

        player = self.players[player_index]
        card = next((c for c in player.hand if c.id == card_id), None)
        if card is None:
            raise ValueError("Card not in player's hand.")

        player.hand = [c for c in player.hand if c.id != card_id]
        player.sort_hand()
        self.last_discard = card
        self.last_discard_by = player_index
        self.discard_pile.append(card)
        self.log(f"{player.name} ตีไพ่ [{card.face}]")

        self.current_turn = (player_index + 1) % self.num_players
        self.phase = "TURN_ACTION"

    def pick_discard(self, player_index: int) -> Card:
        """Current player picks up the discarded card (เก็บ) and must then discard 1 card."""
        if self.phase != "TURN_ACTION" or self.last_discard is None:
            raise ValueError("No discard available to pick up.")
        if player_index != self.current_turn:
            raise ValueError("Not this player's turn.")

        card = self.last_discard
        self.last_discard = None
        if self.discard_pile and self.discard_pile[-1].id == card.id:
            self.discard_pile.pop()

        player = self.players[player_index]
        player.hand.append(card)
        player.sort_hand()
        self.phase = "MUST_DISCARD"
        self.log(f"{player.name} เก็บไพ่ [{card.face}]")
        return card

    def check_all_winners_on_draw(self, drawn_card: Card, drawer_index: int) -> Optional[Tuple[Player, WinResult]]:
        """
        Checks all players (starting from drawer_index in turn order = เหนือมือ)
        for a winning hand on `drawn_card`. Returns the highest-ranked winner
        (tie-broken by เหนือมือ).
        """
        winners: List[Tuple[int, Player, WinResult]] = []
        for offset in range(self.num_players):
            idx = (drawer_index + offset) % self.num_players
            p = self.players[idx]
            res = evaluate_win(
                p.hand,
                p.pong_melds,
                drawn_card,
                is_self_draw=(idx == drawer_index),
                geng_face=p.geng_face,
                allow_kheow_wan=self.allow_kheow_wan,
            )
            if res is not None:
                winners.append((offset, p, res))

        if not winners:
            return None

        # Highest WinRank wins; ties broken by smallest offset (เหนือมือ)
        best = max(winners, key=lambda item: (int(item[2].rank), -item[0]))
        return best[1], best[2]

    def draw_from_deck(self, player_index: int) -> Dict[str, object]:
        """
        Current player draws 1 card from deck (จั่ว).
        Checks:
        1) Any winner (กิน / กินถก) -> ROUND_OVER
        2) Any player can ผ่อง (2 matching cards in hand) -> auto or prompt
        3) Otherwise drawer keeps card and enters MUST_DISCARD.
        """
        if self.phase != "TURN_ACTION":
            raise ValueError(f"Cannot draw in phase {self.phase}")
        if player_index != self.current_turn:
            raise ValueError("Not this player's turn.")
        if not self.deck:
            self.phase = "ROUND_OVER"
            self.log("ไพ่หมดกอง! เสมอกันในรอบนี้")
            return {"event": "DECK_EMPTY", "card": None}

        drawn_card = self.deck.pop(0)
        drawer = self.players[player_index]
        self.log(f"{drawer.name} จั่วไพ่จากกองได้ [{drawn_card.face}] (เหลือ {len(self.deck)} ใบ)")

        # 1. Check winners
        win = self.check_all_winners_on_draw(drawn_card, player_index)
        if win is not None:
            win_player, win_res = win
            self.winner = (win_player, win_res)
            self.phase = "ROUND_OVER"
            win_player.score += int(win_res.rank)
            won_chips = self.settle_chips(win_player, win_res)
            mult = get_payout_multiplier(win_res.rank)
            self.log(f"🎉 {win_player.name} ชนะ! {win_res.name} (ไพ่ [{drawn_card.face}]) +{int(win_res.rank)} แต้ม | 💰 +{won_chips} ชิป (x{mult})")
            return {"event": "WIN", "card": drawn_card, "winner": win_player, "result": win_res, "won_chips": won_chips}

        # 2. Check if any player (starting from drawer in turn order) can ผ่อง
        for offset in range(self.num_players):
            idx = (player_index + offset) % self.num_players
            p = self.players[idx]
            if p.can_pong(drawn_card):
                return {"event": "CAN_PONG", "card": drawn_card, "pong_player_index": idx}

        # 3. Normal draw
        drawer.hand.append(drawn_card)
        drawer.sort_hand()
        self.phase = "MUST_DISCARD"
        return {"event": "DRAWN", "card": drawn_card}

    def execute_pong(self, pong_player_index: int, drawn_card: Card) -> None:
        """Executes ผ่อง for `pong_player_index` and shifts turn to them to discard 1 card."""
        p = self.players[pong_player_index]
        p.do_pong(drawn_card)
        p.sort_hand()
        self.current_turn = pong_player_index
        self.phase = "MUST_DISCARD"
        self.log(f"🔥 {p.name} ผ่อง [{drawn_card.face}] เป็นตอง!")

    def decline_pong(self, drawer_index: int, drawn_card: Card) -> None:
        """If human declines to pong, drawer takes the drawn card and must discard."""
        drawer = self.players[drawer_index]
        drawer.hand.append(drawn_card)
        drawer.sort_hand()
        self.current_turn = drawer_index
        self.phase = "MUST_DISCARD"

    def choose_ai_discard(self, player: Player) -> Card:
        """Simple heuristic AI: keeps pairs/melds, discards isolated high/single cards."""
        face_counts: Dict[str, int] = {}
        rank_counts: Dict[int, int] = {}
        for c in player.hand:
            face_counts[c.face] = face_counts.get(c.face, 0) + 1
            rank_counts[c.rank] = rank_counts.get(c.rank, 0) + 1

        def card_keep_score(c: Card) -> Tuple[int, int, int]:
            # Higher score = more valuable to keep
            f_cnt = face_counts[c.face]
            r_cnt = rank_counts[c.rank]
            is_geng = 1 if c.face == player.geng_face else 0
            aiao_bonus = 1 if c.is_aiao else 0
            return (f_cnt * 3 + r_cnt + is_geng * 2 + aiao_bonus, f_cnt, -c.rank)

        worst_card = min(player.hand, key=card_keep_score)
        return worst_card

    def should_ai_pick_discard(self, player: Player, card: Card) -> bool:
        """AI decides whether to pick up `card` instead of drawing from deck."""
        # Pick up if it forms a ตอง or a pair of its เก็ง card, or completes a 3-card เศียร
        same_face = sum(1 for c in player.hand if c.face == card.face)
        if same_face >= 2:
            return True
        if card.face == player.geng_face and same_face >= 1:
            return True
        same_rank_faces = {c.face for c in player.hand if c.rank == card.rank and c.face != card.face}
        if len(same_rank_faces) >= 2:
            return True
        return False


def analyze_hand_summary(hand: List[Card], pong_melds: List[List[Card]]) -> Dict[str, int]:
    """Counts complete melds (tongs, sians) and pairs currently in hand + pong_melds."""
    tongs = len(pong_melds)
    sians = 0
    remaining = list(hand)

    # Greedily extract in-hand tongs first
    face_groups: Dict[str, List[Card]] = {}
    for c in remaining:
        face_groups.setdefault(c.face, []).append(c)
    used_ids = set()
    for grp in face_groups.values():
        if len(grp) >= 3:
            tongs += 1
            for c in grp[:3]:
                used_ids.add(c.id)

    remaining = [c for c in remaining if c.id not in used_ids]

    # Greedily extract sians (3 distinct faces of same rank)
    rank_groups: Dict[int, List[Card]] = {}
    for c in remaining:
        rank_groups.setdefault(c.rank, []).append(c)
    for grp in rank_groups.values():
        seen_faces = {}
        for c in grp:
            if c.face not in seen_faces:
                seen_faces[c.face] = c
        if len(seen_faces) >= 3:
            sians += 1
            for c in list(seen_faces.values())[:3]:
                used_ids.add(c.id)

    remaining = [c for c in remaining if c.id not in used_ids]
    rem_faces: Dict[str, int] = {}
    for c in remaining:
        rem_faces[c.face] = rem_faces.get(c.face, 0) + 1
    pairs = sum(1 for cnt in rem_faces.values() if cnt >= 2)
    return {"tongs": tongs, "sians": sians, "pairs": pairs}
