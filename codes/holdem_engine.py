"""テキサスホールデムの1ハンドの進行（ベット・ポット・サイドポット）を管理する。

カードは扱わない（実際のテーブルで配られたものを記録する前提）。
金額の単位はすべて BB（BB = 1。アプリでは SB だけ変えられる）。席番号は 0 = 自分、時計回りに 1, 2, ...

状態は dict で持ち、関数はその dict を直接書き換える。
1手戻すときは、呼び出し側で copy.deepcopy したものを保存しておく。
"""

STREETS = ["PRE-FLOP", "FLOP", "TURN", "RIVER", "SHOWDOWN"]
BOARD_NEEDED = [0, 3, 4, 5, 5]  # 各ストリートで必要なボードの枚数

# 人数ごとのポジション名（ディーラーボタンから時計回り）
POSITIONS = {
    2: ["BTN/SB", "BB"],
    3: ["BTN", "SB", "BB"],
    4: ["BTN", "SB", "BB", "UTG"],
    5: ["BTN", "SB", "BB", "UTG", "CO"],
    6: ["BTN", "SB", "BB", "UTG", "HJ", "CO"],
    7: ["BTN", "SB", "BB", "UTG", "LJ", "HJ", "CO"],
    8: ["BTN", "SB", "BB", "UTG", "UTG+1", "LJ", "HJ", "CO"],
    9: ["BTN", "SB", "BB", "UTG", "UTG+1", "UTG+2", "LJ", "HJ", "CO"],
}


def _r(x):
    return round(float(x), 2)


def seat_positions(stacks, dealer):
    """スタックが残っている席だけでポジション名を割り当てる。{席: 名前}"""
    n = len(stacks)
    seats = [s for s in range(n) if stacks[s] > 0]
    if len(seats) < 2:
        return {}
    if dealer not in seats:
        dealer = next(s % n for s in range(dealer, dealer + n) if stacks[s % n] > 0)
    order = [s % n for s in range(dealer, dealer + n) if stacks[s % n] > 0]
    return {seat: POSITIONS[len(order)][k] for k, seat in enumerate(order)}


def new_hand(stacks, dealer, sb=0.5, bb=1.0):
    """ハンドを始める。ブラインドを徴収し、最初に行動する人を決める。"""
    n = len(stacks)
    players = [
        {"stack": _r(s), "bet": 0.0, "committed": 0.0, "folded": s <= 0, "out": s <= 0,
         "allin": False, "acted": False, "last": None}
        for s in stacks
    ]
    in_hand = [i for i in range(n) if not players[i]["out"]]
    if len(in_hand) < 2:
        raise ValueError("スタックが残っている人が2人以上必要です")
    if dealer not in in_hand:
        dealer = next(s % n for s in range(dealer, dealer + n) if not players[s % n]["out"])
    order = [s % n for s in range(dealer, dealer + n) if not players[s % n]["out"]]

    if len(order) == 2:
        sb_seat, bb_seat = order[0], order[1]   # ヘッズアップはボタンがSB
    else:
        sb_seat, bb_seat = order[1], order[2]

    state = {
        "n": n, "players": players, "dealer": dealer,
        "positions": {seat: POSITIONS[len(order)][k] for k, seat in enumerate(order)},
        "sb_seat": sb_seat, "bb_seat": bb_seat, "bb": bb,
        "street": 0, "current_bet": 0.0, "min_raise": bb,
        "to_act": None, "showdown": False, "finished": False,
        "result": [], "log": [], "events": [("deal", order[1:] + order[:1])],
    }
    _put(state, sb_seat, sb, "SB")
    _put(state, bb_seat, bb, "BB")
    state["current_bet"] = max(p["bet"] for p in players)

    nxt = _next_to_act(state, bb_seat)
    if nxt is None:
        _end_street(state)
    else:
        state["to_act"] = nxt
    return state


def _put(state, seat, amount, label):
    """チップを前に出す。スタック以上は出せない（オールイン）。"""
    p = state["players"][seat]
    amount = _r(min(amount, p["stack"]))
    p["stack"] = _r(p["stack"] - amount)
    p["bet"] = _r(p["bet"] + amount)
    p["committed"] = _r(p["committed"] + amount)
    if p["stack"] <= 0:
        p["allin"] = True
    p["last"] = (label if not p["allin"] or label in ("SB", "BB") else "ALL-IN", amount)
    if amount > 0:
        state["events"].append(("bet", seat, amount))
    return amount


def _next_to_act(state, from_seat):
    n = state["n"]
    for k in range(1, n + 1):
        s = (from_seat + k) % n
        p = state["players"][s]
        if p["folded"] or p["allin"]:
            continue
        if not p["acted"] or p["bet"] < state["current_bet"]:
            return s
    return None


def alive(state):
    return [i for i, p in enumerate(state["players"]) if not p["folded"]]


def pot_total(state):
    return _r(sum(p["committed"] for p in state["players"]))


def preflop_amount(state, seat):
    """その席がプリフロップで出した合計額（ブラインドを含む）。プリフロップ中は今までに出した額。"""
    p = state["players"][seat]
    return _r(p.get("preflop", p["committed"]))


def pot_collected(state):
    """前のストリートまでに集められたポット（場に出ている今のベットは含まない）。"""
    return _r(sum(p["committed"] - p["bet"] for p in state["players"]))


def legal(state):
    """今の手番の人ができること。"""
    seat = state["to_act"]
    p = state["players"][seat]
    cb = state["current_bet"]
    to_call = _r(max(0.0, cb - p["bet"]))
    max_to = _r(p["bet"] + p["stack"])
    min_to = _r(cb + state["min_raise"]) if cb > 0 else state["bb"]
    return {
        "seat": seat,
        "to_call": to_call,
        "call_amount": _r(min(to_call, p["stack"])),
        "can_check": to_call <= 0,
        "can_raise": p["stack"] > to_call,
        "is_bet": cb <= 0,              # 誰も賭けていなければ BET、いれば RAISE
        "min_to": _r(min(min_to, max_to)),
        "max_to": max_to,
    }


def act(state, action, to_amount=None):
    """手番の人のアクションを処理する。

    action: "FOLD" / "CHECK" / "CALL" / "BET" / "RAISE" / "ALL-IN"
    to_amount: BET / RAISE のとき、このストリートでの合計額（"〜まで" の額）
    """
    seat = state["to_act"]
    if seat is None:
        raise ValueError("今は誰の手番でもありません")
    p = state["players"][seat]
    info = legal(state)
    cb = state["current_bet"]

    if action == "FOLD":
        p["folded"] = True
        p["last"] = ("FOLD", 0.0)
        state["events"].append(("fold", seat))
    elif action == "CHECK":
        if not info["can_check"]:
            raise ValueError("コールが必要なのでチェックできません")
        p["last"] = ("CHECK", 0.0)
    elif action == "CALL":
        _put(state, seat, info["to_call"], "CALL")
    else:
        to = info["max_to"] if action == "ALL-IN" else _r(min(max(to_amount or 0, 0), info["max_to"]))
        if to <= cb:
            _put(state, seat, cb - p["bet"], "CALL")
        else:
            increment = _r(to - cb)
            label = "BET" if cb <= 0 else "RAISE"
            _put(state, seat, to - p["bet"], label)
            if increment >= state["min_raise"]:
                state["min_raise"] = increment
            state["current_bet"] = to
            for i, q in enumerate(state["players"]):
                if i != seat and not q["folded"] and not q["allin"]:
                    q["acted"] = False

    p["acted"] = True
    label, amount = p["last"]
    state["log"].append((STREETS[state["street"]], seat, label, amount))
    _advance(state, seat)


def _advance(state, seat):
    left = alive(state)
    if len(left) == 1:
        _finish(state, [(left[0], pot_total(state))])
        return
    nxt = _next_to_act(state, seat)
    if nxt is not None:
        state["to_act"] = nxt
        return
    _end_street(state)


def _end_street(state):
    """ベットをポットに集めて次のストリートへ。"""
    collected = [(i, p["bet"]) for i, p in enumerate(state["players"]) if p["bet"] > 0]
    if collected:
        state["events"].append(("collect", collected))
    for p in state["players"]:
        p["bet"] = 0.0
        p["acted"] = False
        if p["last"] and p["last"][0] != "FOLD" and not p["allin"]:
            p["last"] = None
    state["current_bet"] = 0.0
    state["min_raise"] = state["bb"]
    if state["street"] == 0:
        # プリフロップで出した額を覚えておく（相手のレンジ推定に使う）
        for p in state["players"]:
            p["preflop"] = p["committed"]
    state["street"] += 1

    can_act = [i for i in alive(state) if not state["players"][i]["allin"]]
    if state["street"] >= 4 or len(can_act) <= 1:
        # リバーまで終わった、またはオールインでもう誰も賭けられない → ショーダウン
        state["street"] = 4
        state["to_act"] = None
        state["showdown"] = True
        return
    state["to_act"] = _next_to_act(state, state["dealer"])


def pots(state):
    """メインポットとサイドポット。[{"amount": 額, "eligible": [席...]}]"""
    players = state["players"]
    levels = sorted({p["committed"] for p in players if not p["folded"] and p["committed"] > 0})
    result, prev = [], 0.0
    for lvl in levels:
        amount = _r(sum(min(p["committed"], lvl) - min(p["committed"], prev) for p in players))
        eligible = [i for i, p in enumerate(players) if not p["folded"] and p["committed"] >= lvl]
        if amount > 0:
            result.append({"amount": amount, "eligible": eligible})
        prev = lvl
    leftover = _r(pot_total(state) - sum(x["amount"] for x in result))
    if leftover > 0 and result:
        result[-1]["amount"] = _r(result[-1]["amount"] + leftover)
    return result


def settle(state, winners_per_pot):
    """ショーダウンの精算。winners_per_pot[k] はポット k の勝者（複数なら山分け）。"""
    payouts = {}
    for pot, winners in zip(pots(state), winners_per_pot):
        winners = [w for w in winners if w in pot["eligible"]] or pot["eligible"]
        share = pot["amount"] / len(winners)
        for w in winners:
            payouts[w] = _r(payouts.get(w, 0.0) + share)
    _finish(state, sorted(payouts.items()))


def _finish(state, payouts):
    for p in state["players"]:
        if p["bet"] > 0:
            state["events"].append(("collect", [(i, q["bet"]) for i, q in enumerate(state["players"]) if q["bet"] > 0]))
            break
    for seat, amount in payouts:
        state["players"][seat]["stack"] = _r(state["players"][seat]["stack"] + amount)
    for p in state["players"]:
        p["bet"] = 0.0
    state["events"].append(("win", payouts))
    state["result"] = payouts
    state["to_act"] = None
    state["showdown"] = False
    state["finished"] = True
