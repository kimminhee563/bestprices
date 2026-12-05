# bestprices · 누가누가저렴한가

중고 어플에서 가장 싼 매물을 찾을 수 있게 도와주는 프로그램.
여러 중고거래 플랫폼(당근 · 번개장터 · 중고나라)의 매물을 한곳에서 비교하는 tkinter 데스크톱 프로그램이다.

## 실행

```powershell
python -m pip install -r requirements.txt
python main.py                         # 기본 데이터(data/synthetic_listings_3000.csv)로 실행
python main.py data/모은데이터.csv       # 다른 CSV로 실행
python -m unittest discover tests      # 테스트
python -m pytest -q                    # 기능3 포함 전체 테스트
```

기능1(태그 검색)과 GUI 자체는 Python 기본 라이브러리만 사용한다.
기능3 분석에는 pandas, NumPy, Matplotlib가 필요하므로 `requirements.txt`를 설치한다.

## 폴더 구조

```
main.py                 실행 파일
data/
  synthetic_listings_3000.csv  기본 데이터: 가상 매물 3,000건
  sample_listings.csv          이전 버전 예시 매물 187건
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
  fair_price_dialog.py  기능3 적정가·감가 예측 입력 및 결과 화면
feature3/               기능3 분석 엔진
  product_features.py   제목에서 세부 모델·용량·배터리·구성품 추출
  price_estimator.py    데이터 적응형 현재 적정가·협상 범위
  structured_price_model.py 시간순 검증을 거친 로그 가격 Ridge 후보
  forecast_models.py    후보 예측 모델과 시계열 교차검증
  depreciation_predictor.py 미래 시세·예상 가격 범위
  service.py            GUI 및 다른 기능에서 호출하는 공개 인터페이스
tests/test_tag_search.py
tests/test_feature3.py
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
| `past_price` | int | 선택 | 날짜가 확인된 과거 표시가. `past_date`와 함께 사용 |
| `past_date` | str | 선택 | `past_price`의 관측 시점 `YYYY-MM-DD` |
| `sold_price` | int | 선택 | 실제 판매 완료 금액 |
| `sold_at` | str | 선택 | 실제 판매 완료 시점 `YYYY-MM-DD` |
| `date` | str | 선택 | 현재 매물 등록일 `YYYY-MM-DD` |
| `url` | str | 필수 | 원본 게시글 링크 |
| `brand` | str | 필수 | 브랜드 태그 |
| `model` | str | 권장 | 제목에서 추출한 정확한 모델명 (기능3 동일 모델 필터) |
| `color` | str | 필수 | 색상 태그 (여러 개는 `실버/화이트`) |
| `condition` | str | 필수 | 상태 태그 (`미개봉`, `S급`, `사용감있음` …) |
| `components` | str | 선택 | 풀박스·본체만 등 구성품 태그 |
| `region` | str | (추가) | 지역. 기능1의 지역 태그용 |

- `brand`·`color`·`condition`에 적힌 값이 우선이고, 표기는 대표값으로 맞춘다 (`흰색`→화이트, `사용감있음`→B급).
- 품목 태그는 `item_name` 값을 우선한다.
- 모델·출시연도·용량·메모리·크기·배터리 성능·구성품·특징·거래방법 태그는 제목에서 자동으로 추출한다. 새 모델은 `core/tag_rules.py`에 추가.
- 프로그램이 실제로 읽을 때 꼭 필요한 열은 `platform`, `title`, `price` 세 개다.

## 기능1: 태그 검색 동작

1. 큰 범위로 검색: `무선 헤드셋` → 별칭을 확장해서 매칭. `아이폰 15`처럼 숫자는 앞 단어에 붙여 정확히 검색
2. 결과에 있는 태그를 그룹별로 표시 (플랫폼, 품목, 브랜드, 모델, 상태, 색상, 출시연도, 용량, 메모리, 크기, 배터리 성능, 구성품, 특징, 거래방법, 거래상태, 지역)
3. 태그를 고르면 범위가 좁혀짐: 같은 그룹은 OR, 다른 그룹끼리는 AND. 가격 범위와 정렬도 지원.

## 기능2·3 연결 방법

`TagSearchEngine.results()`가 현재 조건에 맞는 매물(`Listing` 목록)을 돌려주고,
`to_records(results)`로 바꾸면 위 CSV 명세와 같은 키의 dict 목록이 된다 (`pd.DataFrame(...)`으로 바로 변환 가능).
`gui/main_window.py`의 `open_market_summary()`는 기능2 연결 자리다.
기능3은 `open_fair_price()`에서 `FairPriceDialog`로 연결되어 현재 검색 결과와 선택 태그를 분석 엔진에 전달한다.

## 기능3: 맞춤형 적정가 및 감가 예측

- 동일 모델의 매물 중앙값과 상태·사용기간·구성품 보정으로 현재 적정가를 계산한다.
- 모델 열이 없어도 제목에서 아이폰 세대, 맥북 칩, 용량, 배터리 상태 등을 추출한다.
- 비교 매물이 30건 이상이면 로그 가격 Ridge를 시간순 검증하고, 중앙값 기준보다 개선될 때만 자동 채택한다.
- 가격 분산에 따라 권장 구매가·판매가의 협상 폭을 자동 조정한다.
- 최근값 유지, 선형 추세, 강건 추세, 감쇠 추세를 rolling-origin 방식으로 비교한다.
- 선택 모델의 점 예측뿐 아니라 검증 오차와 외삽 위험을 반영한 예상 가격 범위를 제공한다.
- 등록가, 판매완료 매물 표시가, 실제 거래가를 구분하고 데이터 품질과 신뢰도를 표시한다.
- 날짜가 없는 `past_price`는 감가 이력으로 사용하지 않아 정답 유출과 잘못된 시점 연결을 방지한다.

세부 입출력 구조와 단독 실행법은 [`FEATURE3.md`](FEATURE3.md)를 참고한다.
