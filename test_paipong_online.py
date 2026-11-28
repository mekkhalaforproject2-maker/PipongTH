import json
import socket
import unittest
from paipong_server import PaipongRoomServer


def recv_until_state(sock: socket.socket) -> dict:
    buf = ""
    while True:
        chunk = sock.recv(8192).decode("utf-8")
        if not chunk:
            raise RuntimeError("Socket closed")
        buf += chunk
        for line in buf.split("\n"):
            line = line.strip()
            if line:
                msg = json.loads(line)
                if msg.get("type") == "STATE":
                    return msg


class TestPaipongOnlineServer(unittest.TestCase):
    def test_room_with_1_human_and_bots_plus_2nd_human_join(self):
        srv = PaipongRoomServer(host="127.0.0.1", port=0, max_players=4)
        port = srv.start()
        c1 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        c2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            c1.settimeout(5)
            c2.settimeout(5)
            c1.connect(("127.0.0.1", port))
            c1.sendall((json.dumps({"action": "JOIN", "name": "Alice"}) + "\n").encode("utf-8"))
            st1 = recv_until_state(c1)
            self.assertEqual(st1["your_seat"], 0)
            self.assertEqual(st1["phase"], "LOBBY")
            self.assertEqual(sum(1 for s in st1["seats"] if s["is_human"]), 1)
            self.assertEqual(sum(1 for s in st1["seats"] if not s["is_human"]), 3)

            # Second online player joins -> replaces bot at seat 1
            c2.connect(("127.0.0.1", port))
            c2.sendall((json.dumps({"action": "JOIN", "name": "Bob"}) + "\n").encode("utf-8"))
            st2 = recv_until_state(c2)
            self.assertEqual(st2["your_seat"], 1)
            self.assertEqual(sum(1 for s in st2["seats"] if s["is_human"]), 2)
            self.assertEqual(sum(1 for s in st2["seats"] if not s["is_human"]), 2)

            # Start round: seat 0 (Alice, dealer) gets 12 cards, seat 1 (Bob) gets 11 cards
            c1.sendall((json.dumps({"action": "START_ROUND"}) + "\n").encode("utf-8"))
            st1_deal = recv_until_state(c1)
            while st1_deal["phase"] == "LOBBY":
                st1_deal = recv_until_state(c1)
            st2_deal = recv_until_state(c2)
            while st2_deal["phase"] == "LOBBY":
                st2_deal = recv_until_state(c2)

            if st1_deal["phase"] != "ROUND_OVER":
                self.assertEqual(len(st1_deal["my_hand"]), 12)
                self.assertEqual(len(st2_deal["my_hand"]), 11)
        finally:
            c1.close()
            c2.close()
            srv.stop()


if __name__ == "__main__":
    unittest.main()
