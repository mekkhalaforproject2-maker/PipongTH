"""
Paipong Online Room Server (TCP + JSON-Lines)
- Keeps the existing offline game untouched.
- Supports 1..7 online human players in a room; remaining seats (up to 4..7 total)
  are automatically filled with AI bots so a single player can start immediately,
  and additional online friends can join and take over bot seats.
"""

from __future__ import annotations
import argparse
from dataclasses import asdict
import json
import socket
import threading
import time
from typing import Dict, List, Optional, Tuple

from paipong_engine import (
    Card,
    GENG_ELIGIBLE_FACES,
    PaipongGame,
    WinResult,
)


def serialize_card(c: Optional[Card]) -> Optional[dict]:
    if c is None:
        return None
    return {
        "id": c.id,
        "rank": c.rank,
        "family": c.family,
        "face": c.face,
        "color": c.color,
    }


class ClientSession:
    def __init__(self, conn: socket.socket, addr: Tuple[str, int], name: str):
        self.conn = conn
        self.addr = addr
        self.name = name
        self.seat_index: Optional[int] = None
        self.geng_face: str = GENG_ELIGIBLE_FACES[0]
        self.send_lock = threading.Lock()

    def send_json(self, payload: dict) -> None:
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        with self.send_lock:
            try:
                self.conn.sendall(data)
            except OSError:
                pass


class PaipongRoomServer:
    """Authoritative game room server supporting mixed Online Humans + AI Bots."""

    def __init__(self, host: str = "0.0.0.0", port: int = 5555, max_players: int = 6):
        if max_players not in (4, 5, 6, 7):
            raise ValueError("Room size must be 4..7.")
        self.host = host
        self.port = port
        self.max_players = max_players
        self.allow_kheow_wan = True
        self.lock = threading.RLock()

        self.sessions: Dict[int, ClientSession] = {}  # seat_index -> ClientSession
        self.game: Optional[PaipongGame] = None
        self.pending_pong_card: Optional[Card] = None
        self.pending_pong_player: Optional[int] = None
        self.pending_drawer_index: Optional[int] = None

        self._sock: Optional[socket.socket] = None
        self._running = False

    def start(self) -> int:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self._sock.listen(16)
        self.port = self._sock.getsockname()[1]
        self._running = True

        threading.Thread(target=self._accept_loop, daemon=True).start()
        threading.Thread(target=self._bot_loop, daemon=True).start()
        print(f"[PaipongServer] Listening on {self.host}:{self.port} (room size: {self.max_players})")
        return self.port

    def stop(self) -> None:
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
        with self.lock:
            for s in list(self.sessions.values()):
                try:
                    s.conn.close()
                except OSError:
                    pass
            self.sessions.clear()

    def _accept_loop(self) -> None:
        while self._running and self._sock:
            try:
                conn, addr = self._sock.accept()
            except OSError:
                break
            threading.Thread(target=self._client_loop, args=(conn, addr), daemon=True).start()

    def _assign_seat(self, session: ClientSession) -> Optional[int]:
        for idx in range(self.max_players):
            if idx not in self.sessions:
                self.sessions[idx] = session
                session.seat_index = idx
                return idx
        return None

    def _sync_player_names(self) -> None:
        if not self.game:
            return
        for idx, p in enumerate(self.game.players):
            sess = self.sessions.get(idx)
            dealer_tag = " (เจ้ามือ)" if idx == 0 else ""
            if sess is not None:
                p.is_human = True
                p.name = f"{sess.name}{dealer_tag}"
            else:
                p.is_human = False
                p.name = f"บอท {idx + 1}{dealer_tag}"

    def _start_round(self, room_size: Optional[int] = None, allow_kw: Optional[bool] = None) -> None:
        if room_size in (4, 5, 6, 7):
            # Evict seats beyond new room size if shrinking
            for idx in list(self.sessions.keys()):
                if idx >= room_size:
                    self.sessions[idx].send_json({"type": "ERROR", "message": "ห้องถูกลดขนาด"})
            self.max_players = room_size
        if allow_kw is not None:
            self.allow_kheow_wan = allow_kw

        old_scores = [p.score for p in self.game.players] if (self.game and len(self.game.players) == self.max_players) else None
        self.game = PaipongGame(num_players=self.max_players, allow_kheow_wan=self.allow_kheow_wan, human_index=0)
        if old_scores:
            for p, sc in zip(self.game.players, old_scores):
                p.score = sc

        self.pending_pong_card = None
        self.pending_pong_player = None
        self.pending_drawer_index = None

        self._sync_player_names()
        self.game.start_round()
        # Apply each online player's chosen เก็ง
        for idx, sess in self.sessions.items():
            if idx < len(self.game.players) and sess.geng_face in GENG_ELIGIBLE_FACES:
                self.game.players[idx].geng_face = sess.geng_face

    def _build_state_for_seat(self, seat_idx: int) -> dict:
        seats_info = []
        for idx in range(self.max_players):
            sess = self.sessions.get(idx)
            if self.game:
                p = self.game.players[idx]
                seats_info.append({
                    "index": idx,
                    "name": p.name,
                    "is_human": sess is not None,
                    "hand_count": len(p.hand),
                    "pong_melds": [[serialize_card(c) for c in m] for m in p.pong_melds],
                    "geng_face": p.geng_face,
                    "score": p.score,
                })
            else:
                dealer_tag = " (เจ้ามือ)" if idx == 0 else ""
                name = f"{sess.name}{dealer_tag}" if sess else f"บอท {idx + 1}{dealer_tag}"
                seats_info.append({
                    "index": idx,
                    "name": name,
                    "is_human": sess is not None,
                    "hand_count": 0,
                    "pong_melds": [],
                    "geng_face": sess.geng_face if sess else None,
                    "score": 0,
                })

        my_hand = []
        if self.game and seat_idx < len(self.game.players):
            my_hand = [serialize_card(c) for c in self.game.players[seat_idx].hand]

        winner_info = None
        if self.game and self.game.winner:
            wp, wr = self.game.winner
            winner_info = {
                "player_index": wp.index,
                "player_name": wp.name,
                "win_name": wr.name,
                "rank": int(wr.rank),
                "winning_card": serialize_card(wr.winning_card),
                "melds": [[serialize_card(c) for c in m] for m in wr.melds],
                "score": wp.score,
            }

        return {
            "type": "STATE",
            "your_seat": seat_idx,
            "max_players": self.max_players,
            "allow_kheow_wan": self.allow_kheow_wan,
            "phase": self.game.phase if self.game else "LOBBY",
            "current_turn": self.game.current_turn if self.game else 0,
            "deck_count": len(self.game.deck) if self.game else 120,
            "last_discard": serialize_card(self.game.last_discard) if self.game else None,
            "my_hand": my_hand,
            "seats": seats_info,
            "pending_pong_card": serialize_card(self.pending_pong_card) if self.pending_pong_player == seat_idx else None,
            "winner": winner_info,
            "logs": self.game.logs[-40:] if self.game else [
                f"อยู่ในห้องรอ ({len(self.sessions)} ผู้เล่นออนไลน์ + {self.max_players - len(self.sessions)} บอท) กด 'เริ่มเกมใหม่' ได้เลย"
            ],
        }

    def _broadcast_state(self) -> None:
        for seat_idx, sess in list(self.sessions.items()):
            sess.send_json(self._build_state_for_seat(seat_idx))

    def _handle_action(self, sess: ClientSession, msg: dict) -> None:
        action = msg.get("action")
        with self.lock:
            if action == "SET_GENG":
                face = msg.get("geng_face")
                if face in GENG_ELIGIBLE_FACES:
                    sess.geng_face = face
                    if self.game and sess.seat_index is not None:
                        self.game.players[sess.seat_index].geng_face = face
                self._broadcast_state()
                return

            if action == "START_ROUND":
                self._start_round(
                    room_size=msg.get("max_players"),
                    allow_kw=msg.get("allow_kheow_wan"),
                )
                self._broadcast_state()
                return

            if not self.game or sess.seat_index is None:
                return
            seat = sess.seat_index

            try:
                if action == "ACCEPT_PONG" and self.pending_pong_player == seat and self.pending_pong_card is not None:
                    card = self.pending_pong_card
                    self.pending_pong_card = None
                    self.pending_pong_player = None
                    self.pending_drawer_index = None
                    self.game.execute_pong(seat, card)

                elif action == "DECLINE_PONG" and self.pending_pong_player == seat and self.pending_pong_card is not None:
                    card = self.pending_pong_card
                    drawer = self.pending_drawer_index
                    self.pending_pong_card = None
                    self.pending_pong_player = None
                    self.pending_drawer_index = None
                    if drawer is not None:
                        self.game.decline_pong(drawer, card)

                elif action == "DISCARD":
                    self.game.discard_card(seat, int(msg["card_id"]))

                elif action == "PICK_DISCARD":
                    self.game.pick_discard(seat)

                elif action == "DRAW":
                    res = self.game.draw_from_deck(seat)
                    if res["event"] == "CAN_PONG":
                        pong_idx = res["pong_player_index"]
                        drawn_card = res["card"]
                        if pong_idx in self.sessions:
                            self.pending_pong_card = drawn_card
                            self.pending_pong_player = pong_idx
                            self.pending_drawer_index = seat
                        else:
                            self.game.execute_pong(pong_idx, drawn_card)
            except Exception as exc:
                sess.send_json({"type": "ERROR", "message": str(exc)})
                return

            self._broadcast_state()

    def _bot_loop(self) -> None:
        """Runs AI bot turns automatically when current_turn belongs to a bot."""
        while self._running:
            time.sleep(0.6)
            with self.lock:
                if not self.game or self.game.phase == "ROUND_OVER":
                    continue
                if self.pending_pong_card is not None:
                    continue
                idx = self.game.current_turn
                if idx in self.sessions:
                    continue  # Human's turn

                player = self.game.players[idx]
                if self.game.phase in ("DEALER_DISCARD", "MUST_DISCARD"):
                    card = self.game.choose_ai_discard(player)
                    self.game.discard_card(idx, card.id)
                elif self.game.phase == "TURN_ACTION":
                    if self.game.last_discard and self.game.should_ai_pick_discard(player, self.game.last_discard):
                        self.game.pick_discard(idx)
                    else:
                        res = self.game.draw_from_deck(idx)
                        if res["event"] == "CAN_PONG":
                            pong_idx = res["pong_player_index"]
                            drawn_card = res["card"]
                            if pong_idx in self.sessions:
                                self.pending_pong_card = drawn_card
                                self.pending_pong_player = pong_idx
                                self.pending_drawer_index = idx
                            else:
                                self.game.execute_pong(pong_idx, drawn_card)

                self._broadcast_state()

    def _client_loop(self, conn: socket.socket, addr: Tuple[str, int]) -> None:
        buf = ""
        sess: Optional[ClientSession] = None
        try:
            while self._running:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk.decode("utf-8", errors="ignore")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    msg = json.loads(line)
                    if msg.get("action") == "JOIN" and sess is None:
                        name = str(msg.get("name") or "ผู้เล่น").strip()[:20] or "ผู้เล่น"
                        with self.lock:
                            sess = ClientSession(conn, addr, name)
                            seat = self._assign_seat(sess)
                            if seat is None:
                                sess.send_json({"type": "ERROR", "message": "ห้องเต็มแล้ว"})
                                return
                            if msg.get("geng_face") in GENG_ELIGIBLE_FACES:
                                sess.geng_face = msg["geng_face"]
                            self._sync_player_names()
                            if self.game:
                                self.game.log(f"🌐 {name} เข้าร่วมโต๊ะ (แทนที่นั่ง {seat + 1})")
                            self._broadcast_state()
                    elif sess is not None:
                        self._handle_action(sess, msg)
        except (OSError, json.JSONDecodeError):
            pass
        finally:
            if sess is not None and sess.seat_index is not None:
                with self.lock:
                    if self.sessions.get(sess.seat_index) is sess:
                        del self.sessions[sess.seat_index]
                        if self.pending_pong_player == sess.seat_index and self.pending_pong_card is not None:
                            # Auto-decline if player disconnected during pong prompt
                            card = self.pending_pong_card
                            drawer = self.pending_drawer_index
                            self.pending_pong_card = None
                            self.pending_pong_player = None
                            self.pending_drawer_index = None
                            if self.game and drawer is not None:
                                self.game.decline_pong(drawer, card)
                        self._sync_player_names()
                        if self.game:
                            self.game.log(f"🔌 {sess.name} ออกจากห้อง (บอทเล่นแทนที่นั่ง {sess.seat_index + 1})")
                        self._broadcast_state()
            try:
                conn.close()
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser(description="Thai Paipong Online Room Server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=5555, help="Bind port (default: 5555)")
    parser.add_argument("--players", type=int, default=6, choices=[4, 5, 6, 7], help="Room size (4-7)")
    args = parser.parse_args()

    srv = PaipongRoomServer(host=args.host, port=args.port, max_players=args.players)
    srv.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down server...")
        srv.stop()


if __name__ == "__main__":
    main()
