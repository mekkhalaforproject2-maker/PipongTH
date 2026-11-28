import unittest
from paipong_engine import (
    Card,
    FACE_TO_DEF,
    PaipongGame,
    WinRank,
    create_deck,
    evaluate_win,
)


_NEXT_ID = 1000


def make_cards(*faces: str) -> list[Card]:
    """Helper to create distinct Card objects from face names."""
    global _NEXT_ID
    cards = []
    for face in faces:
        rank, family, f_name, color = FACE_TO_DEF[face]
        cards.append(Card(id=_NEXT_ID, rank=rank, family=family, face=f_name, color=color))
        _NEXT_ID += 1
    return cards


class TestPaipongEngine(unittest.TestCase):
    def test_deck_composition(self):
        deck = create_deck(shuffle=False)
        self.assertEqual(len(deck), 120)
        counts = {}
        for c in deck:
            counts[c.face] = counts.get(c.face, 0) + 1
        self.assertEqual(len(counts), 30)
        self.assertTrue(all(v == 4 for v in counts.values()))

    def test_deal_4_to_7_players(self):
        for n in (4, 5, 6, 7):
            game = PaipongGame(num_players=n)
            game.start_round(human_geng="สี่นม")
            self.assertEqual(len(game.players[0].hand), 12)
            for p in game.players[1:]:
                self.assertEqual(len(p.hand), 11)
            expected_remaining = 120 - 12 - 11 * (n - 1)
            self.assertEqual(len(game.deck), expected_remaining)
            self.assertEqual(game.players[0].geng_face, "สี่นม")

    def test_kin_chong_and_thok_chong(self):
        # PDF example: (hand 8) สี่นม สี่นม สี่มะเขือ สองคณฑ์ สองคณฑ์ สองตาโต เอี่ยวพญา เอี่ยวพญา
        # (pong 3) เอี่ยวเกือก เอี่ยวเกือก เอี่ยวเกือก + draw เอี่ยวพญา
        hand = make_cards(
            "สี่นม", "สี่นม", "สี่มะเขือ",
            "สองคณฑ์", "สองคณฑ์", "สองตาโต",
            "เอี่ยวพญา", "เอี่ยวพญา",
        )
        # Wait: สี่นม สี่นม สี่มะเขือ is not a valid meld unless it's สี่คณฑ์ สี่มะเขือ สี่นม!
        # Let's use valid เศียร + ตอง from PDF: สี่คณฑ์ สี่มะเขือ สี่นม, สองคณฑ์ สองคณฑ์ สองคณฑ์
        hand = make_cards(
            "สี่คณฑ์", "สี่มะเขือ", "สี่นม",
            "สองคณฑ์", "สองคณฑ์", "สองคณฑ์",
            "เอี่ยวพญา", "เอี่ยวพญา",
        )
        pong = [make_cards("เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวเกือก")]
        drawn = make_cards("เอี่ยวพญา")[0]

        res_other = evaluate_win(hand, pong, drawn, is_self_draw=False)
        self.assertIsNotNone(res_other)
        self.assertEqual(res_other.rank, WinRank.KIN_CHONG)

        res_self = evaluate_win(hand, pong, drawn, is_self_draw=True)
        self.assertIsNotNone(res_self)
        self.assertEqual(res_self.rank, WinRank.KIN_THOK_CHONG)

    def test_kin_si_tua(self):
        # PDF example: (hand 8) ห้าคณฑ์ x3, ห้านก, ห้าแตงโม, แปดละเอียด x3 (or valid set)
        # (pong 3) สามนก x3 + draw ห้าคณฑ์
        hand = make_cards(
            "ห้าคณฑ์", "ห้าคณฑ์", "ห้าคณฑ์", "ห้านก", "ห้าแตงโม",
            "แปดคณฑ์", "แปดตาโต", "แปดละเอียด",
        )
        pong = [make_cards("สามนก", "สามนก", "สามนก")]
        drawn = make_cards("ห้าคณฑ์")[0]

        res = evaluate_win(hand, pong, drawn, is_self_draw=False)
        self.assertIsNotNone(res)
        self.assertEqual(res.rank, WinRank.KIN_SI_TUA)

        res_thok = evaluate_win(hand, pong, drawn, is_self_draw=True)
        self.assertIsNotNone(res_thok)
        self.assertEqual(res_thok.rank, WinRank.KIN_THOK_SI_TUA)

        res_thok_geng = evaluate_win(hand, pong, drawn, is_self_draw=True, geng_face="ห้าคณฑ์")
        self.assertIsNotNone(res_thok_geng)
        self.assertEqual(res_thok_geng.rank, WinRank.KIN_SI_TUA_GENG)

    def test_kin_sian(self):
        # PDF example: สาม(คณฑ์,ตาโต,นก), สี่(คณฑ์,มะเขือ,นม), แปด(คณฑ์,ตาโต,ละเอียด), เอี่ยว(นาง,หนู) + draw เอี่ยวพญา
        hand = make_cards(
            "สามคณฑ์", "สามตาโต", "สามนก",
            "สี่คณฑ์", "สี่มะเขือ", "สี่นม",
            "แปดคณฑ์", "แปดตาโต", "แปดละเอียด",
            "เอี่ยวนาง", "เอี่ยวหนู",
        )
        drawn = make_cards("เอี่ยวพญา")[0]
        res = evaluate_win(hand, [], drawn, is_self_draw=False)
        self.assertIsNotNone(res)
        self.assertEqual(res.rank, WinRank.KIN_SIAN)

    def test_kin_si_tong_and_mued(self):
        # With pong -> กินสี่ตอง
        hand = make_cards("สองคณฑ์", "สองคณฑ์", "สองคณฑ์", "สี่นม", "สี่นม")
        pong = [
            make_cards("สี่มะเขือ", "สี่มะเขือ", "สี่มะเขือ"),
            make_cards("เก้าแดง", "เก้าแดง", "เก้าแดง"),
        ]
        drawn = make_cards("สี่นม")[0]
        res = evaluate_win(hand, pong, drawn, is_self_draw=False)
        self.assertEqual(res.rank, WinRank.KIN_SI_TONG)

        res_geng = evaluate_win(hand, pong, drawn, is_self_draw=False, geng_face="สี่นม")
        self.assertEqual(res_geng.rank, WinRank.KIN_SI_TONG_GENG)

        # Without pong -> กินสี่ตองมืด
        hand_mued = make_cards(
            "เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวเกือก",
            "เก้าจัน", "เก้าจัน", "เก้าจัน",
            "แปดตาโต", "แปดตาโต", "แปดตาโต",
            "สี่นม", "สี่นม",
        )
        res_mued = evaluate_win(hand_mued, [], drawn, is_self_draw=False)
        self.assertEqual(res_mued.rank, WinRank.KIN_SI_TONG_MUED)

        res_mued_geng = evaluate_win(hand_mued, [], drawn, is_self_draw=False, geng_face="สี่นม")
        self.assertEqual(res_mued_geng.rank, WinRank.KIN_SI_TONG_MUED_GENG)

    def test_kin_lom_aiao(self):
        hand = make_cards(
            "เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวเกือก",
            "เอี่ยวยาว", "เอี่ยวยาว",
            "เอี่ยวนาง", "เอี่ยวหนู", "เอี่ยวพญา",
        )
        pong = [make_cards("เอี่ยวชี", "เอี่ยวชี", "เอี่ยวชี")]
        drawn = make_cards("เอี่ยวพญา")[0]
        res = evaluate_win(hand, pong, drawn, is_self_draw=False)
        self.assertIsNotNone(res)
        self.assertEqual(res.rank, WinRank.KIN_LOM_AIAO)

    def test_kin_kheow_wan_both_types(self):
        # Type 1: 3 เศียร + 1 pair -> draw completes ตอง
        hand1 = make_cards(
            "เอี่ยวชี", "เอี่ยวเกือก", "เอี่ยวยาว",
            "สองคณฑ์", "สองตาโต", "สององคต",
            "สามคณฑ์", "สามตาโต", "สามนก",
            "สี่คณฑ์", "สี่คณฑ์",
        )
        drawn1 = make_cards("สี่คณฑ์")[0]
        res1 = evaluate_win(hand1, [], drawn1, is_self_draw=False, allow_kheow_wan=True)
        self.assertEqual(res1.rank, WinRank.KIN_KHEOW_WAN)

        # Type 2: 3 ตอง + 2 same rank -> draw completes เศียร
        hand2 = make_cards(
            "เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวเกือก",
            "เก้าจัน", "เก้าจัน", "เก้าจัน",
            "แปดตาโต", "แปดตาโต", "แปดตาโต",
            "สามคณฑ์", "สามตาโต",
        )
        drawn2 = make_cards("สามนก")[0]
        res2 = evaluate_win(hand2, [], drawn2, is_self_draw=False, allow_kheow_wan=True)
        self.assertEqual(res2.rank, WinRank.KIN_KHEOW_WAN)

    def test_winner_priority_and_nua_mue(self):
        game = PaipongGame(num_players=6)
        # Player 1 (index 1) has กินช่อง; Player 2 (index 2) has กินเศียร
        game.players[1].hand = make_cards(
            "สามคณฑ์", "สามคณฑ์", "สามคณฑ์",
            "สี่คณฑ์", "สี่มะเขือ", "สี่นม",
            "เอี่ยวพญา", "เอี่ยวนาง", "เอี่ยวชี",
            "สี่มะเขือ", "สี่มะเขือ",
        )
        game.players[2].hand = make_cards(
            "เจ็ดคณฑ์", "เจ็ดพัด", "เจ็ดนก",
            "แปดคณฑ์", "แปดตาโต", "แปดละเอียด",
            "เก้าคณฑ์", "เก้าจัน", "เก้าแดง",
            "สี่คณฑ์", "สี่นม",
        )
        drawn = make_cards("สี่มะเขือ")[0]
        winner, res = game.check_all_winners_on_draw(drawn, drawer_index=0)
        self.assertEqual(winner.index, 2)
        self.assertEqual(res.rank, WinRank.KIN_SIAN)

        # Equal rank: Player 1 and Player 2 both have กินช่อง, drawer is 0 -> Player 1 (เหนือมือ) wins
        game.players[2].hand = list(game.players[1].hand)
        winner2, _ = game.check_all_winners_on_draw(drawn, drawer_index=0)
        self.assertEqual(winner2.index, 1)

    def test_chip_settlement_conservation(self):
        game = PaipongGame(num_players=4, base_bet=10)
        initial_total = sum(p.chips for p in game.players)
        self.assertEqual(initial_total, 4000)

        hand = make_cards(
            "สี่คณฑ์", "สี่มะเขือ", "สี่นม",
            "สองคณฑ์", "สองคณฑ์", "สองคณฑ์",
            "เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวเกือก",
            "เอี่ยวพญา", "เอี่ยวพญา",
        )
        drawn = make_cards("เอี่ยวพญา")[0]
        res = evaluate_win(hand, [], drawn, is_self_draw=False)
        won = game.settle_chips(game.players[0], res)
        self.assertEqual(won, 30)  # 3 losers x 10 chips x 1x (กินช่อง)
        self.assertEqual(game.players[0].chips, 1030)
        self.assertEqual(sum(p.chips for p in game.players), initial_total)


if __name__ == "__main__":
    unittest.main()
