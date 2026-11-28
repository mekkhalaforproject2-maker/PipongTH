import json
import os
import random
import sys
from typing import Optional
from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QComboBox,
    QCheckBox,
    QTextEdit,
    QFrame,
    QMessageBox,
    QScrollArea,
)
from PyQt6.QtCore import Qt, QTimer, QSize
from PyQt6.QtGui import QFont, QIcon, QPixmap

from paipong_engine import (
    Card,
    GENG_ELIGIBLE_FACES,
    PaipongGame,
    Player,
    WinResult,
    analyze_hand_summary,
)


class CardWidget(QPushButton):
    """Visual representation of a Thai Paipong card using enhanced card images."""

    def __init__(self, card: Card, clickable: bool = True, is_geng: bool = False, is_recommended: bool = False):
        super().__init__()
        self.card = card
        self.setFixedSize(56, 192)
        self.setEnabled(clickable)
        tip = f"{card.face} ({card.family})"
        if is_geng:
            tip += " ★ เก็ง"
        if is_recommended:
            tip += " 💡 แนะนำให้ตีใบนี้"
        self.setToolTip(tip)

        img_path = os.path.join(os.path.dirname(__file__), "paipong_cards", f"{card.face}.png")
        if os.path.exists(img_path):
            pixmap = QPixmap(img_path).scaled(44, 178, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.setIcon(QIcon(pixmap))
            self.setIconSize(QSize(44, 178))
        else:
            geng_tag = "\n★ เก็ง" if is_geng else ""
            self.setText(f"[{card.rank}]\n{card.face}\n({card.family}){geng_tag}")
            self.setFont(QFont("Tahoma", 9, QFont.Weight.Bold))

        if is_recommended:
            border_color = "#00B4D8"
            border_width = "4px"
        elif is_geng:
            border_color = "#FFD700"
            border_width = "3px"
        else:
            border_color = card.color
            border_width = "2px"
        bg_color = "#E0F7FA" if is_recommended else ("#FFFFFF" if clickable else "#F3F4F6")
        hover_bg = "#FFF3CD"
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {bg_color};
                color: {card.color};
                border: {border_width} solid {border_color};
                border-radius: 8px;
                padding: 4px;
                text-align: center;
            }}
            QPushButton:hover:enabled {{
                background-color: {hover_bg};
                border: 3px solid #FF6F00;
            }}
            QPushButton:disabled {{
                color: #555555;
                border: 2px solid #BDBDBD;
            }}
        """)


SAVE_FILE = os.path.join(os.path.dirname(__file__), "paipong_saves.json")


class PaipongApp(QWidget):
    """PyQt6 GUI for playing Thai Paipong (ไพ่ผ่องไทย)."""

    def __init__(self):
        super().__init__()
        self.game: Optional[PaipongGame] = None
        self.pending_pong_card: Optional[Card] = None
        self.pending_drawer_index: Optional[int] = None
        self.profiles = self.loadProfiles()
        self.current_profile_name = "Player1"
        self.profile_chips = self.profiles.get(self.current_profile_name, {}).get("chips", 1000)
        self.profile_score = self.profiles.get(self.current_profile_name, {}).get("score", 0)
        self.profile_wins = self.profiles.get(self.current_profile_name, {}).get("wins", 0)
        self.profile_games = self.profiles.get(self.current_profile_name, {}).get("games", 0)
        self.initUI()
        self.setStyleSheet("""
            QWidget {
                background-color: #1B4332;
                color: #F8F9FA;
                font-family: Tahoma, Arial, sans-serif;
                font-size: 13px;
            }
            QLabel {
                color: #F8F9FA;
            }
            QPushButton {
                background-color: #2D6A4F;
                color: white;
                border-radius: 8px;
                padding: 8px 14px;
                font-weight: bold;
            }
            QPushButton:hover:enabled {
                background-color: #40916C;
            }
            QPushButton:disabled {
                background-color: #3A5A40;
                color: #A3B18A;
            }
            QComboBox {
                background-color: #2D6A4F;
                color: white;
                border-radius: 6px;
                padding: 5px 10px;
            }
            QTextEdit {
                background-color: #081C15;
                color: #D8F3DC;
                border: 1px solid #40916C;
                border-radius: 8px;
                padding: 6px;
            }
        """)

    def initUI(self):
        self.setWindowTitle("เกมไพ่ผ่องไทย (16:9 Mobile Landscape)")
        self.resize(1280, 720)
        self.setMinimumSize(960, 540)

        self.mainLayout = QVBoxLayout()
        self.mainLayout.setContentsMargins(10, 8, 10, 8)
        self.mainLayout.setSpacing(6)

        # --- Top Bar: Profile, Settings & New Round ---
        topBar = QHBoxLayout()
        topBar.addWidget(QLabel("ชื่อ:"))
        self.profileInput = QLineEdit(self.current_profile_name)
        self.profileInput.setFixedWidth(95)
        self.profileInput.setStyleSheet("background-color: #081C15; color: white; border: 1px solid #52B788; border-radius: 5px; padding: 4px;")
        topBar.addWidget(self.profileInput)

        self.loadProfileBtn = QPushButton("โหลดเซฟ")
        self.loadProfileBtn.clicked.connect(self.switchProfile)
        topBar.addWidget(self.loadProfileBtn)

        self.refillBtn = QPushButton("เติมชิป +1000")
        self.refillBtn.clicked.connect(self.refillChips)
        topBar.addWidget(self.refillBtn)

        topBar.addStretch()

        topBar.addWidget(QLabel("ผู้เล่น:"))
        self.playerCountCombo = QComboBox()
        self.playerCountCombo.addItems(["4 คน", "5 คน", "6 คน", "7 คน"])
        self.playerCountCombo.setCurrentText("6 คน")
        topBar.addWidget(self.playerCountCombo)

        topBar.addWidget(QLabel("เดิมพัน:"))
        self.betCombo = QComboBox()
        self.betCombo.addItems(["10", "20", "50", "100"])
        topBar.addWidget(self.betCombo)

        topBar.addWidget(QLabel("เก็ง:"))
        self.gengCombo = QComboBox()
        self.gengCombo.addItems(GENG_ELIGIBLE_FACES)
        topBar.addWidget(self.gengCombo)

        self.kheowWanCheck = QCheckBox("เขียวหวาน")
        self.kheowWanCheck.setChecked(True)
        topBar.addWidget(self.kheowWanCheck)

        self.tutorialCheck = QCheckBox("สอนเล่น")
        self.tutorialCheck.setChecked(True)
        self.tutorialCheck.stateChanged.connect(self.refreshUI)
        topBar.addWidget(self.tutorialCheck)

        self.newGameBtn = QPushButton("เริ่มเกมใหม่")
        self.newGameBtn.setStyleSheet("background-color: #D97706; color: white;")
        self.newGameBtn.clicked.connect(self.startNewGame)
        topBar.addWidget(self.newGameBtn)

        self.helpBtn = QPushButton("วิธีเล่น")
        self.helpBtn.setStyleSheet("background-color: #1D4ED8; color: white;")
        self.helpBtn.clicked.connect(self.showRulesDialog)
        topBar.addWidget(self.helpBtn)

        self.mainLayout.addLayout(topBar)

        # --- Opponents Row ---
        self.opponentsLayout = QGridLayout()
        self.mainLayout.addLayout(self.opponentsLayout)

        # --- Center Table: Deck, Last Discard, Action Buttons, Log ---
        centerLayout = QHBoxLayout()

        tableFrame = QFrame()
        tableFrame.setStyleSheet(
            "QFrame { background-color: #2D6A4F; border: 2px solid #74C69D; border-radius: 12px; padding: 10px; }"
        )
        tableInner = QVBoxLayout(tableFrame)

        self.statusLabel = QLabel("กด 'เริ่มเกมใหม่ / แจกไพ่' เพื่อเริ่มเล่น")
        self.statusLabel.setFont(QFont("Tahoma", 13, QFont.Weight.Bold))
        self.statusLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tableInner.addWidget(self.statusLabel)

        pileRow = QHBoxLayout()
        pileRow.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.deckLabel = QPushButton("กองจั่ว\n120 ใบ")
        self.deckLabel.setFixedSize(96, 150)
        self.deckLabel.setEnabled(False)
        self.deckLabel.clicked.connect(self.humanDrawCard)
        self.deckLabel.setStyleSheet("""
            QPushButton {
                background-color: #1B4332; border: 2px dashed #95D5B2; border-radius: 8px; font-weight: bold; color: #F8F9FA;
            }
            QPushButton:enabled {
                border: 2px solid #FFD166;
            }
            QPushButton:hover:enabled {
                background-color: #245742;
            }
        """)
        pileRow.addWidget(self.deckLabel)

        self.discardContainer = QHBoxLayout()
        self.discardPlaceholder = QLabel("ไพ่ที่ตีล่าสุด\n(ว่าง)")
        self.discardPlaceholder.setFixedSize(96, 150)
        self.discardPlaceholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.discardPlaceholder.setStyleSheet(
            "background-color: #081C15; border: 2px solid #52B788; border-radius: 8px;"
        )
        self.discardContainer.addWidget(self.discardPlaceholder)
        pileRow.addLayout(self.discardContainer)

        # Touch-friendly vertical action buttons right beside the piles (16:9 landscape)
        btnCol = QVBoxLayout()
        btnCol.setSpacing(6)

        self.pickBtn = QPushButton("เก็บไพ่ที่ตี")
        self.pickBtn.setMinimumHeight(40)
        self.pickBtn.clicked.connect(self.humanPickDiscard)
        self.pickBtn.setEnabled(False)
        btnCol.addWidget(self.pickBtn)

        self.drawBtn = QPushButton("จั่วไพ่จากกอง")
        self.drawBtn.setMinimumHeight(40)
        self.drawBtn.clicked.connect(self.humanDrawCard)
        self.drawBtn.setEnabled(False)
        btnCol.addWidget(self.drawBtn)

        self.pongBtn = QPushButton("ผ่อง (ตอง)!")
        self.pongBtn.setMinimumHeight(40)
        self.pongBtn.setStyleSheet("background-color: #B91C1C; color: white;")
        self.pongBtn.clicked.connect(self.humanAcceptPong)
        self.pongBtn.setVisible(False)
        btnCol.addWidget(self.pongBtn)

        self.passPongBtn = QPushButton("ไม่ผ่อง")
        self.passPongBtn.setMinimumHeight(36)
        self.passPongBtn.clicked.connect(self.humanDeclinePong)
        self.passPongBtn.setVisible(False)
        btnCol.addWidget(self.passPongBtn)

        pileRow.addLayout(btnCol)
        tableInner.addLayout(pileRow)
        centerLayout.addWidget(tableFrame, stretch=3)

        # Right side panel: Melds + Log (saves vertical height for 16:9)
        rightPanel = QVBoxLayout()
        rightPanel.setSpacing(4)
        self.meldsTitle = QLabel("ไพ่ที่ผ่องแล้ว (ตอง):")
        self.meldsTitle.setFont(QFont("Tahoma", 10, QFont.Weight.Bold))
        rightPanel.addWidget(self.meldsTitle)

        self.meldsLayout = QHBoxLayout()
        self.meldsLayout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        rightPanel.addLayout(self.meldsLayout)

        self.logBox = QTextEdit()
        self.logBox.setReadOnly(True)
        self.logBox.setMinimumWidth(300)
        rightPanel.addWidget(self.logBox, stretch=1)

        centerLayout.addLayout(rightPanel, stretch=2)
        self.mainLayout.addLayout(centerLayout, stretch=1)

        # --- Human Hand (Horizontal ScrollArea for mobile 16:9) ---
        self.tutorialLabel = QLabel("")
        self.tutorialLabel.setWordWrap(True)
        self.tutorialLabel.setStyleSheet(
            "background-color: #0B3B59; color: #E0F7FA; border: 2px solid #00B4D8; "
            "border-radius: 8px; padding: 6px; font-weight: bold;"
        )
        self.mainLayout.addWidget(self.tutorialLabel)

        self.handTitle = QLabel("ไพ่บนมือของคุณ (คลิกที่ไพ่เพื่อ 'ตี' เมื่อถึงตาต้องทิ้งไพ่):")
        self.handTitle.setFont(QFont("Tahoma", 10, QFont.Weight.Bold))
        self.mainLayout.addWidget(self.handTitle)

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

    def loadProfiles(self) -> dict:
        if os.path.exists(SAVE_FILE):
            try:
                with open(SAVE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, json.JSONDecodeError):
                return {}
        return {}

    def saveCurrentProfile(self):
        if self.game:
            human = self.game.players[self.game.human_index]
            self.profile_chips = human.chips
            self.profile_score = human.score
        self.profiles[self.current_profile_name] = {
            "chips": self.profile_chips,
            "score": self.profile_score,
            "wins": self.profile_wins,
            "games": self.profile_games,
        }
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(self.profiles, f, ensure_ascii=False, indent=2)

    def switchProfile(self):
        name = self.profileInput.text().strip() or "Player1"
        self.current_profile_name = name
        data = self.profiles.get(name, {"chips": 1000, "score": 0, "wins": 0, "games": 0})
        self.profile_chips = int(data.get("chips", 1000))
        self.profile_score = int(data.get("score", 0))
        self.profile_wins = int(data.get("wins", 0))
        self.profile_games = int(data.get("games", 0))
        if self.game:
            human = self.game.players[self.game.human_index]
            human.chips = self.profile_chips
            human.score = self.profile_score
            self.refreshUI()
        QMessageBox.information(
            self,
            "โหลดโปรไฟล์",
            f"โปรไฟล์: {name}\n💰 ชิป: {self.profile_chips:,}\n🏆 ชนะ: {self.profile_wins}/{self.profile_games} รอบ | คะแนน: {self.profile_score}",
        )

    def refillChips(self):
        self.profile_chips += 1000
        if self.game:
            self.game.players[self.game.human_index].chips = self.profile_chips
        self.saveCurrentProfile()
        self.refreshUI()

    def startNewGame(self):
        self.current_profile_name = self.profileInput.text().strip() or self.current_profile_name
        num_players = int(self.playerCountCombo.currentText().split()[0])
        base_bet = int(self.betCombo.currentText())
        human_geng = self.gengCombo.currentText()
        allow_kw = self.kheowWanCheck.isChecked()

        old_scores = [p.score for p in self.game.players] if (self.game and len(self.game.players) == num_players) else None
        old_chips = [p.chips for p in self.game.players] if (self.game and len(self.game.players) == num_players) else None
        self.game = PaipongGame(num_players=num_players, allow_kheow_wan=allow_kw, human_index=0, base_bet=base_bet)
        if old_scores and old_chips:
            for p, sc, ch in zip(self.game.players, old_scores, old_chips):
                p.score = sc
                p.chips = ch
        self.game.players[0].chips = self.profile_chips
        self.game.players[0].score = self.profile_score

        self.pending_pong_card = None
        self.pending_drawer_index = None
        self.game.start_round(human_geng=human_geng)
        if self.game.phase == "ROUND_OVER" and self.game.winner:
            self.recordRoundOutcome(self.game.winner[0])
        self.refreshUI()
        self.scheduleNextStep()

    def refreshUI(self):
        if not self.game:
            return

        # 1. Opponents
        self.clearLayout(self.opponentsLayout)
        for idx, p in enumerate(self.game.players):
            if p.is_human:
                continue
            is_turn = (self.game.current_turn == idx and self.game.phase != "ROUND_OVER")
            box = QLabel(
                f"{p.name}\n"
                f"บนมือ: {len(p.hand)} | ผ่อง: {len(p.pong_melds)}\n"
                f"เก็ง: {p.geng_face} | 💰 {p.chips:,}"
            )
            box.setAlignment(Qt.AlignmentFlag.AlignCenter)
            border = "3px solid #FFD700" if is_turn else "1px solid #52B788"
            bg = "#40916C" if is_turn else "#081C15"
            box.setStyleSheet(
                f"background-color: {bg}; border: {border}; border-radius: 8px; padding: 6px;"
            )
            self.opponentsLayout.addWidget(box, 0, idx - 1)

        # 2. Deck & Last Discard (clickable when it's human's TURN_ACTION)
        human = self.game.players[self.game.human_index]
        is_human_turn = self.game.current_turn == human.index
        can_draw_deck = is_human_turn and self.game.phase == "TURN_ACTION" and self.pending_pong_card is None
        can_pick_discard = can_draw_deck and self.game.last_discard is not None

        self.deckLabel.setText(f"กองจั่ว\nเหลือ {len(self.game.deck)} ใบ")
        self.deckLabel.setEnabled(can_draw_deck)
        self.clearLayout(self.discardContainer)
        if self.game.last_discard:
            cw = CardWidget(self.game.last_discard, clickable=can_pick_discard)
            if can_pick_discard:
                cw.clicked.connect(self.humanPickDiscard)
            self.discardContainer.addWidget(cw)
        else:
            lbl = QLabel("ไพ่ที่ตีล่าสุด\n(ว่าง)")
            lbl.setFixedSize(110, 126)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet("background-color: #081C15; border: 2px solid #52B788; border-radius: 8px;")
            self.discardContainer.addWidget(lbl)

        # 3. Human Melds
        self.clearLayout(self.meldsLayout)
        if not human.pong_melds:
            self.meldsLayout.addWidget(QLabel("  (ยังไม่มีไพ่ผ่อง)"))
        else:
            for meld in human.pong_melds:
                meld_lbl = QLabel(" | ".join(c.face for c in meld))
                meld_lbl.setStyleSheet(
                    "background-color: #081C15; border: 2px solid #FFD700; border-radius: 6px; padding: 6px; font-weight: bold;"
                )
                self.meldsLayout.addWidget(meld_lbl)

        # 4. Human Hand & Tutorial Coach
        self.clearLayout(self.handLayout)
        can_discard = (
            self.game.current_turn == human.index
            and self.game.phase in ("DEALER_DISCARD", "MUST_DISCARD")
            and self.pending_pong_card is None
        )
        tutorial_on = self.tutorialCheck.isChecked()
        rec_discard_id = None
        if tutorial_on and can_discard and human.hand:
            rec_card = self.game.choose_ai_discard(human)
            rec_discard_id = rec_card.id

        for card in human.hand:
            cw = CardWidget(
                card,
                clickable=can_discard,
                is_geng=(card.face == human.geng_face),
                is_recommended=(card.id == rec_discard_id),
            )
            if can_discard:
                cw.clicked.connect(lambda checked, cid=card.id: self.humanDiscardCard(cid))
            self.handLayout.addWidget(cw)

        self.updateTutorialHint(human, can_discard, rec_discard_id)

        # 5. Buttons & Status
        is_human_turn = self.game.current_turn == human.index
        self.pickBtn.setEnabled(
            is_human_turn
            and self.game.phase == "TURN_ACTION"
            and self.game.last_discard is not None
            and self.pending_pong_card is None
        )
        self.drawBtn.setEnabled(
            is_human_turn
            and self.game.phase == "TURN_ACTION"
            and self.pending_pong_card is None
        )
        self.pongBtn.setVisible(self.pending_pong_card is not None)
        self.passPongBtn.setVisible(self.pending_pong_card is not None)

        if self.pending_pong_card is not None:
            self.statusLabel.setText(f"มีไพ่ [{self.pending_pong_card.face}] จั่วขึ้นมา! คุณต้องการ 'ผ่อง' เป็นตองหรือไม่?")
        elif self.game.phase == "ROUND_OVER":
            if self.game.winner:
                wp, wr = self.game.winner
                self.statusLabel.setText(f"🎉 จบรอบ! {wp.name} ชนะด้วย {wr.name} (ไพ่ {wr.winning_card.face})")
            else:
                self.statusLabel.setText("จบรอบ! ไพ่หมดกอง (เสมอ)")
        elif is_human_turn:
            if self.game.phase in ("DEALER_DISCARD", "MUST_DISCARD"):
                self.statusLabel.setText(f"ตาของคุณ ({human.name}) — กรุณาคลิกเลือกไพ่ 1 ใบเพื่อ 'ตี' ทิ้ง")
            else:
                self.statusLabel.setText(f"ตาของคุณ ({human.name}) — เลือก 'เก็บไพ่ที่ตี' หรือ 'จั่วไพ่จากกอง'")
        else:
            cur_p = self.game.players[self.game.current_turn]
            self.statusLabel.setText(f"กำลังรอ {cur_p.name} เล่น...")

        self.handTitle.setText(
            f"ไพ่บนมือของคุณ [{self.current_profile_name}] ({len(human.hand)} ใบ | เก็ง: {human.geng_face} | 💰 {human.chips:,} ชิป | คะแนน: {human.score}):"
        )

        # 6. Log
        self.logBox.setPlainText("\n".join(self.game.logs))
        self.logBox.verticalScrollBar().setValue(self.logBox.verticalScrollBar().maximum())

    def updateTutorialHint(self, human: Player, can_discard: bool, rec_discard_id: Optional[int]):
        """Updates the live Tutorial Mode coach banner."""
        if not self.tutorialCheck.isChecked() or not self.game:
            self.tutorialLabel.setVisible(False)
            return

        self.tutorialLabel.setVisible(True)
        summary = analyze_hand_summary(human.hand, human.pong_melds)
        hand_stat = (
            f"📊 มือของคุณ: {summary['tongs']} ตอง | {summary['sians']} เศียร | {summary['pairs']} คู่"
        )

        if self.pending_pong_card is not None:
            hint = (
                f"💡 โหมดสอนเล่น: มีไพ่ [{self.pending_pong_card.face}] จั่วขึ้นมา ตรงกับไพ่คู่ในมือของคุณ!\n"
                f"แนะนำให้กด 'ผ่อง (ตอง)!' เพื่อรวมเป็นชุดตอง 3 ใบทันที แล้วค่อยตีไพ่ที่ไม่ใช้ทิ้ง 1 ใบ"
            )
        elif self.game.phase == "ROUND_OVER":
            hint = "💡 โหมดสอนเล่น: จบรอบแล้ว! กด 'เริ่มเกมใหม่ / แจกไพ่' เพื่อฝึกเล่นรอบถัดไป"
        elif self.game.current_turn != human.index:
            hint = f"{hand_stat}  —  ⏳ รอผู้เล่นอื่นเล่น (สังเกตไพ่ที่ตีและจั่วเพื่อดูว่ามีโอกาสผ่องหรือกินหรือไม่)"
        elif can_discard and rec_discard_id is not None:
            rec_card = next(c for c in human.hand if c.id == rec_discard_id)
            hint = (
                f"{hand_stat}\n"
                f"💡 แนะนำ: คลิกตีไพ่กรอบสีฟ้า [{rec_card.face}] ทิ้ง (เป็นใบที่เข้าชุดยากที่สุดในมือตอนนี้)"
            )
        elif self.game.phase == "TURN_ACTION":
            last_c = self.game.last_discard
            if last_c and self.game.should_ai_pick_discard(human, last_c):
                hint = (
                    f"{hand_stat}\n"
                    f"💡 แนะนำ: กด 'เก็บไพ่ที่ตี' เพราะ [{last_c.face}] ช่วยเข้าชุด ตอง/เศียร หรือคู่เก็งในมือคุณ!"
                )
            else:
                hint = (
                    f"{hand_stat}\n"
                    f"💡 แนะนำ: กด 'จั่วไพ่จากกอง' (ไพ่ที่ตีล่าสุดยังไม่ช่วยให้ครบชุด)"
                )
        else:
            hint = hand_stat

        self.tutorialLabel.setText(hint)

    def scheduleNextStep(self):
        if not self.game or self.game.phase == "ROUND_OVER" or self.pending_pong_card is not None:
            return
        if self.game.current_turn != self.game.human_index:
            QTimer.singleShot(random.randint(5000, 9000), self.runAITurn)

    def recordRoundOutcome(self, winner: Player):
        self.profile_games += 1
        if winner.index == self.game.human_index:
            self.profile_wins += 1
        self.saveCurrentProfile()

    def runAITurn(self):
        if not self.game or self.game.phase == "ROUND_OVER" or self.pending_pong_card is not None:
            return
        idx = self.game.current_turn
        player = self.game.players[idx]
        if player.is_human:
            return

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
                    if self.game.players[pong_idx].is_human:
                        self.pending_pong_card = drawn_card
                        self.pending_drawer_index = idx
                        self.refreshUI()
                        return
                    else:
                        self.game.execute_pong(pong_idx, drawn_card)

        self.refreshUI()
        if self.game.phase == "ROUND_OVER" and self.game.winner:
            self.recordRoundOutcome(self.game.winner[0])
            self.showWinnerDialog(*self.game.winner)
        else:
            self.scheduleNextStep()

    def humanDiscardCard(self, card_id: int):
        if not self.game:
            return
        self.game.discard_card(self.game.human_index, card_id)
        self.refreshUI()
        self.scheduleNextStep()

    def humanPickDiscard(self):
        if not self.game:
            return
        self.game.pick_discard(self.game.human_index)
        self.refreshUI()

    def humanDrawCard(self):
        if not self.game:
            return
        idx = self.game.human_index
        res = self.game.draw_from_deck(idx)
        if res["event"] == "CAN_PONG":
            pong_idx = res["pong_player_index"]
            drawn_card = res["card"]
            if self.game.players[pong_idx].is_human:
                self.pending_pong_card = drawn_card
                self.pending_drawer_index = idx
                self.refreshUI()
                return
            else:
                self.game.execute_pong(pong_idx, drawn_card)

        self.refreshUI()
        if self.game.phase == "ROUND_OVER" and self.game.winner:
            self.recordRoundOutcome(self.game.winner[0])
            self.showWinnerDialog(*self.game.winner)
        else:
            self.scheduleNextStep()

    def humanAcceptPong(self):
        if not self.game or self.pending_pong_card is None:
            return
        card = self.pending_pong_card
        self.pending_pong_card = None
        self.pending_drawer_index = None
        self.game.execute_pong(self.game.human_index, card)
        self.refreshUI()

    def humanDeclinePong(self):
        if not self.game or self.pending_pong_card is None or self.pending_drawer_index is None:
            return
        card = self.pending_pong_card
        drawer_idx = self.pending_drawer_index
        self.pending_pong_card = None
        self.pending_drawer_index = None
        self.game.decline_pong(drawer_idx, card)
        self.refreshUI()
        self.scheduleNextStep()

    def showRulesDialog(self):
        QMessageBox.information(
            self,
            "วิธีเล่นไพ่ผ่องไทย (ขั้นต่ำ 6 คน)",
            "1. ผู้เล่น: 6–7 คน (เจ้ามือได้ 12 ใบ, คนอื่นได้ 11 ใบ)\n"
            "2. เลือก 'ไพ่ในกล่องเก็ง' (ยกเว้นเอี่ยว) ก่อนกดเริ่มเกมใหม่\n"
            "3. เป้าหมาย: จัดไพ่ให้ครบ 4 ชุด (ชุดละ 3 ใบ = 12 ใบ)\n"
            "   • ตอง = ไพ่หน้าเดียวกันเป๊ะ 3 ใบ\n"
            "   • เศียร = ไพ่แต้มเดียวกัน 3 ใบที่หน้าไม่ซ้ำกัน\n"
            "     (เอี่ยวเล็ก/เอี่ยวใหญ่ผสมเป็นเศียรเดียวกันได้)\n"
            "4. ในตาของคุณ: เลือก 'เก็บไพ่ที่ตี' หรือ 'จั่วไพ่จากกอง' แล้วคลิกตีไพ่ 1 ใบ\n"
            "5. ผ่อง: เมื่อมีคนจั่วได้ไพ่ตรงกับคู่ในมือ กด 'ผ่อง (ตอง)!' เพื่อหงายชุดได้ทันที\n"
            "6. กิน (ชนะ): กินช่อง, กินเขียวหวาน, กินเก็ง, กินสี่ตัว, กินเศียร, กินสี่ตอง, กินสี่ตองมืด, กินล้มเอี่ยว\n"
            "   • จั่วใบชนะได้เอง = กินถก (ได้คะแนนเพิ่ม)\n"
            "   • ชนะพร้อมกัน = ศักดิ์สูงกว่าชนะ / เท่ากันวัดที่ 'เหนือมือ'",
        )

    def showWinnerDialog(self, winner: Player, result: WinResult):
        melds_str = "\n".join("  • " + " - ".join(c.face for c in m) for m in result.melds)
        QMessageBox.information(
            self,
            "จบรอบ - มีผู้ชนะ!",
            f"ผู้ชนะ: {winner.name}\n"
            f"รูปแบบ: {result.name}\n"
            f"ไพ่ที่กิน: {result.winning_card.face}\n"
            f"คะแนนที่ได้: +{int(result.rank)} (รวม {winner.score})\n\n"
            f"ชุดไพ่:\n{melds_str}",
        )


def main():
    app = QApplication(sys.argv)
    window = PaipongApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
