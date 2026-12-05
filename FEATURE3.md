# 기능 3 - 맞춤형 적정가 및 감가 예측

이 폴더는 팀 프로젝트 **누가누가저렴한가** 중 기능 3을 독립적으로 구현한 코드입니다.
그래픽보다 데이터 전처리, 적정가 계산, 미래 시세 예측 모델과 팀 연동 인터페이스에 초점을 맞췄습니다.
제안서의 단순 선형회귀는 최소 요구사항으로만 보고, 실제 데이터가 적을 때도 과적합을 줄이도록 모델을 고도화했습니다.

## 설치 및 실행

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe feature3_demo.py --save-chart
.\.venv\Scripts\python.exe -m pytest -q
```

## 팀 코드에서 호출

```python
from feature3 import run_feature3

result = run_feature3(
    listings_df=feature2_listings,
    feature2_result=feature2_result,
    user_options={
        "model": "WH-1000XM5",
        "condition": "중",
        "usage_months": 18,
        "accessories": "일부 누락",
        "months_ahead": 3,
    },
    history_df=price_history,
)
```

GUI에서는 `result["cards"]`, `result["figure"]`, `result["explanation"]`을 사용하면 됩니다.
전체 계산 성공 여부와 예측 가능 여부는 각각 `result["status"]["success"]`,
`result["status"]["forecast_available"]`로 확인합니다.

## 현재 적정가 모델

- `model` 열이 없어도 제목에서 세부 모델명, 저장용량, 메모리, 배터리 상태,
  화면 크기, 연결 방식, 구성품 상태를 추출
- 현재 시장 시세: 동일 모델의 유효 매물 가격 중앙값
- 현재 적정가: 시장 시세 × 상태 × 사용 기간 × 구성품 가중치
- 동일 모델의 비교 매물이 30건 이상이면 정형 특성 기반 로그 가격 Ridge 후보를 학습
- 마지막 20% 시점 홀드아웃에서 강건 중앙값 기준보다 2% 이상 개선될 때만 Ridge를 자동 채택
- Ridge가 검증을 통과하지 못하거나 새 모델이면 기존 중앙값·축소 가중치로 자동 폴백
- 상태·구성품 표본이 충분하면 실제 그룹 중앙값 비율을 학습
- 표본이 적으면 규칙 가중치 쪽으로 축소하여 과적합 방지
- 권장 구매/판매가: 가격의 중앙절대편차(MAD)에 따른 동적 협상 폭
- 판매완료 매물이 충분하면 등록가보다 실제 거래가를 우선 사용

## 미래 시세 모델

- `sold_price`는 `sold_at`, `transaction_price`는 `transaction_date`와 연결
- `past_price`는 `past_date`가 있을 때만 과거 관측값으로 사용
- 날짜가 없는 `past_price`는 현재 가격에서 파생된 값일 수 있어 자동 제외
- 월별 중앙값 시계열 생성
- `최근값 유지`, `선형 추세`, `강건 추세(Theil-Sen)`, `감쇠 추세` 후보 비교
- 미래 데이터를 학습에 사용하지 않는 rolling-origin 시계열 검증
- 검증 MAE가 가장 좋은 모델을 선택하되 점수가 비슷하면 단순한 모델 우선
- 예측 최소 조건: 서로 다른 3개월 이상, 유효 관측 6건 이상
- 검증 오차와 가격 변동성을 사용한 미래 예상 가격 범위 제공
- 먼 미래일수록 예상 범위가 넓어짐
- 요청 기간이 관측 기간보다 길면 감쇠 추세를 사용하고 신뢰도를 `low`로 제한
- `R²`는 참고값으로만 사용하고 예측 모델 선택은 검증 오차로 결정

## 추가 반환 정보

- `weight_sources`: 규칙값인지 실제 데이터 기반 가중치인지 표시
- `model_selection`: 현재가 모델, Ridge 검증 MAPE, 기준 모델 MAPE와 사용 특성
- `forecast_weights`: 현재 기준 시세와 미래 이력의 조건 차이를 분리한 보정값
- `summary.fair_price_low/high`: 현재 적정가 참고 범위
- `depreciation.selected_model`: 선택된 예측 모델
- `depreciation.model_scores`: 후보 모델별 검증 오차
- `depreciation.predicted_price_lower/upper`: 맞춤 미래 예상 범위
- `data_quality`: 현재가와 예측 데이터의 품질 점수
- `status.price_basis`: 등록가, 판매완료 매물 표시가, 실제 거래가 또는 기능 2 집계값 구분

현재 비교 매물이 이미 사용자의 조건으로 필터링돼 있으면 `baseline_matches_condition=True`를,
과거 가격 이력까지 같은 조건으로 필터링돼 있으면 `history_matches_condition=True`를 전달합니다.
구성품과 사용 기간도 같은 방식으로 `*_matches_accessories`, `*_matches_usage` 옵션을 사용할 수 있습니다.

`status=판매완료`만 있는 게시물 가격은 실제 협상 완료가가 아닐 수 있으므로
`sold_listing`으로 구분합니다. 실제 거래가를 확보했다면 `sold_price` 또는
`transaction_price` 열로 전달해야 `transaction` 데이터로 평가됩니다.

가중치는 수업 프로젝트용 초기값이며 실제 시장에서 검증된 수치가 아닙니다.
로그 가격 Ridge도 합성 데이터 검증을 통과한 경우에만 사용하며, 최종 정확도는 실제 거래
데이터로 다시 측정해야 합니다. 데이터가 부족하거나 검증 성능이 나쁘면 기존 축소 추정과
강건 중앙값으로 자동 전환됩니다.
