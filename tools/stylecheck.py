#!/usr/bin/env python3
"""GM 서술 문체 점검 도구. 한국어 서술에서 몰려 나오는 버릇을 세어 보여 준다(rules/style.md 6.2).

글을 고치지 않는다. 세기만 한다. 위쪽 항목의 기준값은 이 저장소에서 정한 경험칙이다.
"im-not-ai" 표시가 붙은 항목은 .claude/skills/humanize-korean(epoko77-ai, MIT)의 분류 번호를 따른다.
그쪽 수치는 칼럼·에세이로 잰 것이라 소설 서술에는 참고로만 쓴다.

  stylecheck.py 파일.md                      글 전체를 점검
  stylecheck.py --log 세션로그.md --last 5    세션 로그의 마지막 GM 서술 5개를 점검
  echo "글" | stylecheck.py -                표준 입력
  stylecheck.py --log ... --lexicon          걸리는 낱말 점검도 함께 (humanize-korean 어휘 사전)
  stylecheck.py --log ... --dump             점검 대상 글만 출력 (다른 도구에 넘길 때)
"""
import argparse, os, re, statistics, subprocess, sys, tempfile

# (이름, 정규식, 1000자당 이 수를 넘으면 표시)
PATTERNS = [
    ("뒤집기 틀(~이 아니다. ~다 / ~가 아니라)", r"(?:이|가|은|는|도|것은|것이)?\s?아니다\.|(?:이|가|것이|게)\s?아니라", 1.2),
    ("여운 조각(그뿐이다·한참·아직은 등)", r"(?:^|[.!?\"”]\s)(?:그뿐이다|그것뿐이다|한참|아직은|지금은 그뿐이다|그게 전부다|그것이 대답이다)\.", 0.8),
    ("비유(~같다·~처럼·~듯)", r"같다|같은|같이|처럼|듯이|듯하다|듯한|듯\s|마냥", 4.0),
    ("감각 채우기(냄새·향)", r"냄새|내음|향이|향기|비린내", 1.5),
    ("풀이하는 서술자", r"라는 뜻이다|는 뜻이다|인 모양이다|한 모양이다|는 것이다\.|것을 안다\.|셈이다\.", 1.5),
    ("걸러 쓰기(~것을 본다·느낀다)", r"것을 (?:본다|느낀다|안다|깨닫는다|알아챈다)|것이 (?:보인다|느껴진다)", 1.5),
    ("단골 표현(반 박자·한 박자·아주 조금·처음으로)", r"반 박자|한 박자|아주 조금|처음으로|저도 모르게", 2.0),
    # 아래는 im-not-ai(humanize-korean) 분류에서 서술문에 쓸 만한 것
    ("연결어미 뒤 쉼표 [im-not-ai C-11]", r"(?:고|며|지만|면서|아서|어서), ", 4.0),
    ("번역투(~에 대해·~에 의해·가지고 있다) [A]", r"에 대해서?|에 의해|에 있어서?|와 관련하여|과 관련하여|가지고 있다|을 통해|를 통해", 1.5),
    ("이중 피동(~되어지다·보여지다) [A-8]", r"되어[지진]|보여[지진]|[가-힣]지게 된다", 0.3),
    ("진행형 겹침(~고 있다) [E-2]", r"고 있다\.", 2.0),
    ("결산·성찰 부사(결국·비로소·어쩌면·더 이상) [D-9·D-13·A-24]", r"결국|비로소|어쩌면|더 이상", 1.5),
    ("'~적' 추상 체인 [F-5]", r"[가-힣]{1,3}적(?:인)? [가-힣]", 2.0),
    ("닳은 은유 낱말(잠식·움켜쥐다·짓누르다 등) [D-14]", r"잠식|청사진|적신호|경고등|신호탄|움켜쥐|뿌리내리|짓누르|짓눌", 0.5),
    ("감각 술어 평가(서늘하다·아프다·묵직하다) [D-14]", r"(?:말|목소리|시선|눈빛|침묵|대답|물음)[은는이가] (?:서늘|차갑|아프|묵직|무겁|날카롭)", 0.8),
]
TRIPLE = re.compile(r"[^\s,.!?\"“”]{1,10}(?:고|며)?, [^\s,.!?\"“”]{1,10}(?:고|며)?, (?:그리고 )?[^,.!?\"“”]{1,16}[다요.]|\S+[와과] \S+[와과] \S+")

SKIP_PREFIX = ("🎲", "📍", "✦", "♥", "◆", ">", "#", "|", "**※", "**▶", "- ", "---")


def gm_blocks(text):
    """세션 로그에서 GM 서술 블록만 뽑는다."""
    blocks, cur, on = [], [], False
    for line in text.splitlines():
        if line.startswith("**◆ GM**"):
            if cur:
                blocks.append("\n".join(cur))
            cur, on = [], True
            continue
        if line.startswith(("**▶", "**※", "## ", "> 변동", "> ⟲")):
            if cur:
                blocks.append("\n".join(cur))
            cur, on = [], False
            continue
        if on:
            cur.append(line)
    if cur:
        blocks.append("\n".join(cur))
    return blocks


def clean(text):
    """판정 블록, 상태줄, 알림 줄을 걷어 내고 지문과 대사만 남긴다."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            out.append("")
            continue
        if s.startswith(SKIP_PREFIX) or re.match(r"^\s{2,}(d20|2d20|\d*d\d)", line):
            continue
        out.append(s)
    return "\n".join(out)


def sentences(par):
    parts = re.split(r"(?<=[.!?])[\"”]?\s+", par)
    return [p for p in parts if len(p.strip()) > 1]


def report(text):
    body = clean(text)
    pars = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    chars = sum(len(p) for p in pars)
    if chars < 200:
        print("점검할 서술이 너무 짧다(200자 미만).")
        return
    k = chars / 1000
    flags = 0
    print(f"문단 {len(pars)}개 · {chars}자\n")
    print(f"{'항목':<38}{'횟수':>4}  {'1000자당':>7}")
    joined = "\n".join(pars)
    for name, pat, limit in PATTERNS:
        hits = re.findall(pat, joined, flags=re.M)
        rate = len(hits) / k
        mark = "  ← 많다" if rate > limit else ""
        flags += bool(mark)
        print(f"{name:<38}{len(hits):>4}  {rate:>7.1f}{mark}")
    triples = TRIPLE.findall(joined)
    rate = len(triples) / k
    mark = "  ← 많다" if rate > 2.0 else ""
    flags += bool(mark)
    print(f"{'셋씩 늘어놓기':<38}{len(triples):>4}  {rate:>7.1f}{mark}")

    # 같은 낱말 되풀이: 손버릇 낱말과, 유난히 자주 나온 어절
    crutch = [("꼴", r"꼴"), ("낯", r"낯"), ("한 번·한 차례", r"한 번|한 차례"), ("한참", r"한참"),
              ("그것은·그것이", r"그것[은이]"), ("천천히", r"천천히"), ("조금", r"조금"),
              ("줄(대열·조목)", r"(?<![가-힣])줄(?=[이을은의에 ,.]|$)|[가-힣] 줄(?=[이을은의에 ,.])|끝줄|앞줄|넉 줄|한 줄"), ("값", r"값"), ("몫", r"몫"), ("숨(여러 뜻)", r"숨"), ("셈", r"셈")]
    over = [(n, len(re.findall(pat, joined))) for n, pat in crutch]
    over = [(n, c) for n, c in over if c / k > 0.5]
    if over:
        flags += 1
        print("손버릇 낱말(1000자당 0.5 넘음): " + ", ".join(f"{n} {c}회" for n, c in over) + "  ← 많다")
    stop = set("당신은 당신이 당신의 당신을 당신 그는 그가 그의 그녀는 그녀가 그녀의 있다 한다 않는다 없다 것이다 그리고 그러고는 그러나 그것을 것을 것이 것은 수 있는 하는 하고 그 이 저 제 한 두 더 다 안 못".split())
    freq = {}
    for w in re.findall(r"[가-힣]{2,}", joined):
        if w in stop:
            continue
        freq[w] = freq.get(w, 0) + 1
    top = [(w, c) for w, c in sorted(freq.items(), key=lambda x: -x[1]) if c / k > 0.8][:8]
    if top:
        print("자주 나온 어절(참고): " + ", ".join(f"{w} {c}" for w, c in top))

    # 문단 끝: 대사로 끝나는 비율, 짧은 단언으로 끝나는 비율
    end_quote = sum(1 for p in pars if p.rstrip().endswith(('"', "”")))
    short_end = 0
    for p in pars:
        ss = sentences(p)
        if len(ss) >= 2 and len(ss[-1]) <= 14 and not ss[-1].rstrip().endswith(('"', "”")):
            short_end += 1
    n = len(pars)
    for name, cnt, limit in (("문단을 대사로 닫음", end_quote, 0.5), ("문단을 짧은 단언으로 닫음", short_end, 0.34)):
        ratio = cnt / n
        mark = "  ← 많다" if n >= 4 and ratio > limit else ""
        flags += bool(mark)
        print(f"{name:<38}{cnt:>4}  {ratio:>6.0%}{mark}")

    # 문단 길이가 너무 고른가
    if n >= 4:
        lens = [len(p) for p in pars]
        cv = statistics.pstdev(lens) / statistics.mean(lens)
        mark = "  ← 고르다" if cv < 0.3 else ""
        flags += bool(mark)
        print(f"{'문단 길이 들쭉날쭉함(변동계수)':<38}{'':>4}  {cv:>7.2f}{mark}")

    # 비슷한 길이의 문장이 셋 이상 이어지는 곳
    runs = 0
    for p in pars:
        ls = [len(s) for s in sentences(p)]
        run = 1
        for a, b in zip(ls, ls[1:]):
            if a and abs(a - b) / max(a, b) <= 0.2:
                run += 1
                if run == 3:
                    runs += 1
            else:
                run = 1
    mark = "  ← 많다" if runs / k > 1.5 else ""
    flags += bool(mark)
    print(f"{'비슷한 길이 문장 3연속':<38}{runs:>4}  {runs / k:>7.1f}{mark}")

    # im-not-ai E-1: 긴 문장이 거의 없는가 / E-2: 같은 종결이 넷 이상 이어지는가
    allsent = [s.strip() for p in pars for s in sentences(p)]
    narr = [s for s in allsent if not s.startswith(('"', "“"))]
    if len(narr) >= 20:
        longs = sum(1 for s in narr if len(s) >= 100)
        ratio = longs / len(narr)
        mark = "  ← 드물다" if ratio < 0.02 else ""
        flags += bool(mark)
        print(f"{'100자 넘는 지문 문장 [E-1]':<38}{longs:>4}  {ratio:>6.0%}{mark}")
    ends, run, eruns = [re.sub(r"[.!?\"”’' ]+$", "", s)[-2:] for s in narr], 1, 0
    for a, b in zip(ends, ends[1:]):
        if a == b:
            run += 1
            if run == 4:
                eruns += 1
        else:
            run = 1
    mark = "  ← 많다" if eruns / k > 0.5 else ""
    flags += bool(mark)
    print(f"{'같은 종결 4문장 연속 [E-2]':<38}{eruns:>4}  {eruns / k:>7.1f}{mark}")

    print(f"\n표시 {flags}개. " + ("버릇이 몰려 있다. 다음 서술에서 줄일 것." if flags >= 3 else "몰려 있지는 않다." if flags else "걸린 것 없음."))
    print("세는 것은 겉모양뿐이다. 판단은 rules/style.md를 따른다.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", help="점검할 글 파일, 또는 - (표준 입력)")
    ap.add_argument("--log", help="세션 로그 파일. GM 서술만 뽑아 점검한다")
    ap.add_argument("--last", type=int, default=5, help="--log와 함께: 마지막 GM 서술 몇 개를 볼지 (기본 5)")
    ap.add_argument("--lexicon", action="store_true", help="humanize-korean 어휘 사전으로 걸리는 낱말도 본다")
    ap.add_argument("--dump", action="store_true", help="세지 않고, 점검 대상 글(지문과 대사)만 출력한다")
    a = ap.parse_args()
    if a.log:
        blocks = gm_blocks(open(a.log, encoding="utf-8").read())
        if not blocks:
            sys.exit("GM 서술을 찾지 못했다.")
        text = "\n\n".join(blocks[-a.last:])
        if not a.dump:
            print(f"{a.log} — 마지막 GM 서술 {min(a.last, len(blocks))}개\n")
    elif a.path == "-":
        text = sys.stdin.read()
    elif a.path:
        text = open(a.path, encoding="utf-8").read()
    else:
        ap.error("파일이나 --log 가운데 하나가 필요하다")
    if a.dump:
        print(clean(text))
        return
    report(text)
    if a.lexicon:
        lexicon(clean(text))


def lexicon(body):
    """vendored humanize-korean의 어휘 레이어를 돌려 걸리는 낱말을 보여 준다."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "skills", "humanize-korean", "scripts", "lexical_layer.py")
    if not os.path.exists(script):
        print("\n어휘 점검: .claude/skills/humanize-korean 이 없어 건너뛴다.")
        return
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as f:
        f.write(body)
    try:
        r = subprocess.run([sys.executable, "-I", script, "hints", "--input", f.name, "--genre", "essay"], capture_output=True, text=True, timeout=60)
        print("\n" + (r.stdout.strip() or r.stderr.strip() or "어휘 점검: 걸린 낱말 없음."))
        print("\n어휘 사전은 칼럼·보고서 기준이다. 실물을 가리키는 쓰임(실제 숨결, 실제 틈)은 그대로 둔다.")
    finally:
        os.unlink(f.name)


if __name__ == "__main__":
    main()
