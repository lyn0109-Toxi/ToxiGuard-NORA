# 공개 문헌 케이스: 사람 Liver-Chip의 DILI 예측

검토일: 2026-12-10. 외부 참고문헌: Ewart 외, *Performance assessment and economic analysis of a human Liver-Chip for predictive toxicology*, Communications Medicine 2, 154 (2022), [DOI: 10.1038/s43856-022-00209-1](https://doi.org/10.1038/s43856-022-00209-1).

COU는 소분자 약물의 사람 약인성 간손상(DILI) 예측이다. 연구는 독성·비독성 약물 27개를 눈가림하고 870개 칩을 평가했다. [연구 설계와 본문](https://www.nature.com/articles/s43856-022-00209-1). 전체 설계와 구분하여, 단백결합 보정과 MOS-like 임계값 375를 적용한 **두 donor 공통 18개 약물**의 결과는 TP 13, FN 2, TN 3, FP 0이다. 보고된 민감도 87%(13/15), 특이도 100%(3/3)는 이 분석 조건에 해당한다. [원문 Table 6, PDF 12쪽](https://www.nature.com/articles/s43856-022-00209-1.pdf#page=12).

임계값은 민감도를 높이면서 위양성을 피하도록 연구 자료에서 선택했다. 따라서 이를 독립적인 전향적 검증 성능이나 새로운 화합물의 안전 확률로 해석하지 않는다. 음성 약물 분모는 3개이며, 관측 범위 밖 성능이나 별도 신뢰구간을 추정하지 않았다. [단백결합 보정 분석](https://www.nature.com/articles/s43856-022-00209-1).

앱에서는 이 논문을 **`external_reference`**로만 분류한다. 한 논문을 독립 근거 두 집단으로 세거나 고객 제품의 원자료로 승격하지 않는다. 아래 자료와 현재 COU의 전문가 검토 없이 고객 제품에 R4/R5를 부여하지 않는다. 이 문헌 요약은 FDA 수용, 업체 허가 또는 동물시험 면제를 입증하는 사례가 아니다.

| 앱 필드 | 문헌에서 검토할 내용 | 고객 제품 검토에 추가로 필요한 자료 |
|---|---|---|
| `context_of_use` | 소분자 DILI COU | 후보·제품 버전·배치·임상 질문·적용범위 |
| `nam_assay` | Liver-Chip·기능 readout | 고정 프로토콜·대조군·donor/lot·반복/외부 시험실 원자료 |
| `product.human_cmax`, `nam_assay.measured_exposure` | 단백결합 보정 | 실제 유리·세포내 노출과 임상 PK·QIVIVE/PBPK 연결 |
| `review_metadata.nam_external_validation`, `review_metadata.nam_false_negative_characterized` | Table 6의 조건부 성능 | 사전 고정 임계값·참조 판정·원자료·오차/위음성 검토; boolean 자동 확정 금지 |
| `review_metadata.independence_groups`, `review_metadata.expert_review_snapshot` | 외부 문헌 1건 | 고객 독립 원자료집단 확인·현재 snapshot의 검토자/범위/일시 |
