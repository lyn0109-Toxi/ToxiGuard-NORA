# ToxiGuard NTR v0.36.0

**기존 약물로 예측 검증 → 신장 외부 검증**에서 공개 대조군 31건과 72시간 세포 생존율 자료를 각각 검토합니다. 추가 검토량을 맞춰 오탐과 미탐을 비교하고, 구조 예측에서는 정확히 일치한 공개 기록을 확인합니다. [출처와 검증 결과](docs/AKI_KR.md)

**기존 약물로 예측 검증 → 신장 유사물질 비교**에서 실제 참조 약물의 구조 3개와 공개 분류, 오탐·미탐을 대조합니다. 한영 전환 시 검색어와 선택값을 유지합니다. [결과와 해석](docs/ANALOGUES_KR.md)

**기존 약물로 예측 검증 → 신장 미탐 분석**에서 추가 검토의 효과와 오탐을 비교합니다. SMILES·SDF 예측 후 **신장 실측과 판정 보류 사유**를 열면 수송체와 근위세뇨관 관측값을 따로 볼 수 있습니다. [신장 검증 결과](docs/RENAL_KR.md)

**기존 약물로 예측 검증 → 노출·오탐 검증**에서 구조, 실측, 사람 노출을 결합한 전략과 간 미세조직 연구를 비교합니다. SMILES·SDF 예측 후 **실측·노출 검토와 미팅 보고서**에서 농도와 보류 사유를 확인하고 PDF를 받으세요. [방법과 한계](docs/MARGIN_KR.md)

**기존 약물로 예측 검증 → 민감도·오탐 비교**에서 간·심장·신장별 오류와 별도 hERG 패치클램프 3,348건을 비교합니다. SMILES·SDF 예측 후 **NAM 시험 검토 순서 보기**를 선택하면 실측 불일치와 자료 공백을 먼저 확인할 수 있습니다. 기존 경보를 유지합니다. [검증 결과와 한계](docs/SENSITIVE_KR.md)

**기존 약물로 예측 검증 → 그래프·시험 대조**에서 분자 그래프 모델과 공개 시험 8종을 비교합니다. FDA 의약품 분류는 별도로 검증합니다. SMILES·SDF 예측 후 **그래프 모델과 공개 시험 8종 보기**에서 실측 결과와 예측의 불일치를 확인하세요. [방법과 검증 결과](docs/GRAPH_NAMS_KR.md)

**기존 약물로 예측 검증 → 앙상블·불확실성**에서 간·신장별로 실측 연결 전후의 성능, 미탐과 오탐을 비교합니다. 구조별 검토 목록은 기존 경보를 유지합니다. 구조 예측 후 **앙상블·부분구조·추천 시험 보기**에서 점수 변화 지도와 추가 시험 후보를 확인하세요. [검증 방법과 결과](docs/ORGAN_ENSEMBLE_KR.md)

**기존 약물로 예측 검증 → 미탐·보류 검토**에서 놓친 양성과 추가 오탐, 해석 보류 이유를 확인합니다. 신장 외부 문헌은 PubChem 구조까지 대조하며 근위세뇨관 실측은 별도로 비교합니다. **간·신장 점수 변화 보기**에서 해당 구조의 경보와 보류 상태를 볼 수 있습니다. [방법과 결과](docs/ORGAN_REVIEW_KR.md)

**기존 약물로 예측 검증 → 간·신장 점수 보정**에서 구조, 실측값, 유리 Cmax, 보정 결과를 비교합니다. 구조 예측 후 **간·신장 점수 변화 보기**를 선택하면 공개 자료나 직접 입력한 시험값으로 대조합니다. 고정 시험군에서 정확도가 하락해 기존 경보를 유지합니다. [검증 방법과 한계](docs/ORGAN_CALIBRATION_KR.md)

**기존 약물로 예측 검증 → 노출·외부 비교 → QT 결합 ML**에서 구조, hERG 결합시험, 사람 유리 Cmax의 기여와 오류 사례를 확인합니다. 구조 예측 후 **사람 Cmax와 실측농도 비교**에서 해당 구조의 연구 점수를 열 수 있습니다. 직접 입력 시 노출은 선택 사항입니다. [외부 검증 결과 및 해석](docs/QT_EXPOSURE_ML_KR.md)

**기존 약물로 예측 검증 → 노출·외부 비교**에서 약물을 검색하고 심장 결합시험과 간세포 시험, 사람 노출을 확인합니다. 구조 예측 후 **사람 Cmax와 실측농도 비교**를 선택해도 됩니다. 부정맥 위험 분류와 신고 신호를 별도로 대조하며 문헌 배수를 안전역으로 해석하지 않습니다. [외부 자료와 검증 결과](docs/EXPOSURE_VALIDATION_KR.md)

**기존 약물로 예측 검증 → 심장·신장 실측**에서 심근세포, 사람 근위세뇨관 영상, hERG 이온 흐름 결과를 대조합니다. 구조 예측 후 **심근세포·세뇨관·hERG 실측 비교**를 열면 공개 자료를 연결하고 같은 시험법의 실측값도 입력할 수 있습니다. 각 모델은 별도 연구용이며 기존 경보를 유지합니다. [자료와 한계](docs/ORGAN_NAMS_KR.md)

**기존 약물로 예측 검증 → NAMs 결합 ML**에서 Tox21·DILImap과 연결된 장기별 987건의 오탐·미탐을 비교합니다. 구조 예측 후 **SMILES와 NAMs 실측값으로 비교**를 선택하면 공개 자료를 자동 대조하거나 별도 실측값으로 계산합니다. 고정 시험에서 미탐이 늘어 기존 경보와 R0–R5를 유지합니다. [방법과 한계](docs/NAM_FUSION_PROTOCOL_KR.md)

**기존 약물로 예측 검증**에서 **간독성 외부 비교**와 **대사체·NAMs 사례**를 선택할 수 있습니다. 저장한 단일 구조에는 대사체와 약리 표적, 장기별 NAM 시험 반응 및 사람 노출을 별도로 연결합니다. [43개 구조 비교 및 공개 사례 해석](docs/LINKED_REVIEW_KR.md)

첫 화면의 **기존 약물로 예측 검증**에서 1,044개 표준화 구조의 간·심장·신장 분류를 대조합니다. 약물별 SMILES와 공개 분류, 오탐·미탐, 적용 범위, 모델별 지표와 95% 구간을 확인하고 PNG·CSV·JSON을 받으세요. [검증 설계와 결과](docs/NME_REPLAY_KR.md)

### 기존 물질 독성 검토

첫 화면에서 **기존 물질 독성 검토**에 영문명·동의어, CAS 번호(`50-78-2`) 또는 PubChem 식별번호(`CID:2244`)를 입력하세요. 복수 후보는 물질을 선택한 뒤 검토합니다. 공개 검색어는 외부로 전송되므로 비공개 코드는 입력하지 마세요.

**공개 근거 바로 보기**는 아래 물질을 독립된 새 프로젝트로 엽니다. 외부 검색 없이도 선택된 자료를 볼 수 있습니다. 다섯 물질은 한글명으로도 검색할 수 있습니다. 기존 검토를 계속하려면 **성분 검색·저장 검토**에서 불러오세요.

| 물질 | CAS | 내장 근거 |
|---|---|---|
| 아세트아미노펜 | 103-90-2 | [DailyMed 간손상 경고](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=05618d62-ebec-4d30-989d-999891977e0e) |
| 아스피린 | 50-78-2 | [DailyMed 위출혈 경고](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=f7a5d612-443c-4701-ad3b-8eb53c87bece), [ICH S5(R3) 48쪽 랫드 발생독성 표](https://database.ich.org/sites/default/files/S5-R3_Step4_Guideline_2020_0218.pdf#page=48) |
| 이부프로펜 | 15687-27-1 | [DailyMed 신장·심혈관 경고](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=b1e75287-b78b-48ec-bae2-92190a47ce13) |
| 타크로리무스 | 104987-11-3 | [DailyMed](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=875f4962-557e-4e12-ad7b-cb5fb6f2a65f), [Health Canada 반복투여 표](https://pdf.hres.ca/dpd_pm/00084007.PDF#page=64), [ICH S5(R3) 발생독성 표](https://database.ich.org/sites/default/files/S5-R3_Step4_Guideline_2020_0218.pdf#page=100) |
| 사염화탄소 | 56-23-5 | [ATSDR 고노출 시 간·신장·중추신경계 영향](https://www.atsdr.cdc.gov/toxfaqs/tfacts30.pdf#page=1) |

화면에서 장기별 자료를 선택하고 **검색 원문·수정**에서 출처와 검토 메모를 확인합니다. **장기별 근거·추가 시험계획·고객 보고서**에서 자료 공백과 후속 검토 사항을 확인합니다. 등록된 명칭이나 식별번호가 정확히 일치하는 첫 검색에 실패하면 내장 자료와 검색 실패 상태를 함께 표시합니다. 재검색에 실패하면 기존 자료와 메모를 유지합니다.

내장 근거는 2026년 12월에 선별한 공개자료 일부입니다. 목적은 기존 물질에서 이미 알려진 경고와 시험별 관찰을 확인하고 자료 공백을 찾는 것입니다. 결정 전 전문가가 원문, 제형, 용량 기준과 노출을 검토해야 합니다. 아스피린 발생독성 표의 NOAEL과 LOAEL은 출처 연구와 임신 중 투여 기간이 다릅니다. 검색 결과만으로 안전성, 시험 면제 또는 R0–R5를 결정하지 않습니다.

## 1. 제품 정의

**NTR**은 `Nonclinical Toxicity Review`, 즉 **비임상 독성 검토**의 약자입니다.

**ToxiGuard NTR**은 비임상 독성 검토 앱이며, **NORA**는 앱들의 결과를 통합하는 전략 작업공간의 이름으로 유지합니다. 저장소 이름과 기술 식별자는 변경하지 않습니다.

NTR은 AI와 비동물시험법(NAM)이 생성한 초기 독성근거를 그대로 안전성 결론으로 사용하지 않고 다음 질문에 답합니다.

> 이 근거는 어떤 독성질문에서, 어떤 Context of Use 아래, 현재 후보물질의 개발에 어디까지 사용할 수 있는가?

NTR은 **독성근거의 신뢰성·후보 적용성·사람 생물학적 관련성·노출 관련성·잔여 불확실성을 검토하는 작업공간**입니다. 별도의 SMILES·SDF 스크리닝은 정답이 없는 저분자 후보의 장기별 모델 점수를 계산합니다. 모델 출력은 실측 독성자료나 R0–R5 승인으로 자동 반영되지 않습니다. [구조 기반 예측 안내](docs/STRUCTURE_PREDICTION_KR.md)

v0.19 고객 작업대: 원문 구간·문서·연구 식별자 집계를 구분하고, 약리·선정기준·관찰·미확보를 분리합니다. CKD-508 공개 사례, 장기별 비주얼·고객용 4쪽 PDF, 기존 시험 감사 우선 NAM 계획을 앱에서 연결합니다. [사용법·배포 범위](docs/EVIDENCE_CASE_WORKFLOW_KR.md)

v0.20에서는 첫 화면의 **LY-03 가상 미팅**에서 7개 장면의 수치·시험 조건을 재생·정지하고 PNG·7쪽 PDF·JSON·CSV로 내보냅니다. **근거 의미 검증**에서는 합성 회귀 사례 또는 별도 판정 파일로 분류·정량·출처 오류와 보류를 확인합니다. 기본 예제 통과는 전문가 검증이 아닙니다. 구조 예측은 모델의 오탐·미탐과 외부검증 미완료 상태를 먼저 보여주며, 외부 평가자료용 프로토콜·중복 감사를 별도 제공합니다. [개선 사용법·검증 범위](docs/PRIORITY_IMPROVEMENTS_KR.md)

## 2. 핵심 작동 구조

```text
문서 업로드
→ 페이지·문단·시트·행 기반 근거 추출
→ Evidence Assertion 후보 생성
→ 사람이 승인·수정·거절
→ 승인된 Assertion만 평가 입력에 반영
→ SHACL 구조 검증
→ 결정론적 Rule Engine
→ Evidence Role R0–R5
→ 한글 자문·PDF·JSON-LD·Turtle·CSV
→ 프로젝트 및 Audit 저장
```

AI가 제안한 값은 기본적으로 `제안됨` 상태이며, 사람의 검토 없이는 고영향 판단에 사용하지 않습니다.

## 3. 현재 활성 과학 범위

- 근거 검토·R0–R5 영역: 간, 신장, 심장·혈관, 신경, 호흡기, 면역, 유전, 생식·발생, 발암, 국소내성, 일반·반복투여, PK/TK
- Modality: 저분자, 올리고뉴클레오타이드, siRNA, 나노의약품, 바이오의약품, 유전자치료제
- 방법: AI/QSAR, 2D 사람 간세포, coculture, spheroid, organoid, liver-on-chip/MPS
- 출력: Evidence Role R0–R5, 동물사용 관련 권고, Hard Gate, Data Gap, 다음 근거

구조 예측의 지원 범위는 근거 검토의 12개 영역과 구분합니다. 간·심장·신장 공개 참조자료를 학습한 탐색 모델과 내부 시험집합 성능을 제공하며, 지원 모델이 없는 영역은 **미평가**로 표시합니다. 후보별 확신도를 임의의 백분율로 생성하지 않습니다.

## 4. Evidence Role

| Role | 의미 |
|---|---|
| R0 | 평가 불가 |
| R1 | 가설 생성 |
| R2 | 초기 선별 |
| R3 | 보조 근거 |
| R4 | 동물시험 축소 지원 |
| R5 | 특정 시험·endpoint 대체 후보 |

R5도 동물시험 면제, 규제기관 수용, 제품 안전성 인증 또는 전체 독성패키지 대체를 의미하지 않습니다.

## 5. 실행

```bash
git clone https://github.com/lyn0109-Toxi/ToxiGuard-NORA.git
cd ToxiGuard-NORA
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

또는:

```bash
make install
make run
```

## 6. GitHub 운영방식

- `main`: 검증을 통과한 배포 가능 코드
- `feature/*`: 기능 개발
- `science/*`: 독성 규칙·온톨로지 변경
- `fix/*`: 버그 수정
- 릴리스는 검증된 `main` 커밋에 `vX.Y.Z` 태그를 부여합니다.

과학적 규칙, Evidence Role 또는 온톨로지 변경은 반드시 다음을 포함합니다.

1. 변경 이유와 Context of Use
2. 규칙 ID 또는 클래스/속성 ID
3. Golden Case 영향
4. 회귀 테스트
5. 독성전문가 검토 필요 여부

자세한 내용은 [`docs/GITHUB_WORKFLOW_KR.md`](docs/GITHUB_WORKFLOW_KR.md)를 확인하십시오. 원격 저장소 생성 후 `scripts/configure_github.sh`를 실행하면 topics, labels, milestone을 자동 구성할 수 있습니다.

## 7. Streamlit Community Cloud

- Repository: `lyn0109-Toxi/ToxiGuard-NORA`
- Branch: `main`
- Main file path: `streamlit_app.py`
- Python: 3.11 또는 3.12
- Secrets: 현재 v0.4는 필수 secret 없음

프로젝트의 SQLite 저장소는 Cloud에서 영구저장으로 간주하지 않고, `.nora.json` 백업을 권장합니다.

## 8. Docker

```bash
docker compose up --build
```

브라우저에서 `http://localhost:8501`을 엽니다.

## 9. 검증

```bash
python scripts/generate_samples.py  # Golden Case 산출물 재생성
python scripts/validate.py          # 통합 Release Gate
```

회귀검증 범위:

- GP-L-CT: R1 이하
- 고품질 일치 사례: R4 이상
- AI/NAM 상충 사례: R2 이하
- 독성질문 누락: R0
- TXT/DOCX/PDF/XLSX 추출
- Assertion 추출 및 승인값 적용
- SQLite 프로젝트 저장·불러오기·삭제
- 한글 Markdown/PDF 생성
- JSON-LD/Turtle 생성
- OWL/RDF 및 SHACL TTL 파싱

## 10. 중요한 제한

- 초기 연구 및 의사결정 지원용 prototype입니다.
- 제품 안전성을 인증하지 않습니다.
- 동물시험 면제 또는 규제기관 수용을 보장하지 않습니다.
- R4/R5는 실제 독성전문가 검토와 좁게 정의된 Context of Use가 필요합니다.
- 스캔 PDF OCR은 포함하지 않습니다.
- 실사용 confidential 자료에는 인증, 암호화, tenant isolation, 보존·삭제정책 및 접근감사가 필요합니다.
