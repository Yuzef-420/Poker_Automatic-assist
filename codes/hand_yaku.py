"""手札（＋場のカード）から役を判定し、強さを比較できるタプルを作る。

タプルの形:
    (役の番号, 役を作る数字..., キッカー...)

    役の番号  役               タプルの例                     意味
    8         straight-flush   (8, 14)                        Aハイのストレートフラッシュ（＝ロイヤル）
    7         four             (7, 9, 13)                     9のフォーカード、キッカーK
    6         full-house       (6, 12, 5)                     Qが3枚、5が2枚
    5         flush            (5, 14, 11, 9, 6, 2)           フラッシュの5枚を大きい順に
    4         straight         (4, 5)                         5ハイのストレート（A-2-3-4-5）
    3         three            (3, 7, 14, 10)                 7のスリーカード、キッカーA, 10
    2         2-pair           (2, 13, 4, 11)                 Kと4のツーペア、キッカーJ
    1         1-pair           (1, 6, 14, 12, 8)              6のワンペア、キッカーA, Q, 8
    0         high-card        (0, 14, 12, 9, 7, 3)           大きい順に5枚

    数字は 2〜14（J=11, Q=12, K=13, A=14）。
    タプル同士を > や max() でそのまま比べれば、強いほうが分かる。

カードの書き方はどれでもよい:
    {"num": "6", "suit": "H"}   {"num": "10", "suit": "S"}   "6H"   "10S"   "TS"   "6♥"

使い方:
    from hand_yaku import evaluate, yaku_name, describe

    hand = [{"num": "6", "suit": "H"}, {"num": "6", "suit": "S"}]
    board = [{"num": "A", "suit": "D"}, {"num": "Q", "suit": "C"}, {"num": "8", "suit": "H"}]
    score = evaluate(hand + board)   # → (1, 6, 14, 12, 8)
    yaku_name(score)                 # → "1-pair"

カードは2〜7枚で判定できる（プリフロップの2枚なら、ペアかハイカードになる）。
6枚以上のときは、その中から一番強い5枚を選んだ結果を返す。
"""

RANK = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
    "10": 10, "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}
RANK_NAME = {2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9",
             10: "T", 11: "J", 12: "Q", 13: "K", 14: "A"}
SUIT = {"S": "S", "H": "H", "D": "D", "C": "C", "♠": "S", "♥": "H", "♦": "D", "♣": "C"}

YAKU = {
    8: "straight-flush",
    7: "four",
    6: "full-house",
    5: "flush",
    4: "straight",
    3: "three",
    2: "2-pair",
    1: "1-pair",
    0: "high-card",
}
YAKU_JA = {
    "royal-straight-flush": "ロイヤルストレートフラッシュ",
    "straight-flush": "ストレートフラッシュ",
    "four": "フォーカード",
    "full-house": "フルハウス",
    "flush": "フラッシュ",
    "straight": "ストレート",
    "three": "スリーカード",
    "2-pair": "ツーペア",
    "1-pair": "ワンペア",
    "high-card": "ハイカード",
}


# ---------------------------------------------------------------------------
# カードの読み取り
# ---------------------------------------------------------------------------
def parse_card(card):
    """カード1枚を (数字, スート) にする。例: {"num": "6", "suit": "H"} → (6, "H")"""
    if isinstance(card, tuple):
        return card
    if isinstance(card, dict):
        num, suit = str(card["num"]).upper(), str(card["suit"]).upper()
    else:
        text = str(card).strip().upper()
        num, suit = text[:-1], text[-1]
    if num not in RANK or suit not in SUIT:
        raise ValueError(f"読めないカードです: {card!r}")
    return RANK[num], SUIT[suit]


def parse_cards(cards):
    """カードの並び（list でも {"c1": ..., "c2": ...} の dict でもよい）を読み取る。"""
    if isinstance(cards, dict):
        cards = cards.values()
    parsed = [parse_card(c) for c in cards]
    if len(set(parsed)) != len(parsed):
        raise ValueError("同じカードが2回出てきています")
    return parsed


# ---------------------------------------------------------------------------
# 役判定
# ---------------------------------------------------------------------------
def _straight_high(ranks):
    """数字の集合の中で一番高いストレートの最大の数字。なければ 0。A は 1 としても使える。"""
    have = set(ranks)   # have の中に数字の一覧がはいいている
    if 14 in have:
        have.add(1)
    for high in range(14, 4, -1):
        if all(r in have for r in range(high - 4, high + 1)):
            return high    # straight ならその最大の数字を返す
    return 0


def evaluate(cards):
    """2〜7枚のカードから、役と強さを表すタプルを返す（大きいほど強い）。"""
    parsed = parse_cards(cards)
    if not 2 <= len(parsed) <= 7:
        raise ValueError(f"カードは2〜7枚にしてください: {len(parsed)}枚")

    # 持っているカードのランクを降順で
    ranks = sorted((r for r, _ in parsed), reverse=True)

    # スートごとに分ける
    by_suit = {}
    for r, s in parsed:
        by_suit.setdefault(s, []).append(r)   # 各スートに対して、dict形でvaluesには数字の配列が入る
    flush_ranks = next((sorted(rs, reverse=True) for rs in by_suit.values() if len(rs) >= 5), None)   # 初めのflushの5つ以上を返す

    # 数字ごとの枚数。（枚数, 数字）の大きい順に並べる
    counts = {}
    for r in ranks:
        counts[r] = counts.get(r, 0) + 1   # getでないkeyでも0となる。
    groups = sorted(counts.items(), key=lambda x: (x[1], x[0]), reverse=True)

    def kickers(exclude, k):
        """exclude 以外の数字を大きい順に k 個。"""
        return [r for r in ranks if r not in exclude][:k]

    # 8: ストレートフラッシュ
    if flush_ranks:
        sf = _straight_high(flush_ranks)
        if sf:
            return (8, sf)

    # 7: フォーカード
    if groups[0][1] == 4:
        quad = groups[0][0]
        return (7, quad, *kickers({quad}, 1))

    # 6: フルハウス（3枚の組 ＋ 別の数字の2枚以上の組）
    if groups[0][1] == 3:
        trips = groups[0][0]
        pair = max((r for r, c in groups[1:] if c >= 2), default=None)
        if pair is not None:
            return (6, trips, pair)

    # 5: フラッシュ
    if flush_ranks:
        return (5, *flush_ranks[:5])

    # 4: ストレート
    st = _straight_high(ranks)
    if st:
        return (4, st)

    # 3: スリーカード
    if groups[0][1] == 3:
        trips = groups[0][0]
        return (3, trips, *kickers({trips}, 2))

    # 2: ツーペア（ペアが3組あるときは大きい2組を使う）
    pairs = sorted((r for r, c in groups if c == 2), reverse=True)
    if len(pairs) >= 2:
        high, low = pairs[0], pairs[1]
        return (2, high, low, *kickers({high, low}, 1))

    # 1: ワンペア
    if len(pairs) == 1:
        pair = pairs[0]
        return (1, pair, *kickers({pair}, 3))

    # 0: ハイカード
    return (0, *ranks[:5])


def yaku_name(score):
    """タプルを役の名前にする。Aハイのストレートフラッシュはロイヤルと呼ぶ。"""
    if score[0] == 8 and score[1] == 14:
        return "royal-straight-flush"
    return YAKU[score[0]]


def describe(cards):
    """役を日本語で説明する。例: "ワンペア（6）  キッカー: A, Q, 8" """
    score = evaluate(cards)
    name = YAKU_JA[yaku_name(score)]
    cat, rest = score[0], [RANK_NAME[r] for r in score[1:]]
    if cat in (8, 4):
        return f"{name}（{rest[0]}ハイ）"
    if cat == 7:
        return f"{name}（{rest[0]}）  キッカー: {', '.join(rest[1:]) or 'なし'}"
    if cat == 6:
        return f"{name}（{rest[0]} と {rest[1]}）"
    if cat == 5:
        return f"{name}（{', '.join(rest)}）"
    if cat == 3:
        return f"{name}（{rest[0]}）  キッカー: {', '.join(rest[1:]) or 'なし'}"
    if cat == 2:
        return f"{name}（{rest[0]} と {rest[1]}）  キッカー: {', '.join(rest[2:]) or 'なし'}"
    if cat == 1:
        return f"{name}（{rest[0]}）  キッカー: {', '.join(rest[1:]) or 'なし'}"
    return f"{name}（{', '.join(rest)}）"


# ---------------------------------------------------------------------------
# 動作確認
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    def c(num, suit):
        return {"num": num, "suit": suit}

    examples = {
        "ロイヤル": [c("A", "H"), c("K", "H"), c("Q", "H"), c("J", "H"), c("10", "H"), c("2", "C"), c("3", "D")],
        "Aから始まるストレート": [c("A", "S"), c("2", "H"), c("3", "D"), c("4", "C"), c("5", "S"), c("9", "H"), c("K", "D")],
        "フルハウス（3枚組が2つ）": [c("Q", "S"), c("Q", "H"), c("Q", "D"), c("5", "C"), c("5", "S"), c("5", "H"), c("2", "D")],
        "ツーペア（ペアが3組）": [c("K", "S"), c("K", "H"), c("4", "D"), c("4", "C"), c("J", "S"), c("J", "H"), c("9", "D")],
        "ワンペア": [c("6", "H"), c("6", "S"), c("A", "D"), c("Q", "C"), c("8", "H")],
        "プリフロップ（2枚）": [c("A", "S"), c("K", "S")],
        "記号でも書ける": ["7♥", "7♦", "7♣", "K♠", "2♥"],
    }
    for title, cards in examples.items():
        score = evaluate(cards)
        print(f"{title:<24} {str(score):<24} {yaku_name(score):<22} {describe(cards)}")
