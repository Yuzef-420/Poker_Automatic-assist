import copy
import math

import streamlit as st
import numpy as np
import pandas as pd

import holdem_engine as E
from preflop_prob import toSO, fromSO
from postflop_prob import postflop_prob



st.set_page_config(page_title="Poker Strategy Advisor", page_icon="♠", layout="wide")

RANKS = "AKQJT98765432"
SUITS = {"♠": "#202124", "♥": "#d62828", "♦": "#1976d2", "♣": "#159447"}
# ボタンのラベル用（Streamlit の Markdown の色指定）
SUIT_LABEL_COLOR = {"♠": None, "♥": "red", "♦": "blue", "♣": "green"}

ACTION_COLOR = {
    "FOLD": "#e03131", "CALL": "#1971c2", "BET": "#2f9e44", "RAISE": "#2f9e44", "CHECK": "#868e96",
    "ALL-IN": "#9c36b5", "SB": "#495057", "BB": "#495057",
}
# チップの額面と色
CHIP_DENOMS = [(100, "#212529"), (25, "#2f9e44"), (5, "#e03131"), (1, "#f1f3f5"), (0.5, "#4dabf7")]
BB = 1.0  # 金額はすべて BB 換算（BB = 1 に固定。SB だけ変えられる）
STACK_STEP = 10.0  # スタック入力の大きい刻み
BET_STEP = 10.0  # ベット額入力の大きい刻み

# 席・カード・ベットを置く楕円の半径（テーブルに対する %）
SEAT_R, CARD_R, BET_R = (41, 41), (29, 27), (20, 18)
CENTER = (50, 48)

# Strategy logic: replace this function with your own implementation.ここに自分の戦略を書く
"""
1. 勝つ確率とポットの得る割合からベットするかを決める

"""


def get_strategy(hole, board, hero_stack, opponent_stacks, pot, call_amount, bb, position, opp_num, street,
                 opp_preflop=None):
    """
    hole            : 自分の手札 ["A♠", "T♥"] のような文字列のリスト（10 は "T"。parse_card / to2 でそのまま読める）
    board           : ボードのカード（0, 3, 4, 5枚）
    （金額はすべて BB 換算。bb は常に 1.0）
    hero_stack      : 自分のスタック
    opponent_stacks : フォールドしていない相手のスタックのリスト
    pot             : ポット（今のストリートで場に出ているベットも含む）
    call_amount     : コールに必要な額（0 ならチェックできる）
    bb              : BB の額
    position        : 自分のポジション（"BTN", "SB", "BB", "UTG", "CO" など）
    opp_num         : フォールドしていない相手の人数
    street          : 0 = プリフロップ, 1 = フロップ, 2 = ターン, 3 = リバー
    opp_preflop     : フォールドしていない相手それぞれが、プリフロップで出した合計額（BB、ブラインド込み）
                      opponent_stacks と同じ順番。例: [1.0, 3.0] → 1人目は BB のまま、2人目は 3BB
                      手動入力のときは分からないので None
    """

    if opp_num == 0:
        return "CHECK", 0.0


    if street == 0:   # プリフロップ時
        preflop_prob = pd.read_csv(f"./preflop_probability/opponent-{opp_num}.csv")
        hand = toSO(hole[0], hole[1])
        p, equ = preflop_prob[preflop_prob['hand'] == hand].iloc[0][["win-prob", "equity"]]

        if call_amount > 0:  # 自分がコールするのに払わないといけない場合
            # コールするべきかをkelly基準で求める
            b = (pot + call_amount * (opp_num - 1)) / call_amount   # ポット額 = 今のポット + 相手 x 全員がコールしたとするとき
            f = kelly(equ, b)
            if f < 0:   # 勝率とコール額があっていないため、フォールド
                return "FOLD", 0.0
            else:
                _P = pot + call_amount*(opp_num-1)
                x = equ*(hero_stack - call_amount) - (1-equ)*(hero_stack + _P) / opp_num

            if x <= call_amount:
                return "CALL", call_amount
            else:
                # 10BB以下で、計算した値が自分のスタックと相手の一番大きいスタック以下の値を出すように
                return "RAISE", min(max(10*BB, 5*call_amount), call_amount + x, hero_stack, max(opponent_stacks))
        else:    # 自分がBBのとき、checkができる場合
            # 最終的なスタックの log の期待値が最大になるベット額 x を求め,
            # 1BBより大きいならベット、小さいならコール
            x = equ*hero_stack - (1-equ)*(hero_stack+pot) / opp_num
            if x >= 1:
                return "RAISE", min(x, hero_stack, max(opponent_stacks))
            else:
                return "CHECK", 0.0

    elif street >= 1:
        strong = 0.0   # 相手の強さ。すべての手1326個に対して、上位どれくらいを持っているか
        if opp_preflop is None:
            strong=1.0
        else:
            opp_bet = max(opp_preflop)
            if opp_bet < 3:
                strong = 0.50
            elif opp_bet < 6:
                strong = 0.25
            elif opp_bet < 12:
                strong = 0.10
            else:
                strong = 0.05

        p, t, equ = postflop_prob(hole, board, opp_num=opp_num, strong=strong)

        if call_amount > 0:  # 自分がコールするのに払わないといけない場合
            # コールするべきかをkelly基準で求める
            b = (pot + call_amount * (opp_num - 1)) / call_amount   # ポット額 = 今のポット + 相手 x 全員がコールしたとするとき
            f = kelly(equ, b)
            if f < 0:   # 勝率とコール額があっていないため、フォールド
                return "FOLD", 0.0
            else:
                _P = pot + call_amount*(opp_num-1)
                x = equ*(hero_stack - call_amount) - (1-equ)*(hero_stack + _P) / opp_num

            if x <= call_amount:
                return "CALL", call_amount
            else:
                # 10BBかポット+ コール額の大きい方以下で、計算した値が自分のスタックと相手の一番大きいスタック以下の値を出すように
                return "RAISE", min(max(10*BB, pot + call_amount), call_amount + x, hero_stack, max(opponent_stacks))
        else:    # 自分がBBのとき、checkができる場合
            # 最終的なスタックの log の期待値が最大になるベット額 x を求め,
            # 1BBより大きいならベット、小さいならコール
            x = equ*hero_stack - (1-equ)*(hero_stack+pot) / opp_num
            if x >= 1:
                return "RAISE", min(x, pot*2, hero_stack, max(opponent_stacks))
            else:
                return "CHECK", 0.0



def kelly(p: float, b: float):
    """
    ケリー基準によりどれくらいをベット・コールすべきかを判定する関数
    """

    return (b*p - (1 - p)) / b

# ---------------------------------------------------------------------------
# 状態
# ---------------------------------------------------------------------------
defaults = {
    "hole": [], "board": [], "target": "hole", "dealer": 0,
    "hero_stack": 100.0, "sb_amount": 0.5, "pot": 1.5, "call_amount": 0.0, "bet_amount": 0.0, "bulk_stack": 100.0,
    "game": None, "undo": [], "start_stacks": None, "hand_id": 0, "board_shown": 0,
}
defaults.update({f"opponent_stack_{i}": 100.0 for i in range(8)})
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


def stack_keys(num_players):
    return ["hero_stack"] + [f"opponent_stack_{i}" for i in range(num_players - 1)]


def seat_name(seat):
    return "自分" if seat == 0 else f"相手 {seat}"


# ---- カード入力 ----
def select_card(card):
    """未選択なら入力先に追加、選択済みならその1枚だけ外す。

    入力先がいっぱいになったら自動で次へ進むので、続けて押すだけで入力できる。
    """
    hole = st.session_state.hole
    board = st.session_state.board
    if card in hole:
        hole.remove(card)
        st.session_state.target = "hole"
        return
    if card in board:
        board.remove(card)
        if len(hole) == 2:
            st.session_state.target = "board"
        return

    if st.session_state.target == "hole" and len(hole) >= 2:
        st.session_state.target = "board"
    if st.session_state.target == "hole":
        hole.append(card)
        if len(hole) == 2:
            st.session_state.target = "board"
    elif len(board) < 5:
        board.append(card)


def set_target(target):
    st.session_state.target = target


def undo_card():
    if st.session_state.target == "board" and st.session_state.board:
        st.session_state.board.pop()
    elif st.session_state.hole:
        st.session_state.hole.pop()
        st.session_state.target = "hole"


def clear_cards(which):
    if which in ("hole", "all"):
        st.session_state.hole = []
        st.session_state.target = "hole"
    if which in ("board", "all"):
        st.session_state.board = []


# ---- スタック ----
def add_stack(key, delta):
    st.session_state[key] = max(0.0, st.session_state[key] + delta)


def apply_bulk_stack(num_players):
    for key in stack_keys(num_players):
        st.session_state[key] = float(st.session_state.bulk_stack)


def write_back_stacks(stacks):
    for key, value in zip(stack_keys(len(stacks)), stacks):
        st.session_state[key] = float(value)


# ---- ハンドの進行 ----
def reset_bet_amount():
    game = st.session_state.game
    if game and game["to_act"] is not None:
        st.session_state.bet_amount = E.legal(game)["min_to"]
    else:
        st.session_state.bet_amount = 0.0


def start_hand(num_players, advance_dealer=False):
    ss = st.session_state
    if advance_dealer:
        ss.dealer = (ss.dealer + 1) % num_players
        clear_cards("all")
    stacks = [ss[k] for k in stack_keys(num_players)]
    ss.start_stacks = stacks
    ss.game = E.new_hand(stacks, ss.dealer, ss.sb_amount, BB)
    ss.dealer = ss.game["dealer"]
    ss.undo = []
    ss.hand_id += 1
    ss.board_shown = len(ss.board)
    if len(ss.hole) < 2:
        ss.target = "hole"
    reset_bet_amount()


def reset_hand(num_players):
    """ディーラーボタンを進めて、カードとハンドをリセットする（配らない）。"""
    ss = st.session_state
    ss.dealer = (ss.dealer + 1) % num_players
    clear_cards("all")
    ss.game = None
    ss.undo = []


def player_action(action):
    ss = st.session_state
    ss.undo.append(copy.deepcopy(ss.game))
    E.act(ss.game, action, ss.get("bet_amount", 0.0))
    if ss.game["finished"]:
        write_back_stacks([p["stack"] for p in ss.game["players"]])
    reset_bet_amount()


def undo_action():
    ss = st.session_state
    if not ss.undo:
        return
    was_finished = ss.game["finished"]
    ss.game = ss.undo.pop()
    ss.game["events"] = []
    if was_finished and ss.start_stacks:
        write_back_stacks(ss.start_stacks)
    reset_bet_amount()


def settle_showdown(n_pots):
    ss = st.session_state
    winners = [ss.get(f"pot_win_{ss.hand_id}_{k}") or [] for k in range(n_pots)]
    ss.undo.append(copy.deepcopy(ss.game))
    E.settle(ss.game, winners)
    write_back_stacks([p["stack"] for p in ss.game["players"]])


def set_bet_amount(value):
    st.session_state.bet_amount = float(max(0.0, round(value, 1)))


# ---------------------------------------------------------------------------
# 描画用ヘルパー
# ---------------------------------------------------------------------------
ANIM_CSS = """<style>
@keyframes pk-deal{from{left:50%;top:48%;opacity:0;transform:translate(-50%,-50%) scale(.4) rotate(-200deg)}}
@keyframes pk-from-seat{from{left:var(--sx);top:var(--sy);opacity:.2;transform:translate(-50%,-50%) scale(.6)}}
@keyframes pk-to-center{to{left:50%;top:48%;opacity:0;transform:translate(-50%,-50%) scale(.5)}}
@keyframes pk-center-to{0%{left:50%;top:48%;opacity:1}85%{opacity:1}100%{left:var(--tx);top:var(--ty);opacity:0}}
@keyframes pk-pop{from{opacity:0;transform:scale(.3) rotateY(90deg)}}
@keyframes pk-pulse{0%,100%{box-shadow:0 0 0 0 rgba(255,209,102,.85)}50%{box-shadow:0 0 0 10px rgba(255,209,102,0)}}
</style>"""


def ellipse(seat, n, radius):
    angle = math.radians(90 + 360 * seat / n)  # 自分(0)を下中央に置き、時計回り
    return CENTER[0] + radius[0] * math.cos(angle), CENTER[1] + radius[1] * math.sin(angle), angle


def card_html(card, w=60, dim=False, back=False, style=""):
    h = int(w * 1.4)
    if back:
        return (
            f'<div style="width:{w}px;height:{h}px;border-radius:6px;display:inline-block;'
            f'border:2px solid #fff;box-shadow:0 2px 5px rgba(0,0,0,.45);'
            f'background:repeating-linear-gradient(45deg,#b02a37 0 5px,#8f1f2b 5px 10px);{style}"></div>'
        )
    if card is None:
        return (
            f'<div style="width:{w}px;height:{h}px;border:2px dashed rgba(255,255,255,.45);'
            f'border-radius:8px;display:inline-block;margin:0 3px;vertical-align:middle;{style}"></div>'
        )
    rank, suit = card[:-1], card[-1]
    rank = "10" if rank == "T" else rank
    filt = "filter:grayscale(1) brightness(.7);" if dim else ""
    return (
        f'<div style="width:{w}px;height:{h}px;background:#fff;border-radius:8px;display:inline-flex;'
        f'flex-direction:column;align-items:center;justify-content:center;margin:0 3px;vertical-align:middle;'
        f'box-shadow:0 2px 6px rgba(0,0,0,.35);color:{SUITS[suit]};font-weight:800;line-height:1.05;{filt}{style}">'
        f'<span style="font-size:{int(w*0.42)}px">{rank}</span>'
        f'<span style="font-size:{int(w*0.42)}px">{suit}</span></div>'
    )


def chips_html(amount, max_per_col=8, w=18):
    """額面ごとに色の違うチップを積んで表示する。"""
    rest = round(amount * 2) / 2
    cols = []
    for denom, color in CHIP_DENOMS:
        k = int(rest // denom + 1e-9)
        rest = round(rest - k * denom, 2)
        if k:
            cols.append((min(k, max_per_col), color))
    if not cols:
        return ""
    html = ['<div style="display:inline-flex;gap:2px;align-items:flex-end">']
    for k, color in cols:
        discs = "".join(
            f'<div style="width:{w}px;height:5px;background:{color};border-radius:3px;margin-top:-1px;'
            f'border:1px solid rgba(0,0,0,.5);box-shadow:inset 0 0 0 1px rgba(255,255,255,.35)"></div>'
            for _ in range(k)
        )
        html.append(f'<div style="display:flex;flex-direction:column">{discs}</div>')
    html.append("</div>")
    return "".join(html)


def badge(text, color, size=13):
    return (f'<div style="display:inline-block;font-size:{size}px;font-weight:800;color:#fff;background:{color};'
            f'border-radius:8px;margin-top:3px;padding:0 7px">{text}</div>')


def table_html(seats, dealer, board, hole, pot_center, street, events, board_new_from, actor):
    """seats: 各席の表示情報の list。"""
    n = len(seats)
    ev = {"deal": None, "bet": set(), "fold": set(), "collect": [], "win": []}
    for e in events:
        if e[0] == "deal":
            ev["deal"] = e[1]
        elif e[0] == "bet":
            ev["bet"].add(e[1])
        elif e[0] == "fold":
            ev["fold"].add(e[1])
        elif e[0] == "collect":
            ev["collect"] += e[1]
        elif e[0] == "win":
            ev["win"] = e[1]
    winners = {seat for seat, amt in ev["win"] if amt > 0}

    actor_text = ""
    if actor is not None:
        actor_text = (f'<div style="margin-top:8px;color:#fff;font-weight:800;font-size:16px">'
                      f'▶ {seat_name(actor)}（{seats[actor]["pos"]}）の番</div>')

    parts = [
        '<div style="position:relative;width:100%;max-width:1200px;aspect-ratio:16/10.5;margin:0 auto;min-width:680px">',
        '<div style="position:absolute;left:9%;top:11%;width:82%;height:74%;border-radius:50%;'
        'background:#5b3a1e;box-shadow:0 8px 24px rgba(0,0,0,.4)"></div>',
        '<div style="position:absolute;left:11%;top:14%;width:78%;height:68%;border-radius:50%;'
        'background:radial-gradient(ellipse at center,#2e8b57 0%,#1d6b40 70%,#155232 100%)"></div>',
        # 中央：ストリート・ボード・ポット
        f'<div style="position:absolute;left:{CENTER[0]}%;top:{CENTER[1]}%;transform:translate(-50%,-50%);'
        f'text-align:center;z-index:1">',
        f'<div style="color:#d8f3dc;font-size:16px;font-weight:700;letter-spacing:.12em;margin-bottom:8px">{street}</div>',
        '<div style="white-space:nowrap">',
    ]
    for i in range(5):
        card = board[i] if i < len(board) else None
        anim = f"animation:pk-pop .45s ease-out {0.12 * (i - board_new_from):.2f}s backwards;" \
            if card and i >= board_new_from else ""
        parts.append(card_html(card, w=58, style=anim))
    parts += [
        "</div>",
        f'<div style="margin-top:10px;display:inline-flex;align-items:center;gap:10px;background:rgba(0,0,0,.4);'
        f'color:#ffd166;padding:4px 16px;border-radius:14px;font-weight:800;font-size:20px">'
        f'{chips_html(pot_center, max_per_col=6, w=16)}<span>POT {pot_center:g} BB</span></div>',
        actor_text,
        "</div>",
    ]

    # 配る順番（SBから時計回りに1枚ずつ×2周）
    deal_index = {}
    if ev["deal"]:
        order = ev["deal"]
        for r in range(2):
            for k, seat in enumerate(order):
                deal_index[(seat, r)] = r * len(order) + k

    for seat, info in enumerate(seats):
        sx, sy, angle = ellipse(seat, n, SEAT_R)
        cx, cy, _ = ellipse(seat, n, CARD_R)
        bx, by, _ = ellipse(seat, n, BET_R)
        is_hero = seat == 0
        w = 46 if is_hero else 34

        # ---- 手札 ----
        if info["has_cards"]:
            for r in range(2):
                offset = (r - 0.5) * (w * 0.75)
                rot = (r - 0.5) * 12
                anim = ""
                if (seat, r) in deal_index:
                    anim = f"animation:pk-deal .45s ease-out {deal_index[(seat, r)] * 0.11:.2f}s backwards;"
                show_face = is_hero and r < len(hole)
                inner = card_html(hole[r] if show_face else None, w=w, back=not show_face,
                                  dim=info["folded"] and is_hero)
                parts.append(
                    f'<div style="position:absolute;left:calc({cx}% + {offset}px);top:{cy}%;'
                    f'transform:translate(-50%,-50%) rotate({rot}deg);z-index:2;{anim}">{inner}</div>'
                )
        if seat in ev["fold"]:  # フォールドしたカードを中央へ捨てるモーション
            for r in range(2):
                parts.append(
                    f'<div style="position:absolute;left:{cx}%;top:{cy}%;transform:translate(-50%,-50%);'
                    f'z-index:2;animation:pk-to-center .6s ease-in forwards">{card_html(None, w=w, back=True)}</div>'
                )

        # ---- 前に出ているベット ----
        if info["bet"] > 0:
            anim = (f"--sx:{sx}%;--sy:{sy}%;animation:pk-from-seat .5s ease-out backwards;"
                    if seat in ev["bet"] else "")
            parts.append(
                f'<div style="position:absolute;left:{bx}%;top:{by}%;transform:translate(-50%,-50%);'
                f'text-align:center;z-index:3;{anim}">{chips_html(info["bet"], max_per_col=6, w=15)}'
                f'<div style="background:rgba(0,0,0,.55);color:#fff;font-size:13px;font-weight:800;'
                f'border-radius:8px;padding:0 6px;margin-top:2px">{info["bet"]:g}</div></div>'
            )
        for c_seat, amount in ev["collect"]:  # ベットをポットへ集めるモーション
            if c_seat == seat:
                parts.append(
                    f'<div style="position:absolute;left:{bx}%;top:{by}%;transform:translate(-50%,-50%);'
                    f'z-index:3;animation:pk-to-center .6s ease-in forwards">{chips_html(amount, 6, 15)}</div>'
                )
        if seat in winners:  # ポットが勝者へ移るモーション
            amount = dict(ev["win"])[seat]
            parts.append(
                f'<div style="position:absolute;left:50%;top:48%;transform:translate(-50%,-50%);z-index:4;'
                f'--tx:{sx}%;--ty:{sy}%;animation:pk-center-to 1s ease-in-out .55s both">'
                f'{chips_html(amount, 8, 18)}</div>'
            )

        # ---- 席 ----
        border = "#ffd166" if is_hero else "#ced4da"
        pulse = ""
        if seat == actor:
            border, pulse = "#ffd166", "animation:pk-pulse 1.3s ease-in-out infinite;"
        if seat in winners:
            border = "#69db7c"
        bg = "#1b263b" if is_hero else "#212529"
        opacity = ".45" if info["folded"] or info["out"] else "1"
        pos = info["pos"]
        pos_color = {"BTN": "#f8f9fa", "BTN/SB": "#f8f9fa", "SB": "#74c0fc", "BB": "#ff8787"}.get(pos, "#ced4da")

        note = ""
        if info["out"]:
            note = badge("不参加", "#495057", 12)
        elif seat in winners:
            note = badge(f"WIN +{dict(ev['win'])[seat]:g}", "#2f9e44")
        elif info["last"]:
            act, amt = info["last"]
            amt_text = f" {amt:g}" if amt and act not in ("SB", "BB") else ""
            note = badge(f"{act}{amt_text}", ACTION_COLOR.get(act, "#495057"))

        pos_html = (f'<div style="display:inline-block;background:{pos_color};color:#111;font-size:13px;'
                    f'font-weight:800;padding:0 9px;border-radius:9px;margin:2px 0">{pos}</div>') if pos else ""
        parts.append(
            f'<div style="position:absolute;left:{sx}%;top:{sy}%;transform:translate(-50%,-50%);'
            f'opacity:{opacity};z-index:5">'
            f'<div style="display:flex;align-items:center;gap:8px;background:{bg};border:3px solid {border};'
            f'border-radius:14px;padding:6px 12px;color:#f8f9fa;box-shadow:0 3px 10px rgba(0,0,0,.45);{pulse}">'
            f'<div style="text-align:center;min-width:84px">'
            f'<div style="font-weight:800;font-size:17px;white-space:nowrap">{seat_name(seat)}</div>{pos_html}'
            f'<div style="font-size:18px;font-weight:800;color:#ffd166">{info["stack"]:g}<span style="font-size:11px;opacity:.8"> BB</span></div>{note}'
            f"</div></div></div>"
        )

        # ---- ディーラーボタン ----
        if seat == dealer:
            dx = cx + 8 * math.cos(angle + math.pi / 2)
            dy = cy + 8 * math.sin(angle + math.pi / 2)
            parts.append(
                f'<div style="position:absolute;left:{dx}%;top:{dy}%;transform:translate(-50%,-50%);'
                f'width:36px;height:36px;border-radius:50%;background:#fff;border:3px solid #adb5bd;'
                f'color:#212529;font-weight:900;font-size:18px;display:flex;align-items:center;'
                f'justify-content:center;box-shadow:0 2px 5px rgba(0,0,0,.5);z-index:4">D</div>'
            )

    parts.append("</div>")
    return "".join(parts)


def card_label(card, selected):
    if selected:
        return f"{card} ✓"
    color = SUIT_LABEL_COLOR[card[-1]]
    return f":{color}[**{card}**]" if color else f"**{card}**"


def stack_input(name, key, disabled):
    """[−10] [入力欄（±1）] [＋10] の1行。"""
    st.markdown(f"**{name}**")
    c1, c2, c3 = st.columns([1, 2.2, 1], gap="small", vertical_alignment="center")
    with c1:
        st.button(f"−{STACK_STEP:g}", key=f"{key}_m10", on_click=add_stack, args=(key, -STACK_STEP),
                  width="stretch", help=f"{STACK_STEP:g} 減らす", disabled=disabled)
    with c2:
        value = st.number_input(f"{name} のスタック（BB）", min_value=0.0, step=1.0, key=key,
                                label_visibility="collapsed", disabled=disabled)
    with c3:
        st.button(f"＋{STACK_STEP:g}", key=f"{key}_p10", on_click=add_stack, args=(key, STACK_STEP),
                  width="stretch", help=f"{STACK_STEP:g} 増やす", disabled=disabled)
    return value


def bet_input(label, disabled):
    """[−10] [ベット額（±1）] [＋10] の1行。"""
    st.markdown(f"**{label}**")
    c1, c2, c3 = st.columns([1, 2.2, 1], gap="small", vertical_alignment="center")
    with c1:
        st.button(f"−{BET_STEP:g}", key="bet_m10", on_click=add_stack, args=("bet_amount", -BET_STEP),
                  width="stretch", disabled=disabled)
    with c2:
        st.number_input(label, min_value=0.0, step=1.0, key="bet_amount",
                        label_visibility="collapsed", disabled=disabled)
    with c3:
        st.button(f"＋{BET_STEP:g}", key="bet_p10", on_click=add_stack, args=("bet_amount", BET_STEP),
                  width="stretch", disabled=disabled)


def show_strategy(action, amount):
    amount_text = f"{amount:g}" if amount else "&nbsp;"
    st.html(
        f'<div style="background:{ACTION_COLOR.get(action, "#495057")};color:#fff;border-radius:14px;'
        f'padding:10px;text-align:center">'
        f'<div style="font-size:13px;opacity:.85">推奨アクション</div>'
        f'<div style="font-size:30px;font-weight:900;letter-spacing:.05em">{action}</div>'
        f'<div style="font-size:18px;font-weight:700">{amount_text}</div></div>'
    )
    st.caption("サンプルのif文による判定です。実際の推奨戦略ではありません。")


# ---------------------------------------------------------------------------
# サイドバー：テーブル設定・スタック
# ---------------------------------------------------------------------------
game = st.session_state.game
hand_live = game is not None and not game["finished"]

with st.sidebar:
    st.header("⚙️ テーブル設定")
    num_players = st.slider("テーブルの人数（自分を含む）", min_value=2, max_value=9, value=9, key="num_players",
                            disabled=hand_live)
    if game is not None and game["n"] != num_players:
        st.session_state.game = game = None
        hand_live = False
    if st.session_state.dealer >= num_players:
        st.session_state.dealer = 0

    st.selectbox(
        "ディーラーボタンの位置",
        options=list(range(num_players)),
        format_func=seat_name,
        key="dealer",
        disabled=hand_live,
    )
    st.button(
        "⏭ ボタンを進めてリセット" + ("（このハンドは破棄）" if hand_live else ""),
        on_click=reset_hand, args=(num_players,), width="stretch",
    )
    st.number_input("SB（BB 換算。BB は 1 で固定）", min_value=0.0, max_value=BB, step=0.1, format="%.2f",
                    key="sb_amount", disabled=hand_live)
    st.caption("金額はすべて BB 換算です（スタック 100 = 100BB）。")

    st.divider()
    st.header("💰 スタック")
    if hand_live:
        st.info("ハンド中はテーブル上で自動計算されます。ハンドが終わると結果がここに反映されます。")

    b1, b2 = st.columns([1.4, 1], vertical_alignment="bottom")
    with b1:
        st.number_input("全員のスタックを一括設定（BB）", min_value=0.0, step=STACK_STEP, key="bulk_stack",
                        disabled=hand_live)
    with b2:
        st.button("全員に適用", on_click=apply_bulk_stack, args=(num_players,), width="stretch",
                  type="primary", disabled=hand_live)

    st.caption(f"入力欄の ＋／－ は 1 ずつ、両側の **−{STACK_STEP:g} / ＋{STACK_STEP:g}** は "
               f"{STACK_STEP:g} ずつ増減。直接入力もできます。")
    side_stacks = [stack_input(seat_name(s), key, hand_live) for s, key in enumerate(stack_keys(num_players))]


# ---------------------------------------------------------------------------
# メイン
# ---------------------------------------------------------------------------
st.html(ANIM_CSS)
st.title("♠ Poker Strategy Advisor")
st.caption("テキサスホールデム / 実戦の記録と進行サポート")

hole, board = st.session_state.hole, st.session_state.board

# ---- テーブルに表示する内容を作る ----
if game is not None:
    seats = [
        {"stack": p["stack"], "bet": p["bet"], "last": p["last"], "folded": p["folded"] and not p["out"],
         "out": p["out"], "pos": game["positions"].get(i, ""), "has_cards": not p["folded"] or i == 0 and not p["out"]}
        for i, p in enumerate(game["players"])
    ]
    if game["finished"]:
        for s in seats:
            s["has_cards"] = False
    dealer = game["dealer"]
    street = "HAND OVER" if game["finished"] else E.STREETS[game["street"]]
    pot_center = E.pot_total(game) if not game["finished"] else 0.0  # 場に出ているベットも含む
    events = game["events"]
    actor = game["to_act"]
else:
    positions = E.seat_positions(side_stacks, st.session_state.dealer)
    seats = [
        {"stack": s, "bet": 0.0, "last": None, "folded": False, "out": s <= 0, "pos": positions.get(i, ""),
         "has_cards": i == 0 and len(hole) > 0}
        for i, s in enumerate(side_stacks)
    ]
    dealer = st.session_state.dealer
    street = "WAITING"
    pot_center = 0.0
    events = []
    actor = None

table_col, panel_col = st.columns([2.8, 1], gap="medium")

with table_col:
    st.html(table_html(seats, dealer, board, hole, pot_center, street, events,
                       st.session_state.board_shown, actor))
# モーションは1回だけ再生する
if game is not None:
    game["events"] = []
st.session_state.board_shown = len(board)

with panel_col:
    # ===================== ハンド開始前 =====================
    if game is None:
        st.subheader("ハンド開始")
        n_live = sum(1 for s in side_stacks if s > 0)
        st.button("🃏 カードを配る（ハンド開始）", on_click=start_hand, args=(num_players,),
                  type="primary", width="stretch", disabled=n_live < 2)
        if n_live < 2:
            st.warning("スタックが残っている人が2人以上必要です。")
        st.caption("配るとブラインドが自動で出され、行動する人の順に進みます。"
                   "自分のハンドは下のカード入力からいつでも入れられます。")

        with st.expander("手動入力で推奨アクションだけ見る"):
            pot = st.number_input("アクション直前のポット（BB、相手のベットを含む）", min_value=0.0, step=1.0, key="pot")
            call_amount = st.number_input("コール必要額（BB）", min_value=0.0, step=0.5, key="call_amount")
            if call_amount > 0 and call_amount <= side_stacks[0]:
                st.metric("コールに必要な勝率（サイドポットなし）", f"{call_amount / (pot + call_amount):.1%}")
            if len(hole) == 2 and len(board) in (0, 3, 4, 5):
                manual_opp = [s for s in side_stacks[1:] if s > 0]
                show_strategy(*get_strategy(
                    hole, board, side_stacks[0], manual_opp, pot, call_amount,
                    bb=BB,
                    position=E.seat_positions(side_stacks, st.session_state.dealer).get(0, ""),
                    opp_num=len(manual_opp),
                    street={0: 0, 3: 1, 4: 2, 5: 3}[len(board)],
                ))
            else:
                st.info("ハンド2枚、ボード0・3・4・5枚を選択すると表示します。")

    # ===================== ハンド終了 =====================
    elif game["finished"]:
        st.subheader("ハンド終了")
        for seat, amount in game["result"]:
            st.success(f"**{seat_name(seat)}** が **{amount:g}** を獲得")
        st.button("▶ 次のハンドを配る（ボタンを進める）", on_click=start_hand, args=(num_players, True),
                  type="primary", width="stretch")
        st.button("↩ 1手戻す", on_click=undo_action, width="stretch", disabled=not st.session_state.undo)

    # ===================== ショーダウン =====================
    elif game["showdown"]:
        st.subheader("ショーダウン")
        st.caption("実際のテーブルで勝った人を、ポットごとに選んでください（複数選ぶと山分け）。")
        pot_list = E.pots(game)
        ready = True
        for k, pot_info in enumerate(pot_list):
            title = "メインポット" if k == 0 else f"サイドポット {k}"
            if len(pot_info["eligible"]) == 1:
                st.markdown(f"**{title}：{pot_info['amount']:g}** → {seat_name(pot_info['eligible'][0])}（自動）")
                continue
            sel = st.pills(f"{title}：{pot_info['amount']:g}", options=pot_info["eligible"],
                           format_func=seat_name, selection_mode="multi", key=f"pot_win_{st.session_state.hand_id}_{k}")
            ready = ready and bool(sel)
        st.button("💰 精算する", on_click=settle_showdown, args=(len(pot_list),), type="primary",
                  width="stretch", disabled=not ready)
        st.button("↩ 1手戻す", on_click=undo_action, width="stretch", disabled=not st.session_state.undo)

    # ===================== アクション中 =====================
    else:
        seat = game["to_act"]
        p = game["players"][seat]
        info = E.legal(game)
        st.subheader(f"{seat_name(seat)}（{game['positions'][seat]}）の番")
        st.caption(f"スタック {p['stack']:g} ／ このラウンドで出した額 {p['bet']:g} ／ "
                   f"ポット合計 {E.pot_total(game):g}")

        need = E.BOARD_NEEDED[game["street"]]
        waiting_board = len(board) < need
        if waiting_board:
            st.warning(f"{E.STREETS[game['street']]} のボードを入力してください（あと {need - len(board)} 枚）。"
                       "下のカード入力から選べます。")

        # 自分の番なら推奨アクション
        rec = None
        if seat == 0:
            if len(hole) == 2 and len(board) in (0, 3, 4, 5):
                opp = [q["stack"] for i, q in enumerate(game["players"]) if i != 0 and not q["folded"]]
                rec = get_strategy(
                    hole, board, p["stack"], opp, E.pot_total(game), info["to_call"],
                    bb=BB,
                    position=game["positions"].get(0, ""),
                    opp_num=len(opp),
                    street=min(game["street"], 3),
                    opp_preflop=[E.preflop_amount(game, i) for i, q in enumerate(game["players"])
                                 if i != 0 and not q["folded"]],
                )
                show_strategy(*rec)
            else:
                st.info("自分のハンドを入力すると推奨アクションが出ます。")
        rec_name = rec[0] if rec else None
        if rec_name == "RAISE":   # 推奨が RAISE でも BET/RAISE ボタンに★を付ける
            rec_name = "BET"

        def mark(name, match):
            return ("★ " if rec_name == match else "") + name

        # BET / RAISE の額
        if info["can_raise"]:
            word = "BET" if info["is_bet"] else "RAISE"
            bet_input(f"{word} の額（BB、このラウンドの合計、{info['min_to']:g}〜{info['max_to']:g}）",
                      waiting_board)
            pot_now = E.pot_total(game)
            sizes = [("MIN", info["min_to"])]
            for label, frac in (("⅓P", 1 / 3), ("½P", 0.5), ("POT", 1.0)):
                to = game["current_bet"] + frac * (pot_now + info["to_call"])
                sizes.append((label, min(max(to, info["min_to"]), info["max_to"])))
            q = st.columns(len(sizes))
            for col, (label, value) in zip(q, sizes):
                with col:
                    st.button(label, on_click=set_bet_amount, args=(value,), width="stretch",
                              key=f"quick_{label}", disabled=waiting_board)
            if rec_name == "BET" and rec[1] > 0:
                st.button(f"推奨額 {p['bet'] + rec[1]:g} をセット", on_click=set_bet_amount,
                          args=(p["bet"] + rec[1],), width="stretch")

        a1, a2 = st.columns(2)
        with a1:
            st.button(mark("FOLD", "FOLD"), on_click=player_action, args=("FOLD",), width="stretch",
                      disabled=waiting_board, type="primary" if rec_name == "FOLD" else "secondary")
        with a2:
            if info["can_check"]:
                st.button(mark("CHECK", "CHECK"), on_click=player_action, args=("CHECK",), width="stretch",
                          disabled=waiting_board, type="primary" if rec_name == "CHECK" else "secondary")
            else:
                st.button(mark(f"CALL {info['call_amount']:g}", "CALL"), on_click=player_action, args=("CALL",),
                          width="stretch", disabled=waiting_board,
                          type="primary" if rec_name == "CALL" else "secondary")
        a3, a4 = st.columns(2)
        with a3:
            if info["can_raise"]:
                word = "BET" if info["is_bet"] else "RAISE"
                amount = min(max(st.session_state.bet_amount, info["min_to"]), info["max_to"])
                st.button(mark(f"{word} → {amount:g}", "BET"), on_click=player_action, args=(word,),
                          width="stretch", disabled=waiting_board,
                          type="primary" if rec_name == "BET" else "secondary")
        with a4:
            st.button(f"ALL-IN {p['stack']:g}", on_click=player_action, args=("ALL-IN",), width="stretch",
                      disabled=waiting_board or p["stack"] <= 0)

        st.button("↩ 1手戻す", on_click=undo_action, width="stretch", disabled=not st.session_state.undo)

    # ---- 履歴 ----
    if game is not None and game["log"]:
        with st.expander("アクション履歴", expanded=False):
            for street_label, s, act, amt in game["log"]:
                amt_text = f" {amt:g}" if amt else ""
                st.markdown(f"- `{street_label}` {seat_name(s)}（{game['positions'].get(s, '')}）**{act}**{amt_text}")


# ---------------------------------------------------------------------------
# カード入力
# ---------------------------------------------------------------------------
st.divider()
st.subheader("🃏 カード入力")

target = st.session_state.target
c1, c2, c3, c4, c5, c6 = st.columns([1.3, 1.3, 1, 1, 1, 1], vertical_alignment="bottom")
with c1:
    st.button(f"✋ 自分のハンド（{len(hole)}/2）", on_click=set_target, args=("hole",), width="stretch",
              type="primary" if target == "hole" else "secondary", key="target_hole")
with c2:
    st.button(f"🂠 ボード（{len(board)}/5）", on_click=set_target, args=("board",), width="stretch",
              type="primary" if target == "board" else "secondary", key="target_board")
with c3:
    st.button("↩ 1枚戻す", on_click=undo_card, width="stretch")
with c4:
    st.button("ハンドをクリア", on_click=clear_cards, args=("hole",), width="stretch")
with c5:
    st.button("ボードをクリア", on_click=clear_cards, args=("board",), width="stretch")
with c6:
    st.button("カードを全部リセット", on_click=clear_cards, args=("all",), width="stretch")

st.caption("カードを続けて押すだけで入力できます（ハンド2枚 → ボード5枚の順に自動で進む）。"
           "色付きの入力先ボタンで入力先を切り替え可。選択済み（✓）をもう一度押すとその1枚だけ解除。")

for suit in SUITS:
    cols = st.columns(13, gap="small")
    for col, rank in zip(cols, RANKS):
        card = rank + suit
        selected = card in hole or card in board
        with col:
            st.button(
                card_label(card, selected),
                key=f"card_{card}",
                on_click=select_card,
                args=(card,),
                width="stretch",
                type="primary" if selected else "secondary",
            )
