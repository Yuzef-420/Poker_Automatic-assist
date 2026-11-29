"""
ポストフロップ（プリフロップ後の「フロップ」、「ターン」、「リバー」）での手札のカードと
ボード上のカードから勝つ確率を出力する。

相手のカードは「ランダム」と「プリフロップ確率が人数を考慮で期待値が0以上」の２パターンを出力
できるようにする。

モンテカルロ法によって確率を出力する。
"""

import random
import pandas as pd


from hand_yaku import evaluate, yaku_name, describe, parse_card, RANK_NAME
from who_win import who_win
from preflop_prob import toSO, fromSO


def to2(card):
    card = parse_card(card)
    card = str(RANK_NAME[card[0]]) + str(card[1])
    return card



def monte(player, board, board_num, all_cards, opp_num, N, strong):
    """
    プレイヤーのカードとボードのカードから全体のカードを抜いて、
    相手のカードとボードの残りのカードをランダムに配置して、勝つかどうか
    """

    data_prob = pd.read_csv('./all_preflop_probability/opponent-1.csv')

    win_count = 0.0
    tie_count = 0.0
    eqi_count = 0.0

    player = [to2(p) for p in player]
    board = [to2(b) for b in board]

    onboard_card = player + board
    cards = [x for x in all_cards if x not in onboard_card]

    data = data_prob[data_prob['rank_ratio'] <= strong]
    data = data[~((data['hand1'].isin(onboard_card)) | (data['hand2'].isin(onboard_card)))]
    data_list = list(zip(data['hand1'], data['hand2']))   # 強いハンドが [(AS, AC), (), ..]のようにタプルで入っている

    if data.shape[0] < opp_num:
        raise ValueError('引数 "Strong" が小さすぎて人数分のカードを得られません。')

    for _ in range(N):
        j = 0
        while True:
            opp = random.sample(data_list, k=opp_num)   # strong以下の強いハンドからoppのカード2枚を得る。
            opp = [x for tup in opp for x in tup]
            j += 1
            if len(opp) == len(set(opp)):
                break
            if j >= 1000:
                raise ValueError('引数 "strong" が小さすぎて各相手のハンドが被らないような組み合わせがありません。')

        cards_left = [x for x in cards if x not in opp]

        board_ = random.sample(cards_left, 5-board_num)
        boards = board + board_

        opponents = [opp[2*i : 2*(i+1)] for i in range(opp_num)]
        players = [player] + opponents

        win = who_win(players, boards)
        if win == [0]:
            win_count += 1.0
            eqi_count += 1.0
        elif len(win) >= 2 and 0 in win:
            tie_count += 1.0
            eqi_count += (1.0 / float(len(win)))


    return win_count / float(N), tie_count / float(N), eqi_count / float(N)




def postflop_prob(player, board, opp_num, strong=1.00):
    """
    プレイヤー（自分のカード）と相手の人数とボード上のカードから、勝率を計算。
    strongは、上位strong% (0.00 ~ 1.00)のカードが相手のプリフロップになっていることを考慮。
    """

    all_nums = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "T", "J", "Q", "K"]
    all_suits = ["S", "C", "H", "D"]
    all_cards = [num+suit for suit in all_suits for num in all_nums]

    board_num = len(board)
    win_prob, tie_prob, equity = monte(player, board, board_num, all_cards, opp_num, 100000, strong=strong)

    return win_prob, tie_prob, equity



if __name__ == "__main__":
    player = ["TH", "9D"]
    board = ["5D", "JC", "QS"]
    w, t, e = postflop_prob(player, board, opp_num=1)
    print(f"Win Probability: {w:.3f}, Equity: {e:.3f}")

    w, t, e = postflop_prob(player, board, opp_num=1, strong=0.20)
    print(f"Win Probability: {w:.3f}, Equity: {e:.3f}")