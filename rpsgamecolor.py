import sys
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QPushButton, QLabel, QHBoxLayout
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
import random

class RPSGame(QWidget):
    def __init__(self):
        super().__init__()
        self.UI()
        self.setStyleSheet("""
            QWidget {
                font-size: 18px;
            }
            QLabel {
                font-weight: bold;
                margin: 10px;
            }
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border-radius: 10px;
                padding: 10px;
                margin: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:disabled {
                background-color: #A5D6A7;
                color: #000000;
            }
        """)

    def UI(self):
        self.setWindowTitle('Rock Paper Scissors Game')
        self.setGeometry(100,100,400,350)

        self.mainLayout = QVBoxLayout()

        self.choicesLayout = QHBoxLayout()
        self.playerChoiceLabel = QLabel(self)
        self.playerChoiceLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.choicesLayout.addWidget(self.playerChoiceLabel)

        self.computerChoiceLabel = QLabel(self)
        self.computerChoiceLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.choicesLayout.addWidget(self.computerChoiceLabel)

        self.mainLayout.addLayout(self.choicesLayout)

        self.resultLabel = QLabel('Make your choice !',self)
        self.resultLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mainLayout.addWidget(self.resultLabel)

        self.buttonLayout = QHBoxLayout()
        self.setupButtons()

        self.mainLayout.addLayout(self.buttonLayout)
        self.setLayout(self.mainLayout)


    def setupButtons(self):
        self.rockBtn = QPushButton('Rock',self)
        self.rockBtn.clicked.connect(self.rockClicked)
        self.buttonLayout.addWidget(self.rockBtn)

        self.paperBtn = QPushButton('Paper',self)
        self.paperBtn.clicked.connect(self.paperClicked)
        self.buttonLayout.addWidget(self.paperBtn)

        self.scissorsBtn = QPushButton('Scissors',self)
        self.scissorsBtn.clicked.connect(self.scissorsClicked)
        self.buttonLayout.addWidget(self.scissorsBtn)

        self.restartBtn = QPushButton('Restart',self)
        self.restartBtn.clicked.connect(self.restartGame)
        self.buttonLayout.addWidget(self.restartBtn)

    def rockClicked(self):
        self.playGame('rock')

    def paperClicked(self):
        self.playGame('paper')

    def scissorsClicked(self):
        self.playGame('scissors')

    def playGame(self,player_choice):
        options = ['rock','paper','scissors']
        computer_choice = random.choice(options)

        self.displayChoiceImage(self.playerChoiceLabel,player_choice)
        self.displayChoiceImage(self.computerChoiceLabel,computer_choice)    

        result = self.determineWinner(player_choice, computer_choice)
        self.resultLabel.setText(f'You chose  {player_choice}. Computer chose {computer_choice}, {result}')

    def determineWinner(self,player,computer):
        if player == computer:
            return "It's a tie!"
        elif (player == 'rock' and computer == 'scissors') or \
             (player == 'scissors' and computer == 'paper') or \
             (player == 'paper' and computer == 'rock') :
            return 'You Win'
        else :
            return 'You lose!'

    def displayChoiceImage(self,label,choice):
        imagePath = f'rpsimages/{choice}.png'
        pixmap = QPixmap(imagePath)
        label.setPixmap(pixmap.scaled(100,100,Qt.AspectRatioMode.KeepAspectRatio))

    def restartGame(self):
        self.resultLabel.setText('Make your choice')
        self.playerChoiceLabel.setPixmap(QPixmap())
        self.computerChoiceLabel.setPixmap(QPixmap())







def main():
    app = QApplication(sys.argv)
    ex = RPSGame()
    ex.show()
    sys.exit(app.exec())

if __name__ == '__main__':
    main()
