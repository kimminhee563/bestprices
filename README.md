# bestprices · 누가누가저렴한가

중고 어플에서 가장 싼 매물을 찾을 수 있게 도와주는 프로그램.
여러 중고거래 플랫폼(당근 · 번개장터 · 중고나라)의 매물을 한곳에서 비교하는 tkinter 데스크톱 프로그램이다.

## 실행

```powershell
python main.py                         # 기본 데이터(data/synthetic_listings_3000.csv)로 실행
python main.py data/모은데이터.csv       # 다른 CSV로 실행
python -m unittest discover tests      # 테스트
```

기능1(태그 검색)과 GUI는 Python 기본 라이브러리만 사용한다 (추가 설치 없음).

## 폴더 구조

```
main.py                 실행 파일
data/
  synthetic_listings_3000.csv  기본 데이터: 가상 매물 3,000건 (팀 CSV 명세 형식)
  sample_listings.csv          처음 만든 예시 매물 187건 (이전 버전)
core/                   화면과 분리된 로직
  data_loader.py        CSV → Listing 객체 (CSV 명세: CSV_COLUMNS)
  tag_rules.py          제목에서 태그를 뽑는 키워드 사전 (모델·브랜드·색상·상태…)
  tag_search.py         기능1: 태그 검색 구체화
gui/                    tkinter 화면
  main_window.py        메인 화면 조립 + 기능2·3 연결 자리
  tag_panel.py          왼쪽 '태그로 좁혀보기' 패널
  result_view.py        오른쪽 검색 결과 표
  detail_dialog.py      매물 상세 창
  widgets.py            공용 위젯 (태그 칩, 줄바꿈 배치, 스크롤 영역)
  theme.py              색상 · 글꼴 · 스타일
tests/test_tag_search.py
```

## CSV 형식 (팀 공통 명세)

| 열 | 형식 | 구분 | 설명 |
|---|---|---|---|
| `listing_id` | str | 필수 | 매물 고유 ID (`DG_1024`, `BJ_8831`, `JN_…`) |
| `platform` | str | 필수 | 당근 / 번개장터 / 중고나라 |
| `item_name` | str | 필수 | 검색 품목명 (`무선 헤드셋`) |
| `title` | str | 필수 | 매물 게시글 제목 |
| `price` | int | 필수 | 현재 거래 가격 (원) |
| `status` | str | 권장 | 판매중 / 예약중 / 판매완료 |
| `past_price` | int | 선택 | 과거 판매 금액 또는 직전 거래가 (기능3) |
| `date` | str | 선택 | 등록일 또는 거래 시점 `YYYY-MM-DD` (기능3) |
| `url` | str | 필수 | 원본 게시글 링크 |
| `brand` | str | 필수 | 브랜드 태그 |
| `color` | str | 필수 | 색상 태그 (여러 개는 `실버/화이트`) |
| `condition` | str | 필수 | 상태 태그 (`미개봉`, `S급`, `사용감있음` …) |
| `region` | str | (추가) | 지역. 기능1의 지역 태그용 |

- `brand`·`color`·`condition`에 적힌 값이 우선이고, 표기는 대표값으로 맞춘다 (`흰색`→화이트, `사용감있음`→B급).
- 품목 태그는 `item_name` 값을 그대로 쓴다.
- 모델·출시연도·용량·메모리·크기·배터리 성능·구성품·특징·거래방법 태그는 제목에서 자동으로 추출한다. 새 모델은 `core/tag_rules.py`에 추가.
- 프로그램이 실제로 읽을 때 꼭 필요한 열은 `platform`, `title`, `price` 세 개다.

## 기능1: 태그 검색 동작

1. 큰 범위로 검색: `무선 헤드셋` → 별칭을 확장해서(헤드셋 → 헤드폰·이어폰) 매칭. `아이폰 15`처럼 숫자는 앞 단어에 붙여서 찾음
2. 결과에 있는 태그를 그룹별로 표시 (플랫폼, 품목, 브랜드, 모델, 상태, 색상, 출시연도, 용량, 메모리, 크기, 배터리 성능, 구성품, 특징, 거래방법, 거래상태, 지역)
3. 태그를 고르면 범위가 좁혀짐: 같은 그룹은 OR, 다른 그룹끼리는 AND. 가격 범위와 정렬도 지원.

## 기능2·3 연결 방법

`TagSearchEngine.results()`가 현재 조건에 맞는 매물(`Listing` 목록)을 돌려주고,
`to_records(results)`로 바꾸면 위 CSV 명세와 같은 키의 dict 목록이 된다 (`pd.DataFrame(...)`으로 바로 변환 가능).
`gui/main_window.py`의 `open_market_summary()`(기능2)와 `open_fair_price()`(기능3)에 있는 `TODO` 자리에 각자의 화면을 연결하면 된다.
