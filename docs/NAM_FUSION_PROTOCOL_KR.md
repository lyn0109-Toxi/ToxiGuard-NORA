# NAMs 실측자료 결합 평가 계획 · v0.24.0

## 비교 방법

- 기존 FDA 분류 3종과 NME replay의 5개 골격 분할을 유지한다. 평가 1개, 다음 순번 보정 1개, 나머지 학습 3개로 구성한다. 화학 계열과 골격 중복을 검사한다. 기존 고정 시험 세트는 별도로 계산한다. 같은 모집단이므로 합산하지 않는다. LiverTox 독립 골격 43종은 간 외부 점검에만 쓴다.
- NIH Tox21의 12가지 세포 시험 중 8개 이상 결과가 있거나, 간에 한해 DILImap 사람 간세포 생존율 IC10(µM)이 있는 경우를 동일 표본으로 비교한다. 활성 1, 비활성 0, 누락·상충은 ?로 보존한다. 입체화학을 유지한 유기 모체 일치만 허용한다. 장기 분류, 이름, ID, 노출, 출처, 결측 여부를 입력 특성으로 쓰지 않는다.
- 기존 Morgan 분류기의 보정 logit에 실측치 기여도를 더한다. 계수는 학습 표본의 SMILES 유래 표준화 물성 20개를 함께 넣은 L2 로지스틱 회귀(C=0.1)로 추정한다. 실측치는 채널별로 관측된 학습 평균을 빼고 누락 기여도는 0으로 둔다. IC10은 −log10(µM)로 변환한다. 학습에서 변이가 없는 채널은 제외한다. 물성의 중복 가산은 하지 않는다.
- 기존 0.5, 기존 점수에 판정 기준만 조정, 결합 0.5, 결합 및 기준 조정(주 비교)을 나란히 본다. 보정 세트에서 기존 0.5 대비 민감도 손실을 5%p 이내로 제한하며 특이도를 최대화한다. 동률은 민감도, 0.5와의 거리 순으로 정한다. 두 클래스가 없으면 0.5를 유지한다. 평가 표본에서 같은 제한이 보장되지는 않는다.
- 적용 범위 점검은 기존 범위와 분리한다. 기존 범위 밖에서 Tox21 10종 이상 관측, 학습 물성 4개 범위 내, 서로 다른 학습 골격 3개 이상에서 Tanimoto ≥0.20 및 공통 측정 ≥8개 중 일치율 ≥87.5%를 모두 충족하면 추가 검토군이다. 실측 비활성끼리 일치할 수 있어 검증된 적용 범위로 간주하지 않는다.
- 장기별 정분류율, 균형정확도, 민감도, 특이도, 오탐 및 미탐, AUROC, AP, Brier를 보고한다. 정확도 및 균형정확도 차이는 동일 골격 묶음 1,000회 복원추출로 95% 구간을 구한다. 전체·추가군·기존 범위 내·고정 시험·외부 점검은 분리한다. 원래 경보와 R0–R5는 유지하고 결과 불일치는 검토 대상으로 표시한다.

## 결과 및 배포 결정

- 동일 0.5에서 987건 중 오탐 199→195, 미탐 67→69였다. 장기별 정확도 차이의 95% 구간이 모두 0을 포함했다. 주 비교인 결합 + 기준 조정은 오탐 190건, 미탐 79건이었다. 기준만 조정한 기존 모델은 오탐 184건, 미탐 89건이었다. 오탐 감소를 모두 시험값의 효과로 해석할 수 없다.
- 고정 시험군에서 같은 기준으로 오탐은 50건으로 같았고 미탐은 8→11건이었다. LiverTox 43개 중 실측값이 연결된 11개에서 두 방법 모두 음성 5개 전체를 오탐했다. 자료 선택 편향과 낮은 특이도로 성능 개선을 확정하지 않는다.
- 앱의 기본 비교 화면은 실측값만 추가한 0.5 기준이다. 기준을 조정한 주 비교와 대조군도 함께 제공한다. 원래 모델의 경보를 보존한다. 개별 신약의 독성 확률·안전 용량·NOAEL을 추정하거나 시험 면제를 판정하지 않는다.
- 기존 범위 571건과 별개인 추가 검토군 182건 중 139건은 관측된 Tox21 채널이 모두 비활성이었다. 기존 범위 내에서 실제 결합 평가가 가능한 경우는 341건이다. 평가하지 못한 결과에 음성값을 부여하지 않는다. 검토군 확대와 성능이 확인된 적용 범위를 구분한다.

## 자료 및 재현 방법

1. [NIH Tox21](https://tripod.nih.gov/tox21/challenge/data.jsp)의 [MoleculeNet 배포본](https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/tox21.csv.gz), [DILImap 원자료](https://dilimap.org/datasets.html)에서 [PHH IC10](https://dilimap.s3.amazonaws.com/public/data/compound_cell_viability_IC10.csv)과 [구조 대응표](https://dilimap.s3.amazonaws.com/public/data/compound_DILI_labels.csv)를 받는다. [DILImap 논문](https://doi.org/10.1038/s41467-025-65690-3). 동일 파일명으로 raw 폴더에 둔다. 빌드는 SHA-256 일치를 요구한다.
2. Tox21은 7,831개 레코드에서 실제 관측 77,946개와 결측 16,026개를 분리한다. 기존 구조 처리 기준으로 정규화할 수 없는 289개를 제외했다. 동일 모체 17개에 대해 합치고 상충 6개 채널을 미측정 처리했다. IC10 숫자 148건 중 모체에 연결된 142개 구조를 사용한다. 이름 대응은 공백 제거와 대소문자 통일 후 유일한 구조만 허용한다. 새로운 입력은 단일 구조를 요구한다. 염과 제형에 따른 영향은 추정하지 않는다.
3. 장기별 참조 분류의 이진화·제외 기준은 [기존 검증 문서](NME_REPLAY_KR.md), 간 외부 세트 정의는 [별도 계획](LIVERTOX_PROTOCOL_KR.md)을 따른다. [DILIrank 2.0](https://www.fda.gov/science-research/liver-toxicity-knowledge-base-ltkb/drug-induced-liver-injury-rank-dilirank-20-dataset), [DICTrank](https://www.fda.gov/science-research/bioinformatics-tools/drug-induced-cardiotoxicity-rank-dictrank-dataset), [DIRIL](https://www.fda.gov/science-research/bioinformatics-tools/drug-induced-renal-injury-list-diril-dataset)을 사용한다. Tox21은 공통 세포 활성 신호를 제공한다. 심근·신세뇨관 특이 시험은 포함하지 않는다. 간 IC10은 별도 간세포 시험 농도다.
4. RDKit 2026.09.3 및 scikit-learn 1.10.0에서 `python scripts/build_nam_fusion.py raw validation_reports/rebuild`를 실행한다. 모델과 프로필을 data 폴더에 있는 배포본과 대조한다. 모델 SHA-256은 nora/nam_fusion.py에 고정했다. 플랫폼별 수치 차이에 유의한다. 실행 시 학습하지 않는다.
5. `python scripts/export_nam_fusion.py validation_reports/nam_fusion_v0.24.0`으로 평가표와 그림을 만든다. CSV에서 baseline은 기존 0.5, control은 기존 기준 조정, fusion_half는 결합 0.5, fusion은 결합 기준 조정이다. ic10_used가 참인 행만 IC10을 입력으로 쓴다. 개별 점수의 신뢰구간은 산출하지 않았다.
