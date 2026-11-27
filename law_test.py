# -*- coding: utf-8 -*-
"""
법제처 국가법령정보 Open API 실습 스크립트
- 「식품등의 표시기준」(식약처 고시)을 검색하고
- 최신 본문을 받아서
- 키워드(예: 감미료, 당류)가 들어간 조문/별표만 뽑아 보여줍니다.

실행:  python law_test.py
       python law_test.py --oc 내아이디 --keyword 감미료
설치 필요 없음 (파이썬 3.8 이상 기본 기능만 사용)
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request

BASE_HOSTS = ["https://www.law.go.kr", "http://www.law.go.kr"]


def call_api(path, params):
    """API 호출 → JSON(dict) 반환. JSON이 아니면 원문 일부를 보여주고 종료."""
    query = urllib.parse.urlencode(params)
    last_err = None
    for host in BASE_HOSTS:
        url = f"{host}{path}?{query}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read().decode("utf-8", errors="replace")
            break
        except Exception as e:  # https 실패 시 http로 한 번 더
            last_err = e
    else:
        sys.exit(f"[연결 실패] {last_err}")

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        print("[응답이 JSON이 아니에요] 서버가 보낸 내용 앞부분:")
        print(raw[:500])
        print("\n→ OC(인증값)가 맞는지, open.law.go.kr에서 API 신청이 승인됐는지,"
              " 등록한 IP/도메인이 지금 PC와 같은지 확인해 주세요.")
        sys.exit(1)


def walk(obj):
    """JSON 안의 모든 dict를 순회 (응답 구조가 조금 달라도 동작하도록)."""
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def texts(obj):
    """값 안의 문자열을 전부 펼쳐서 반환."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from texts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from texts(v)


def first(d, *keys):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oc", help="open.law.go.kr에서 발급받은 OC 값(가입 이메일의 @ 앞부분)")
    ap.add_argument("--name", default="식품등의 표시기준", help="찾을 행정규칙(고시) 이름")
    ap.add_argument("--keyword", help="본문에서 찾을 단어 (예: 감미료, 당류, 알레르기)")
    args = ap.parse_args()

    oc = args.oc or input("OC 값을 입력하세요 (가입 이메일의 @ 앞부분): ").strip()
    keyword = args.keyword or input("본문에서 찾을 단어 (예: 감미료): ").strip() or "감미료"

    # ① 목록 조회: 이름으로 고시 검색 (현행만)
    print(f"\n① '{args.name}' 검색 중...")
    res = call_api("/DRF/lawSearch.do", {
        "OC": oc, "target": "admrul", "type": "JSON",
        "query": args.name, "search": 1, "nw": 1, "display": 20,
    })
    items = [d for d in walk(res) if "행정규칙일련번호" in d and "행정규칙명" in d]
    if not items:
        print("검색 결과가 없어요. 응답 원문:")
        print(json.dumps(res, ensure_ascii=False)[:800])
        return

    for i, d in enumerate(items, 1):
        print(f"  {i}. {d['행정규칙명']} | {first(d, '행정규칙종류')} | "
              f"발령 {first(d, '발령일자')} | 시행 {first(d, '시행일자')} | "
              f"일련번호 {d['행정규칙일련번호']}")

    # 이름이 정확히 같은 것을 우선 선택
    target = next((d for d in items if d["행정규칙명"].replace(" ", "") == args.name.replace(" ", "")), items[0])
    serial = target["행정규칙일련번호"]
    print(f"\n→ 선택: {target['행정규칙명']} (일련번호 {serial})")

    # ② 본문 조회
    print("\n② 본문 받는 중...")
    body = call_api("/DRF/lawService.do", {
        "OC": oc, "target": "admrul", "type": "JSON", "ID": serial,
    })
    out_file = f"{args.name.replace(' ', '_')}_{serial}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(body, f, ensure_ascii=False, indent=2)

    info = next((d for d in walk(body) if "시행일자" in d or "발령번호" in d), {})
    print(f"  발령번호: {first(info, '발령번호')} | 발령일자: {first(info, '발령일자')} | "
          f"시행일자: {first(info, '시행일자')}")
    print(f"  전체 원문을 '{out_file}' 파일로 저장했어요.")

    # ③ 키워드 검색: 조문 + 별표
    print(f"\n③ '{keyword}'가 들어간 부분")
    articles = [t for d in walk(body) if "조문내용" in d for t in texts(d["조문내용"])]
    hits = [t.strip() for t in articles if keyword in t]
    print(f"\n  [조문] {len(hits)}건")
    for t in hits[:15]:
        print("  - " + (t[:300] + " …" if len(t) > 300 else t).replace("\n", "\n    "))

    tables = [d for d in walk(body) if "별표제목" in d]
    print(f"\n  [별표] 전체 {len(tables)}개 중 관련 있는 것")
    for d in tables:
        title = str(first(d, "별표제목"))
        content = " ".join(texts(d.get("별표내용", "")))
        if keyword in title or keyword in content:
            print(f"  - {title}")
            link = first(d, "별표서식PDF파일링크", "별표서식파일링크")
            if link:
                print(f"    파일: https://www.law.go.kr{link}" if str(link).startswith("/") else f"    파일: {link}")

    print("\n완료! 🎉  다른 단어로 다시 찾으려면:  python law_test.py --keyword 당류")


if __name__ == "__main__":
    main()
