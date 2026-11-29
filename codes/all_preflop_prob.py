"""
プリフロップのカードの勝率について、種類ではなくハンド数で確率が高いものから順に並べる。
postflop_prob.pyの際に、相手のプリフロップのアクション時でどれくらい強いハンドを持ってい
るのかを決め、そのアクションから相手のプリフロップのレンジを上位 x% までというように決める。

pandasからpreflop_probabilityの確率を取得。
それぞれのハンドについて
    - ペア：６通り（4C2）
    - suited: 4通り
    - offsuited: 12通り（4*3）
"""

import pandas as pd


def all_preflop_prob():
    pair_suit = [["S", "C"],["S", "D"], ["S", "H"], ["C", "D"], ["C", "H"], ["D", "H"]]
    s_suit = ["S", "C", "H", "D"]
    o_suit = [["S", "C"],["S", "D"], ["S", "H"], ["C", "D"], ["C", "H"], ["D", "H"],
              ["C", "S"],["D", "S"], ["H", "S"], ["D", "C"], ["H", "C"], ["H", "D"]]

    for opp_num in range(1, 9):
        all_prob = []
        path = "./preflop_probability/"
        new_path = './all_preflop_probability/'
        prob_df = pd.read_csv(path + "opponent-" + str(opp_num) + ".csv")
        for i in range(prob_df.shape[0]):
            row = prob_df.iloc[i, :]
            hand, win_p, tie_p, equity = row['hand'], row['win-prob'], row['tie-prob'], row['equity']
            if len(hand) == 2:
                for s1, s2 in pair_suit:
                    prob = {'hand': hand, 'hand1': hand[0]+s1, 'hand2': hand[1]+s2, 'win-prob': win_p, 'tie-prob': tie_p, 'equity': equity}
                    all_prob.append(prob)
            elif hand[2] == 's':
                for s in s_suit:
                    prob = {'hand': hand, 'hand1': hand[0]+s, 'hand2': hand[1]+s, 'win-prob': win_p, 'tie-prob': tie_p, 'equity': equity}
                    all_prob.append(prob)
            else:
                for s1, s2 in o_suit:
                    prob = {'hand': hand, 'hand1': hand[0]+s1, 'hand2': hand[1]+s2, 'win-prob': win_p, 'tie-prob': tie_p, 'equity': equity}
                    all_prob.append(prob)

        data_prob = pd.DataFrame(all_prob)
        data_prob = data_prob.sort_values('equity', ascending=False)    # Equity を基準にsort
        data_prob['rank_ratio'] = data_prob['equity'].rank(pct=True, ascending=False).round(4)   


        data_prob.to_csv(new_path + f'opponent-{opp_num}.csv', index=False)


if __name__ == "__main__":
    all_preflop_prob()
    df = pd.read_csv('./all_preflop_probability/opponent-1.csv')
    print(df[df['rank_ratio'] < 0.20]['hand'])