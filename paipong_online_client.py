"""
Paipong Online Client (PyQt6)
Separate online version that connects to `paipong_server.py`.
Supports 1+ online human players in a room together with AI bots filling remaining seats.
"""

import json
import os
import socket
import sys
from typing import Optional

from PyQt6.QtCore import QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from paipong_engine import Card, GENG_ELIGIBLE_FACES, analyze_hand_summary
from paipong_server import PaipongRoomServer


def dict_to_card(d: Optional[dict]) -> Optional[Card]:
    if d is None:
        return None
    return Card(
        id=int(d["id"]),
        rank=int(d["rank"]),
        family=str(d["family"]),
        face=str(d["face"]),
        color=str(d["color"]),
    )


class OnlineCardWidget(QPushButton):
    def __init__(self, card: Card, clickable: bool = True, is_geng: bool = False):
        super().__init__()
        self.card = card
        self.setFixedSize(56, 192)
        self.setEnabled(clickable)
        self.setToolTip(f"{card.face} ({card.family})" + (" ★ เก็ง" if is_geng else ""))

        img_path = os.path.join(os.path.dirname(__file__), "paipong_cards", f"{card.face}.png")
        if os.path.exists(img_path):
            pixmap = QPixmap(img_path).scaled(44, 178, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.setIcon(QIcon(pixmap))
            self.setIconSize(QSize(44, 178))
        else:
            self.setText(f"[{card.rank}]\n{card.face}")
            self.setFont(QFont("Tahoma", 9, QFont.Weight.Bold))

        border_color = "#FFD700" if is_geng else card.color
        border_width = "3px" if is_geng else "2px"
        bg_color = "#FFFFFF" if clickable else "#F3F4F6"
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {bg_color};
                color: {card.color};
                border: {border_width} solid {border_color};
                border-radius: 8px;
                padding: 4px;
            }}
            QPushButton:hover:enabled {{
                background-color: #FFF3CD;
                border: 3px solid #FF6F00;
            }}
            QPushButton:disabled {{
                color: #555555;
                border: 2px solid #BDBDBD;
            }}
        """)


class SocketReaderThread(QThread):
    message_received = pyqtSignal(dict)
    disconnected = pyqtSignal(str)

    def __init__(self, sock: socket.socket):
        super().__init__()
        self.sock = sock
        self._running = True

    def run(self):
        buf = ""
        try:
            while self._running:
                chunk = self.sock.recv(8192)
                if not chunk:
                    break
                buf += chunk.decode("utf-8", errors="ignore")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    if line:
                        self.message_received.emit(json.loads(line))
        except OSError as exc:
            if self._running:
                self.disconnected.emit(str(exc))
                return
        if self._running:
            self.disconnected.emit("การเชื่อมต่อถูกตัด")

    def stop(self):
        self._running = False
        try:
            self.sock.close()
        except OSError:
            pass


class PaipongOnlineApp(QWidget):
    """PyQt6 Online Client (with built-in optional Host Room button)."""

    def __init__(self):
        super().__init__()
        self.sock: Optional[socket.socket] = None
        self.reader: Optional[SocketReaderThread] = None
        self.local_server: Optional[PaipongRoomServer] = None
        self.state: Optional[dict] = None
        self.last_winner_shown: Optional[str] = None
        self.initUI()
        self.setStyleSheet("""
            QWidget { background-color: #1B4332; color: #F8F9FA; font-family: Tahoma, Arial, sans-serif; font-size: 13px; }
            QPushButton { background-color: #2D6A4F; color: white; border-radius: 8px; padding: 7px 12px; font-weight: bold; }
            QPushButton:hover:enabled { background-color: #40916C; }
            QPushButton:disabled { background-color: #3A5A40; color: #A3B18A; }
            QLineEdit, QComboBox { background-color: #081C15; color: white; border: 1px solid #52B788; border-radius: 6px; padding: 5px 8px; }
            QTextEdit { background-color: #081C15; color: #D8F3DC; border: 1px solid #40916C; border-radius: 8px; padding: 6px; }
        """)

    def initUI(self):
        self.setWindowTitle("ไพ่ผ่องไทย ออนไลน์ (16:9 Mobile Landscape)")
        self.resize(1280, 720)
        self.setMinimumSize(960, 540)
        self.mainLayout = QVBoxLayout()
        self.mainLayout.setContentsMargins(10, 8, 10, 8)
        self.mainLayout.setSpacing(6)

        # --- Connection Bar ---
        connBar = QHBoxLayout()
        connBar.addWidget(QLabel("ชื่อ:"))
        self.nameInput = QLineEdit("ผู้เล่น 1")
        self.nameInput.setFixedWidth(110)
        connBar.addWidget(self.nameInput)

        connBar.addWidget(QLabel("Host:"))
        self.hostInput = QLineEdit("127.0.0.1")
        self.hostInput.setFixedWidth(120)
        connBar.addWidget(self.hostInput)

        connBar.addWidget(QLabel("Port:"))
        self.portInput = QLineEdit("5555")
        self.portInput.setFixedWidth(65)
        connBar.addWidget(self.portInput)

        self.hostRoomBtn = QPushButton("สร้างห้อง (Host + บอท)")
        self.hostRoomBtn.setStyleSheet("background-color: #B45309; color: white;")
        self.hostRoomBtn.clicked.connect(self.hostAndJoin)
        connBar.addWidget(self.hostRoomBtn)

        self.connectBtn = QPushButton("เชื่อมต่อเข้าห้อง")
        self.connectBtn.setStyleSheet("background-color: #1D4ED8; color: white;")
        self.connectBtn.clicked.connect(self.connectToServer)
        connBar.addWidget(self.connectBtn)

        connBar.addStretch()

        connBar.addWidget(QLabel("ขนาดห้อง:"))
        self.playerCountCombo = QComboBox()
        self.playerCountCombo.addItems(["4 คน", "5 คน", "6 คน", "7 คน"])
        self.playerCountCombo.setCurrentText("6 คน")
        connBar.addWidget(self.playerCountCombo)

        connBar.addWidget(QLabel("เก็ง:"))
        self.gengCombo = QComboBox()
        self.gengCombo.addItems(GENG_ELIGIBLE_FACES)
        self.gengCombo.currentTextChanged.connect(self.onGengChanged)
        connBar.addWidget(self.gengCombo)

        self.kheowWanCheck = QCheckBox("เขียวหวาน")
        self.kheowWanCheck.setChecked(True)
        connBar.addWidget(self.kheowWanCheck)

        self.startRoundBtn = QPushButton("เริ่มเกมใหม่")
        self.startRoundBtn.setStyleSheet("background-color: #D97706; color: white;")
        self.startRoundBtn.setEnabled(False)
        self.startRoundBtn.clicked.connect(self.sendStartRound)
        connBar.addWidget(self.startRoundBtn)

        self.mainLayout.addLayout(connBar)

        # --- Seats Grid ---
        self.seatsLayout = QGridLayout()
        self.mainLayout.addLayout(self.seatsLayout)

        # --- Table Center ---
        centerLayout = QHBoxLayout()
        tableFrame = QFrame()
        tableFrame.setStyleSheet("QFrame { background-color: #2D6A4F; border: 2px solid #74C69D; border-radius: 12px; padding: 10px; }")
        tableInner = QVBoxLayout(tableFrame)

        self.statusLabel = QLabel("กด 'สร้างห้อง (Host + บอท)' หรือ 'เชื่อมต่อเข้าห้อง' เพื่อเริ่มเล่นออนไลน์")
        self.statusLabel.setFont(QFont("Tahoma", 13, QFont.Weight.Bold))
        self.statusLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tableInner.addWidget(self.statusLabel)

        pileRow = QHBoxLayout()
        pileRow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.deckLabel = QLabel("กองจั่ว\n-")
        self.deckLabel.setFixedSize(96, 150)
        self.deckLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.deckLabel.setStyleSheet("background-color: #1B4332; border: 2px dashed #95D5B2; border-radius: 8px; font-weight: bold;")
        pileRow.addWidget(self.deckLabel)

        self.discardContainer = QHBoxLayout()
        pileRow.addLayout(self.discardContainer)

        btnCol = QVBoxLayout()
        btnCol.setSpacing(6)
        self.pickBtn = QPushButton("เก็บไพ่ที่ตี")
        self.pickBtn.setMinimumHeight(40)
        self.pickBtn.setEnabled(False)
        self.pickBtn.clicked.connect(lambda: self.sendAction({"action": "PICK_DISCARD"}))
        btnCol.addWidget(self.pickBtn)

        self.drawBtn = QPushButton("จั่วไพ่จากกอง")
        self.drawBtn.setMinimumHeight(40)
        self.drawBtn.setEnabled(False)
        self.drawBtn.clicked.connect(lambda: self.sendAction({"action": "DRAW"}))
        btnCol.addWidget(self.drawBtn)

        self.pongBtn = QPushButton("ผ่อง (ตอง)!")
        self.pongBtn.setMinimumHeight(40)
        self.pongBtn.setStyleSheet("background-color: #B91C1C; color: white;")
        self.pongBtn.setVisible(False)
        self.pongBtn.clicked.connect(lambda: self.sendAction({"action": "ACCEPT_PONG"}))
        btnCol.addWidget(self.pongBtn)

        self.passPongBtn = QPushButton("ไม่ผ่อง")
        self.passPongBtn.setMinimumHeight(36)
        self.passPongBtn.setVisible(False)
        self.passPongBtn.clicked.connect(lambda: self.sendAction({"action": "DECLINE_PONG"}))
        btnCol.addWidget(self.passPongBtn)

        pileRow.addLayout(btnCol)
        tableInner.addLayout(pileRow)
        centerLayout.addWidget(tableFrame, stretch=3)

        rightPanel = QVBoxLayout()
        rightPanel.setSpacing(4)
        self.meldsLayout = QHBoxLayout()
        self.meldsLayout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        rightPanel.addLayout(self.meldsLayout)

        self.logBox = QTextEdit()
        self.logBox.setReadOnly(True)
        self.logBox.setMinimumWidth(300)
        rightPanel.addWidget(self.logBox, stretch=1)
        centerLayout.addLayout(rightPanel, stretch=2)
        self.mainLayout.addLayout(centerLayout, stretch=1)

        # --- My Hand (16:9 Horizontal Scroll) ---
        self.handSummaryLabel = QLabel("ไพ่บนมือของคุณ:")
        self.handSummaryLabel.setFont(QFont("Tahoma", 10, QFont.Weight.Bold))
        self.mainLayout.addWidget(self.handSummaryLabel)

        handScroll = QScrollArea()
        handScroll.setWidgetResizable(True)
        handScroll.setFixedHeight(210)
        handScroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        handContainer = QWidget()
        self.handLayout = QHBoxLayout(handContainer)
        self.handLayout.setContentsMargins(0, 0, 0, 0)
        self.handLayout.setSpacing(6)
        self.handLayout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        handScroll.setWidget(handContainer)
        self.mainLayout.addWidget(handScroll)

        self.setLayout(self.mainLayout)

    def clearLayout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self.clearLayout(item.layout())
                item.layout().deleteLater()

    def hostAndJoin(self):
        if self.local_server is None:
            port = int(self.portInput.text().strip() or "5555")
            size = int(self.playerCountCombo.currentText().split()[0])
            self.local_server = PaipongRoomServer(host="0.0.0.0", port=port, max_players=size)
            actual_port = self.local_server.start()
            self.hostInput.setText("127.0.0.1")
            self.portInput.setText(str(actual_port))
            self.hostRoomBtn.setEnabled(False)
        self.connectToServer()

    def connectToServer(self):
        if self.sock is not None:
            return
        host = self.hostInput.text().strip()
        port = int(self.portInput.text().strip() or "5555")
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.connect((host, port))
        except OSError as exc:
            QMessageBox.warning(self, "เชื่อมต่อไม่สำเร็จ", f"ไม่สามารถเชื่อมต่อไปยัง {host}:{port}\n{exc}")
            return

        self.sock = sock
        self.reader = SocketReaderThread(sock)
        self.reader.message_received.connect(self.onMessage)
        self.reader.disconnected.connect(self.onDisconnected)
        self.reader.start()

        self.connectBtn.setEnabled(False)
        self.startRoundBtn.setEnabled(True)
        self.sendAction({
            "action": "JOIN",
            "name": self.nameInput.text().strip() or "ผู้เล่น",
            "geng_face": self.gengCombo.currentText(),
        })

    def sendAction(self, payload: dict):
        if not self.sock:
            return
        try:
            self.sock.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        except OSError as exc:
            self.onDisconnected(str(exc))

    def sendStartRound(self):
        self.last_winner_shown = None
        self.sendAction({
            "action": "START_ROUND",
            "max_players": int(self.playerCountCombo.currentText().split()[0]),
            "allow_kheow_wan": self.kheowWanCheck.isChecked(),
        })

    def onGengChanged(self, face: str):
        if self.sock:
            self.sendAction({"action": "SET_GENG", "geng_face": face})

    def onDisconnected(self, reason: str):
        self.sock = None
        self.connectBtn.setEnabled(True)
        self.startRoundBtn.setEnabled(False)
        self.statusLabel.setText(f"ตัดการเชื่อมต่อ: {reason}")

    def onMessage(self, msg: dict):
        if msg.get("type") == "ERROR":
            QMessageBox.warning(self, "แจ้งเตือน", msg.get("message", "เกิดข้อผิดพลาด"))
            return
        if msg.get("type") == "STATE":
            self.state = msg
            self.refreshUI()

    def refreshUI(self):
        st = self.state
        if not st:
            return

        my_seat = st["your_seat"]
        phase = st["phase"]
        cur_turn = st["current_turn"]
        seats = st["seats"]

        # Seats
        self.clearLayout(self.seatsLayout)
        for s in seats:
            idx = s["index"]
            is_me = idx == my_seat
            is_turn = (idx == cur_turn and phase not in ("LOBBY", "ROUND_OVER"))
            role = "คุณ (ออนไลน์)" if is_me else ("ออนไลน์" if s["is_human"] else "🤖 บอท")
            lbl = QLabel(
                f"{s['name']} [{role}]\n"
                f"ไพ่: {s['hand_count']} | ผ่อง: {len(s['pong_melds'])} | คะแนน: {s['score']}"
            )
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            border = "3px solid #FFD700" if is_turn else ("2px solid #00B4D8" if is_me else "1px solid #52B788")
            bg = "#40916C" if is_turn else "#081C15"
            lbl.setStyleSheet(f"background-color: {bg}; border: {border}; border-radius: 8px; padding: 6px;")
            self.seatsLayout.addWidget(lbl, 0, idx)

        # Center
        self.deckLabel.setText(f"กองจั่ว\nเหลือ {st['deck_count']} ใบ")
        self.clearLayout(self.discardContainer)
        last_d = dict_to_card(st["last_discard"])
        if last_d:
            self.discardContainer.addWidget(OnlineCardWidget(last_d, clickable=False))
        else:
            ph = QLabel("ไพ่ที่ตีล่าสุด\n(ว่าง)")
            ph.setFixedSize(110, 126)
            ph.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ph.setStyleSheet("background-color: #081C15; border: 2px solid #52B788; border-radius: 8px;")
            self.discardContainer.addWidget(ph)

        # My melds & hand
        my_seat_info = seats[my_seat]
        self.clearLayout(self.meldsLayout)
        if not my_seat_info["pong_melds"]:
            self.meldsLayout.addWidget(QLabel("ไพ่ที่ผ่องแล้ว: (ไม่มี)"))
        else:
            for meld in my_seat_info["pong_melds"]:
                m_lbl = QLabel(" | ".join(c["face"] for c in meld))
                m_lbl.setStyleSheet("background-color: #081C15; border: 2px solid #FFD700; border-radius: 6px; padding: 6px;")
                self.meldsLayout.addWidget(m_lbl)

        my_hand = [dict_to_card(d) for d in st["my_hand"]]
        pending_pong = dict_to_card(st["pending_pong_card"])
        can_discard = (cur_turn == my_seat and phase in ("DEALER_DISCARD", "MUST_DISCARD") and pending_pong is None)

        self.clearLayout(self.handLayout)
        for c in my_hand:
            cw = OnlineCardWidget(c, clickable=can_discard, is_geng=(c.face == my_seat_info["geng_face"]))
            if can_discard:
                cw.clicked.connect(lambda checked, cid=c.id: self.sendAction({"action": "DISCARD", "card_id": cid}))
            self.handLayout.addWidget(cw)

        summary = analyze_hand_summary(my_hand, [[dict_to_card(x) for x in m] for m in my_seat_info["pong_melds"]])
        self.handSummaryLabel.setText(
            f"ไพ่บนมือ ({len(my_hand)} ใบ | เก็ง: {my_seat_info['geng_face']}) — "
            f"{summary['tongs']} ตอง, {summary['sians']} เศียร, {summary['pairs']} คู่"
        )

        # Buttons & Status
        is_my_turn = (cur_turn == my_seat)
        self.pickBtn.setEnabled(is_my_turn and phase == "TURN_ACTION" and last_d is not None and pending_pong is None)
        self.drawBtn.setEnabled(is_my_turn and phase == "TURN_ACTION" and pending_pong is None)
        self.pongBtn.setVisible(pending_pong is not None)
        self.passPongBtn.setVisible(pending_pong is not None)

        if pending_pong is not None:
            self.statusLabel.setText(f"มีไพ่ [{pending_pong.face}] จั่วขึ้นมา! ต้องการ 'ผ่อง (ตอง)' หรือไม่?")
        elif phase == "LOBBY":
            online_cnt = sum(1 for s in seats if s["is_human"])
            self.statusLabel.setText(f"ห้องรอ: ออนไลน์ {online_cnt} คน + บอท {len(seats) - online_cnt} ตัว — กด 'เริ่มเกมใหม่' ได้เลย")
        elif phase == "ROUND_OVER":
            w = st["winner"]
            if w:
                self.statusLabel.setText(f"🎉 จบรอบ! {w['player_name']} ชนะ ({w['win_name']})")
                win_key = f"{w['player_index']}:{w['win_name']}:{w['score']}"
                if self.last_winner_shown != win_key:
                    self.last_winner_shown = win_key
                    QMessageBox.information(self, "มีผู้ชนะ!", f"{w['player_name']} ชนะด้วย {w['win_name']} (+{w['rank']} แต้ม)")
            else:
                self.statusLabel.setText("จบรอบ! ไพ่หมดกอง (เสมอ)")
        elif is_my_turn:
            self.statusLabel.setText("ตาของคุณ — เลือกตีไพ่" if can_discard else "ตาของคุณ — เลือก 'เก็บไพ่ที่ตี' หรือ 'จั่วไพ่จากกอง'")
        else:
            self.statusLabel.setText(f"กำลังรอ {seats[cur_turn]['name']} เล่น...")

        self.logBox.setPlainText("\n".join(st["logs"]))
        self.logBox.verticalScrollBar().setValue(self.logBox.verticalScrollBar().maximum())

    def closeEvent(self, event):
        if self.reader:
            self.reader.stop()
        if self.local_server:
            self.local_server.stop()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    win = PaipongOnlineApp()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
