from hand_yaku import evaluate, yaku_name, describe, parse_card


def who_win(players, board):
    # まずカードの重複をチェックする
    all_card = [parse_card(x) for player in players for x in player] + [parse_card(x) for x in board]
    if len(all_card) != len(set(all_card)):
        raise ValueError("The same card appeared more than once.")

    players_tup = []
    for player in players:
        tup = evaluate(player + board)
        players_tup.append(tup)

    best_hand = max(players_tup)
    win = [i for i, p in enumerate(players_tup) if p == best_hand]

    return win


if __name__ == "__main__":
    # 例：手札 + 場のカード
    hands = [[{"num": "T", "suit": "s"}, {"num": "3", "suit": "H"}],
            ["4♠", "5♥"]]
    board = ["5♠", "K♦", "Q♣", "J♥",  "10♠"]

    who = who_win(hands, board)
    print(who)