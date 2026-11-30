"""
モンテカルロ法を使ってプリフロップ時の各ハンドにおける勝率を計算する。
被っているものを減らして、suited or offsuited の２つでやる。
それぞれ 13x13 の169通りに関してやればいい（6,9と9,6がでるが、片方がsuited, もう片方が out-suited）。

ペアの種類： 13 (A~K)
suitedの種類：13C2 = 78（同じスートの13枚から2枚選ぶ）
offsuitedの種類： 13C2 = 78（13*12 / 2）

ペアの数：13 x (4C2) = 78
suitedの種類： 78 * 4 = 312
offsuitedの種類：78 * (4*3) = 936

合計で 1326 = (52C2)となり、全通りの数となる。

確率は
ペアの確率：      5.88%
suitedの確率：   23.53%
offsuitedの確率：70.59%
"""


import numpy as np
import pandas as pd
import random

from hand_yaku import evaluate, yaku_name, describe, parse_card
from who_win import who_win


RANK = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
    "10": 10, "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}
RANK_NAME = {2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9",
             10: "T", 11: "J", 12: "Q", 13: "K", 14: "A"}
SUIT = {"S": "S", "H": "H", "D": "D", "C": "C", "♠": "S", "♥": "H", "♦": "D", "♣": "C"}





def toSO(card1, card2):
    card1, card2 = parse_card(card1), parse_card(card2)
    high, low = max(card1[0], card2[0]),  min(card1[0], card2[0])
    card = RANK_NAME[high] + RANK_NAME[low]

    if card1[0] == card2[0]:
        return card
    elif card1[1] == card2[1]:
        card += 's'
    else:
        card += 'o'

    return card


def fromSO(card):
    if card[0] == card[1]:
        return card[0] + "S", card[1] + "C"
    elif card[2] == "s":
        return card[0] + "S", card[1] + "S"
    else:
        return card[0] + "S", card[1] + "C"


def all_classes():
    classes = []
    for i in range(14, 1, -1):
        for j in range(14, i-1, -1):
            if i == j:
                cls = RANK_NAME[i] + RANK_NAME[j]
                classes.append(cls)
            else:
                cls1, cls2 = RANK_NAME[j] + RANK_NAME[i] + "s", RANK_NAME[j] + RANK_NAME[i] + "o"
                classes.append(cls1)
                classes.append(cls2)

    return classes



def preflop_prob():
    all_nums = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "T", "J", "Q", "K"]
    all_suits = ["S", "C", "H", "D"]
    all_cards = [num+suit for suit in all_suits for num in all_nums]

    for opponent_num in range(1, 9):
        cls = all_classes()
        data = []

        for clas in cls:
            card1, card2 = fromSO(clas)
            w_p, t_p, e_p = monte(card1, card2, all_cards, opp_num=opponent_num, N=100000)
            clas_prob = {"hand": clas, "win-prob": w_p, "tie-prob": t_p, "equity": e_p}
            data.append(clas_prob)
            print(f"Hand: {clas:>3}, Probability: {w_p}, Equity: {e_p}")
        

        data_prob = pd.DataFrame(data)
        data_prob.to_csv(f'./preflop_probability/opponent-{opponent_num}.csv', index=False, float_format="%.5f")

    



def monte(p_card1, p_card2, all_cards, opp_num, N):
    cards = [x for x in all_cards if x not in [p_card1, p_card2]]
    win_count = 0.0
    tie_count = 0.0
    eqi_count = 0.0

    for n in range(N):
        player = random.sample(cards, k=opp_num * 2)
        cards_left = [x for x in cards if x not in player]
        board = random.sample(cards_left, k=5)

        opponents = [player[2*i : 2*i+2] for i in range(opp_num)]
        players = [[p_card1, p_card2]] + opponents

        win = who_win(players, board)
        if win == [0]:
            win_count += 1.0
            eqi_count += 1.0
        elif len(win) >= 2 and 0 in win:
            tie_count += 1.0
            eqi_count += (1.0 / float(len(win)))


    return win_count / float(N), tie_count / float(N), eqi_count / float(N)



if __name__ == "__main__":
    preflop_prob()