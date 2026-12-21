# NTR Release Checklist

## 코드 및 데이터

- [ ] `python scripts/validate.py` PASS
- [ ] Python 3.11–3.14 CI PASS
- [ ] 프로젝트 schema 변경 시 호환성·가져오기/내보내기 검토
- [ ] app/ontology/rule-set version 정합성
- [ ] Golden Case 출력 검토
- [ ] sample report와 ontology output 재생성
- [ ] `python scripts/evaluate_semantics.py --output validation_reports/ci/semantic_evaluation.json` 실행 상태·평가 상태·전문가 검증 상태 구분
- [ ] `python scripts/verify_priority_workflow_ui.py` PASS
- [ ] CI artifact의 SHA·실제 의존성·JSON/JUnit·실패/건너뜀 상태 보존

## 과학적 검증

- [ ] Missing evidence가 negative evidence로 계산되지 않음
- [ ] Out-of-domain 결과에 보수적 cap 적용
- [ ] Negative result의 exposure/control 조건 확인
- [ ] 독립 근거 흐름 조건 확인
- [ ] R4/R5에 expert-review gate 적용
- [ ] Data Gap과 권고의 rule ID 추적 가능
- [ ] LY-03 모든 시연 장면·PNG/PDF/JSON/CSV의 가상 표시·수치·단위·SHA 일치
- [ ] 시연 열기/닫기 후 실제 프로젝트·승인·R역할 불변
- [ ] 구조 모델의 내부 성능·외부검증 미완료·개별 신뢰도 미산출 표시 유지
- [ ] 전문가 판정 코퍼스·외부 모델 검증은 실제 자료/검토 확보 여부를 별도 기록

## 보안 및 운영

- [ ] secret이 저장소에 포함되지 않음
- [ ] confidential sample이 포함되지 않음
- [ ] dependency 및 deployment 검토
- [ ] Streamlit Cloud 또는 Docker smoke test
- [ ] 실제 브라우저의 한·영·작은 화면·폰트·재생/정지·동작 감소 확인
- [ ] 공개 세션 분리 및 비공개 설정 누락 시 차단 유지
- [ ] 업로드한 고객자료·SMILES·인증정보를 CI artifact에 포함하지 않음
- [ ] CHANGELOG 업데이트
- [ ] Release notes 작성
