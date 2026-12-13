# 성분별 독성 비주얼 데이터 · 0.15

성분명·CAS 검색 → 물질 식별 → 12영역 자료 지도 → 원문 발췌·시험별 수치 → 개발 맥락에 따른 시험설계 초안 순서로 검토합니다. 검색 원문과 직접 수정하는 검토 내용은 접힌 메뉴에서 확인합니다.

각 항목의 데이터 PNG에는 성분명/CID, 관련 원문 발췌, 명시된 수치, 종·투여경로·기간, 출처와 추가 검토 항목이 들어갑니다. 설명 재생을 선택하면 원문 → 수치 → 계획 → 출처의 네 단계를 한 번 재생합니다. 모든 프레임에 값이 남아 있고 동작 줄이기 설정에서는 정지 PNG를 표시합니다. PNG 메타데이터와 함께 내보내는 JSON은 전체 원문·출처를 보존합니다.

숫자는 NOAEL·LOAEL·LD50·LC50·IC50·EC50·BMDL이 명시된 원문에서만 추출합니다. 범위·부등호·단위를 보존하고 서로 다른 시험을 합치거나 대표 최저값으로 고르지 않습니다. BMDL의 반응 수준을 구분합니다. 예측값은 별도로 표시하며 원문 보고값도 독립 검증된 측정값을 뜻하지 않습니다. LD50에서 NOAEL이나 사람 안전용량을 만들지 않습니다. NOEL을 NOAEL로 바꾸지 않습니다.

원문 보고서를 업로드하고 출처 종류를 고객 시험자료 또는 외부 참고자료로 지정하면 명시된 수치를 시각화할 수 있습니다. 문서·구간 식별자가 함께 보존됩니다. 예시/시나리오/미분류 문서와 수동 검토 메모는 보고 수치로 취급하지 않습니다. 검색이나 그림 생성은 NAM/AI 측정값·근거 승인·R0–R5 역할을 자동으로 올리지 않습니다.

PubChem의 현재 독성 자료는 측정값과 유도값을 포함하며 일부 ToxValDB 자료는 별도 외부 표로 제공됩니다. 이 버전은 반환된 본문과 Number/Unit 값을 수집하며 외부 표의 행을 가져왔다고 주장하지 않습니다. 80개 발췌 상한에서는 명시적 독성 지표와 영역별 발견 범위를 우선하고 누락 가능성을 안내합니다. 자료가 없다는 표시는 안전 판정이 아닙니다. [PubChem 2026 독성 자료 업데이트](https://pubchem.ncbi.nlm.nih.gov/docs/toxicity-data-updates-2026), [PUG View 문서](https://pubchem.ncbi.nlm.nih.gov/docs/pug-view).

시험설계 초안은 제품 종류·경로·개발 단계·기간을 확인한 뒤 관련 항목의 검토 순서를 제시합니다. 저분자, 바이오의약품, 국소 투여를 같은 일률적 시험 목록으로 확정하지 않습니다. 생식·발암성 등은 기전·기간·대상집단과 기존 근거에 따라 판단해야 합니다. 각 NAM의 사용 목적과 검증이 필요하며 그림은 필수시험 확정·시험 면제·규제 수용 판정이 아닙니다. [ICH M3(R2)](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/m3r2-nonclinical-safety-studies-conduct-human-clinical-trials-and-marketing-authorization), [FDA 제품별 비임상/NAM 맥락](https://www.fda.gov/drugs/science-and-research-drugs/cder-streamlined-nonclinical-studies-and-acceptable-new-approach-methodologies-nams).

검증은 숫자·조건 보존, 부정·가상 문장 제외, 단위/종/경로 혼합 방지, 원문/메모 분리, 독립 성분 유지, PNG 메타데이터·APNG 프레임 및 실제 검색 화면을 대상으로 합니다. 합성 사례는 소프트웨어 검증용이며 생물학적 예측 정확도 검증이 아닙니다.
