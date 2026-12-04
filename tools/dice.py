#!/usr/bin/env python3
"""TRPG GM 주사위 도구. 실제 난수(secrets)로 굴리고, 판정 단계를 계산하고, 기록을 남긴다.

판정:  dice.py check --label 잠입 --mod 민첩=2 --mod 은신=3 --mod 달빛=-1 --dc 15 [--adv|--dis] [--log FILE] [--secret]
일반:  dice.py roll 2d6+3 [--label 피해] [--log FILE]
공개:  dice.py reveal 17 --log FILE      (봉한 굴림을 풀어 보여 주고 기록에 풀린 줄을 남긴다)

결과는 봉해서(Base64) 찍는다. 플레이어 화면에 명령 출력이 그대로 보이기 때문이다.
  🎲#17 bj00IHQ9NiBkYz0xMyByPTEgaz0w
봉한 글은 짧은 ASCII다: n=자연값 t=합계 dc=DC r=단계(0 대실패 · 1 실패 · 2 대가를 치른 성공 · 3 성공 · 4 대성공) k=(n+t)%10 검산.
일반 굴림은 t=합계 k=t%10. 공개할 굴림은 reveal로 풀어 쓰고, 비공개 굴림은 GM만 풀어 읽는다.
기록(--log)도 봉한 채로 남고, reveal 하면 풀린 줄이 덧붙는다. --plain 을 주면 예전처럼 바로 찍는다.
"""
import argparse, base64, json, os, re, secrets, sys, datetime

TIERS = ["대실패", "실패", "대가를 치른 성공", "성공", "대성공"]


def d(sides):
    return secrets.randbelow(sides) + 1


def tier_of(total, dc, nat):
    m = total - dc
    t = 4 if m >= 10 else 3 if m >= 0 else 2 if m >= -4 else 1 if m > -10 else 0
    if nat == 20:
        t = min(4, t + 1)
    elif nat == 1:
        t = max(0, t - 1)
    return TIERS[t]


def b64(s):
    return base64.b64encode(s.encode("utf-8")).decode("ascii")


def next_id(path):
    if path:
        if not os.path.exists(path):
            return 1
        with open(path, encoding="utf-8") as f:
            return sum(1 for _ in f) + 1
    return secrets.randbelow(9000) + 1000


def log(path, rec):
    if path:
        rec["at"] = datetime.datetime.now().isoformat(timespec="seconds")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def emit(a, rec, line, short):
    """봉해서 찍고 봉해서 적는다. --plain 이면 예전처럼."""
    if a.plain:
        log(a.log, rec)
        print(line)
        return
    rid = next_id(a.log)
    rec["line"] = line
    log(a.log, {"id": rid, "sealed": b64(json.dumps(rec, ensure_ascii=False)), "secret": bool(rec.get("secret"))})
    print(f"🎲#{rid} {b64(short)}")


def cmd_reveal(a):
    with open(a.log, encoding="utf-8") as f:
        for ln in f:
            r = json.loads(ln)
            if r.get("id") == a.id and "sealed" in r:
                rec = json.loads(base64.b64decode(r["sealed"]).decode("utf-8"))
                line = rec.pop("line")
                rec.update(id=a.id, revealed=True)
                log(a.log, rec)
                print(line)
                return
    sys.exit(f"봉한 굴림 #{a.id} 없음")


def cmd_check(a):
    if a.adv and a.dis:
        a.adv = a.dis = False  # 유리와 불리는 상쇄
    rolls = [d(20), d(20)] if (a.adv or a.dis) else [d(20)]
    nat = max(rolls) if a.adv else min(rolls)
    mods = []
    for m in a.mod or []:
        name, _, val = m.rpartition("=")
        mods.append((name or "수정", int(val)))
    total = nat + sum(v for _, v in mods)
    dice = f"d20({nat})" if len(rolls) == 1 else f"2d20({rolls[0]},{rolls[1]}→{nat} {'유리' if a.adv else '불리'})"
    parts = " ".join(f"{'+' if v >= 0 else '−'}{abs(v)}[{n}]" for n, v in mods)
    line = f"🎲 [{a.label}] {dice} {parts} = {total}".replace("  ", " ")
    rec = {"type": "check", "label": a.label, "rolls": rolls, "nat": nat, "mods": dict(mods), "total": total, "secret": a.secret}
    if a.dc is not None:
        t = tier_of(total, a.dc, nat)
        line += f" vs DC {a.dc} → {t}"
        if nat in (1, 20):
            line += f" (자연 {nat})"
        rec.update(dc=a.dc, tier=t)
    short = f"n={nat} t={total}"
    if a.dc is not None:
        short += f" dc={a.dc} r={TIERS.index(rec['tier'])}"
    short += f" k={(nat + total) % 10}"
    emit(a, rec, line + ("  ※비공개 굴림" if a.secret else ""), short)


def cmd_roll(a):
    expr = a.expr.replace(" ", "").lower()
    if not re.fullmatch(r"[+-]?(\d*d\d+|\d+)([+-](\d*d\d+|\d+))*", expr):
        sys.exit(f"잘못된 주사위 식: {a.expr}")
    total, shown = 0, []
    for sign, term in re.findall(r"([+-]?)(\d*d\d+|\d+)", expr):
        s = -1 if sign == "-" else 1
        if "d" in term:
            n, sides = term.split("d")
            rs = [d(int(sides)) for _ in range(int(n or 1))]
            total += s * sum(rs)
            shown.append(f"{sign or '+'}{term}({','.join(map(str, rs))})")
        else:
            total += s * int(term)
            shown.append(f"{sign or '+'}{term}")
    line = f"🎲 [{a.label}] {' '.join(shown).lstrip('+')} = {total}"
    emit(a, {"type": "roll", "label": a.label, "expr": expr, "total": total}, line, f"t={total} k={total % 10}")


p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)
c = sub.add_parser("check")
c.add_argument("--label", default="판정")
c.add_argument("--mod", action="append")
c.add_argument("--dc", type=int)
c.add_argument("--adv", action="store_true")
c.add_argument("--dis", action="store_true")
c.add_argument("--secret", action="store_true")
c.add_argument("--log")
c.add_argument("--plain", action="store_true")
c.set_defaults(f=cmd_check)
r = sub.add_parser("roll")
r.add_argument("expr")
r.add_argument("--label", default="굴림")
r.add_argument("--log")
r.add_argument("--plain", action="store_true")
r.set_defaults(f=cmd_roll)
v = sub.add_parser("reveal")
v.add_argument("id", type=int)
v.add_argument("--log", required=True)
v.set_defaults(f=cmd_reveal)
a = p.parse_args()
a.f(a)
