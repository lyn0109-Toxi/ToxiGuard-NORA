# NTR v0.23.0 · 신약 구조 예측과 추가 근거의 대조

## 검토 결론

LiverTox 표본 43개에서 간 모델은 양성 13개를 모두 찾았고, 음성 30개 중 28개를 양성으로 분류했다. 기존 모델과 결합 모델의 0.5 기준 판정은 모두 일치했다. **구조 점수만으로 간독성을 판정하지 않는다.** 기본 모델과 임계값은 유지한다. 추가 근거는 별도 열에 기록하며 학습 가중치와 R0–R5에 자동 반영하지 않는다.

<!-- EXTERNAL_FIGURE -->

## 외부 자료와 비교

[NIH LiverTox 마스터 목록](https://www.ncbi.nlm.nih.gov/books/NBK571102/)을 [DILImap의 공개 CSV 사본](https://dilimap.s3.amazonaws.com/public/data/LiverTox.csv)에서 읽었다. [변환 기록](https://dilimap.org/reproducibility/1.1_DataPrep_DILI_Labels.html)에서 사용한 2025년 1월 목록의 1,644행을 기준으로 한다. 최신판으로 자동 갱신되지 않는다. [등급 설명](https://www.ncbi.nlm.nih.gov/books/NBK548392/)에 따라 A·B·C를 양성, E만 음성으로 분류했다. C는 개연성이 있는 경우를 포함한다. 등급이 불확실한 D·E*·X와 누락값은 음성으로 처리하지 않았다.

| 선별 단계 | 제외 | 남음 |
|---|---:|---:|
| 전체 자료 중 수록된 약물 확인 | 330 | 1,314 |
| A·B·C·E 등급 확인 | 458 | 856 |
| P 유형, 영문 단일명과 저분자 후보 선별 | 205 | 651 |
| [FDA DILIrank 2.0](https://www.fda.gov/science-research/liver-toxicity-knowledge-base-ltkb/drug-induced-liver-injury-rank-dilirank-20-dataset) 성분명 토큰 일치 제외 | 543 | 108 |
| PubChem 식별 실패 15개, 여러 CID 4개 제외 | 19 | 89 |
| 크기 초과 9개, 제한 내 토토머 표준화 미완료 7개, 유기 모물질 불명확 2개 제외 | 18 | 71 |
| 세 장기 모델의 모든 분할에서 구조 중복 6개, 골격 중복 22개 제외 | 28 | 43 |

43개는 42개 골격 그룹에 속한다. 표준화 구조·화학 계열·골격 중복을 제거한 후 고정된 두 모델을 평가했다. 승인 연도는 원본 기재값을 사용했다. 일부 복합 치료 사례의 인과관계, 구조 식별과 문헌 중복은 별도로 검토해야 한다. 표본 선별로 인한 편향이 있으며 LiverTox와 FDA 분류는 서로 다른 정의를 사용한다. 독립성이나 규제 적합성에 대한 전문가 승인은 없다.

| 표본 | 양성 / 음성 | 정확도 | 균형정확도 | 민감도 | 특이도 | 오탐 / 미탐 |
|---|---:|---:|---:|---:|---:|---:|
| 전체 43개 | 13 / 30 | 34.9% | 53.3% | 100% | 6.7% | 28 / 0 |
| 기존 적용 범위 안 6개 | 2 / 4 | 66.7% | 75.0% | 100% | 50.0% | 2 / 0 |
| 2022년 이후 승인 6개 | 0 / 6 | 16.7% | 산출 불가 | 산출 불가 | 16.7% | 5 / 0 |

적용 범위와 승인 연도는 일부 중복되는 하위 집합이다. 기존 적용 범위 밖에 있는 37개를 모두 양성으로 예측했다. 전체 균형정확도의 골격 재표집 95% 구간은 50.0~58.6%였다. 분류가 모두 같아 두 모델의 균형정확도 차이는 이 표본에서 0이다. AUROC는 기존 0.603, 결합 0.615였고 Brier 점수는 각각 0.308과 0.306이었다. 이 차이로 모델 우월성을 확정하지 않는다. 심장과 신장 외부 성능은 이번에 평가하지 않았다.

## 공개 근거를 연결한 별도 사례

아래 두 약물은 외부 비교 43개에 포함하지 않았다. 모물질의 총 Cmax는 [DILImap 집계표](https://dilimap.s3.amazonaws.com/public/data/compound_Cmax_values.csv)의 중앙값이며 개인별 노출 추정치가 아니다. 사람 일차 간세포의 생존율 IC10·IC20은 [시험 데이터에서 산출한 반응 농도](https://dilimap.s3.amazonaws.com/public/data/compound_cell_viability_IC10.csv)다. [연구 방법](https://doi.org/10.1038/s41467-025-65690-3)을 함께 확인한다. 대사체에 모물질 수치를 복사하지 않는다. 양쪽 모두의 유리농도가 확인되지 않아 농도비를 계산하지 않았다.

| 모물질 | 총 Cmax 중앙값 (µM) | 간세포 IC10 / IC20 (µM) | 노출 / 시험 CSV 행 |
|---|---:|---:|---:|
| Simvastatin | 0.023890867 | 2.93 / 7.21 | 243 / 245 |
| Celecoxib | 2.5 | 262.68 / 312.24 | 45 / 45 |

- [심바스타틴 제품정보](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=d053fee4-b797-4a82-8865-0b4d08b14990)에 따르면 [활성 산 형태](https://pubchem.ncbi.nlm.nih.gov/compound/64718)가 HMG-CoA 환원효소에 작용한다. 모물질의 신장 점수는 공개 분류와 불일치하며 기존 적용 범위 밖이다.
- 셀레콕시브는 [모물질의 COX-2 작용](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=59f495e8-3cea-9d98-e063-6394a90a89d4)을 [대사체의 근거](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=0e8484a8-04a6-4be3-8c5c-1883b0490d53)와 구분한다. 대사체 구조는 [PubChem CID 9908776](https://pubchem.ncbi.nlm.nih.gov/compound/9908776)이다.

<!-- CASE_FIGURES -->

## 앱에서 검토하기

1. 첫 화면의 **기존 약물로 예측 검증**에서 **간독성 외부 비교** 또는 **대사체·NAMs 사례**를 선택한다. 자료 사용 시 PNG와 함께 숫자 및 출처가 담긴 CSV·JSON을 보관한다.
2. 새 물질은 **SMILES·SDF로 신약 예측**을 실행한 후 저장한 단일 구조의 **대사체·표적·노출·NAMs 통합 검토**를 연다. **추가 근거 입력**에서 장기와 분석물을 지정하고 출처를 함께 기입한다. 예측은 구조만을 사용한다. 추가 근거는 해석과 확인 항목에만 사용한다.
3. 장기별 기존 기준 자료와 구조가 일치하면 같은 골격을 제외한 OOF 점수를 표시한다. 미수록 구조에는 배포 가중치로 산출한 frozen 점수를 표시한다. 기존 계열만 중복되는 경우 판정을 보류한다. 서로 다른 구조의 점수 차이는 대사에 따른 독성 증감의 추정량이 아니다.
4. 출처와 지표가 맞고 같은 분석물의 시험 유리 반응농도와 사람 유리 Cmax가 있을 때에만 단위를 맞춰 나눈다. 총농도, 명목 농도, 약효 수치, 부등호, 서로 다른 분석물은 허용되지 않는다. 사용자가 지정한 분석물과 원문의 일치 여부는 전문가가 확인해야 한다. 결과는 조건부 농도비이며 임상 안전역, NOAEL 또는 권장 용량으로 해석하지 않는다.
5. 추가 근거는 세션과 별도 다운로드에만 남는다. 저장 프로젝트의 평가 입력, 승인을 포함하는 근거 체계, R0–R5 판정은 바뀌지 않는다. 공개 앱에는 비공개 자료를 입력하지 않는다.

## 재현

- [분석 계획](LIVERTOX_PROTOCOL_KR.md)을 고정한 후 NIH 사본과 FDA 원본을 대조했다. 별도 사전 등록 연구로 간주하지 않는다.
- 앱 저장소에서 `python -m unittest discover -s tests -p test_linked_evidence.py -v`로 외부 구조 43건을 모두 다시 예측한다. `python scripts/export_linked_evidence.py`로 배포 데이터에서 그림과 표를 내보낸다.
- 재구축 시 `validation_reports/nme23/raw`에 위 CSV 사본을 `LiverTox.csv`로, FDA 원본을 `dilirank_2.xlsx`로 둔다. `python scripts/build_livertox_challenge.py --fetch-pubchem`은 해시가 일치하는 공개 목록만 질의한다. 고정 캐시가 있으면 옵션 없이 실행한다. 자료 업데이트로 식별 결과가 달라지면 해시와 제외 내역을 다시 검토한다.
- 사례 원문을 재검사하려면 위의 두 DILImap CSV와 [구조 대응표](https://dilimap.s3.amazonaws.com/public/data/compound_DILI_labels.csv)를 같은 폴더에 두고 `python scripts/export_linked_evidence.py --raw validation_reports/nme23/raw`를 실행한다. 원본 파일은 검증 자료 ZIP에 포함하지 않았다.
