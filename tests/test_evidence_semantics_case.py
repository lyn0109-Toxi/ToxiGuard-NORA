from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest

from nora.case_evidence_service import apply_case_evidence
from nora.case_summary import build_case_summary
from nora.compound_review import create_compound_project
from nora.evidence import DocumentRecord, EvidenceAssertion, SourceSegment
from nora.evidence_semantics import classify_passage, source_provenance
from nora.toxicology_data import extract_toxicity_measurements
from nora.toxicology_review import build_toxicology_review, review_availability

ROOT = Path(__file__).resolve().parents[1]


def doc(identifier, text, segments=None):
    return DocumentRecord(identifier, identifier+'.json', 'application/json', '.json',
                          sha256(text.encode()).hexdigest(),len(text.encode()),text,
                          segments or [SourceSegment('s1','JSON lines1-60',text)],
                          source_kind='external_reference')


def values(text):
    return extract_toxicity_measurements([{'finding_id':'f','text':text}])


def case():
    p=create_compound_project('CKD-508')
    apply_case_evidence(p,json.loads((ROOT/'data/public_cases/ckd508_reference_facts.json').read_text()))
    return p


class EvidenceMeaningRegressionTests(unittest.TestCase):
    def test_project_files_are_not_provider_or_passage_group_counts(self):
        p=case()
        # A retained derived lookup memo is a project file, not a new raw
        # passage or independent study. It must not be called an upload.
        p.documents=[doc('LOOKUP-retained-software-fixture','Retained derived public reference memo.')]
        summary=build_case_summary(p)
        self.assertEqual(summary['counts']['document_count'],1)
        self.assertEqual(summary['counts']['segment_count'],0)
        self.assertEqual(summary['counts']['retained_source_document_count'],0)
        self.assertEqual(summary['counts']['identified_study_count'],3)

    def test_eligibility_and_future_protocol_are_not_observed_injury(self):
        samples=[('Excluded if renal failure or QTc prolonged.','eligibility_criteria'),
                 ('Eligibility criteria: eGFR <90 and ALT > ULN.','eligibility_criteria'),
                 ('We will evaluate hERG and blood pressure.','protocol'),
                 ('NOAEL was not reported.','missing_information')]
        for text,kind in samples:
            with self.subTest(text=text):
                r=classify_passage(text)
                self.assertEqual(r['kind'],kind)
                self.assertFalse(r['is_observation'])

    def test_target_potency_does_not_become_hERG_or_toxicity_threshold(self):
        target,=values('CETP inhibition IC50 0.21 nM.')
        self.assertEqual((target.value,target.numeric_role),(.21,'pharmacology'))
        self.assertIn('pharmacology_value_not_toxicity',target.warnings)
        a,b=values('CETP IC50 0.21 nM and hERG IC50 4 uM.')
        self.assertEqual((a.numeric_role,b.numeric_role),('pharmacology','toxicity'))
        self.assertEqual((a.value,b.value),(.21,4))

    def test_generic_IC50_is_unresolved_and_real_NOAEL_stays_source_specific(self):
        generic,=values('In vitro IC50 5 uM in human hepatocytes.')
        self.assertEqual(generic.numeric_role,'unresolved')
        noael,=values('Rat oral 28days NOAEL 10 mg/kg/day.')
        self.assertEqual((noael.numeric_role,noael.value),('toxicity',10))
        self.assertFalse(values('Exclusion criteria: IC50 below 2 uM.'))

    def test_no_effect_is_author_reported_with_no_patient_probability(self):
        r=classify_passage('No significant hERG current inhibition was reported.')
        self.assertEqual(r['interpretation'],'author_reported_no_effect')
        self.assertEqual(r['meaning_review_status'],'rule_routed_not_expert_reviewed')
        self.assertNotIn('probability',r)
        ko=classify_passage('예상 임상노출보다 높은 노출의 원숭이 telemetry에서 주목할 심혈관 소견이 없었다고 보고한다.')
        self.assertEqual(ko['kind'],'reported_safety_observation')
        self.assertEqual(ko['interpretation'],'author_reported_no_effect')

    def test_non_cardiac_observations_route_without_becoming_verified_conclusions(self):
        for text in ['Ames assay showed no mutagenicity.', 'Neurotoxicity was observed.',
                     'Pulmonary toxicity was reported.', 'Immunotoxicity was observed.',
                     'Reproductive toxicity was reported.', 'Carcinogenic effects were observed.',
                     'Skin irritation was observed.']:
            with self.subTest(text=text):
                r=classify_passage(text)
                self.assertEqual(r['kind'],'reported_safety_observation')
                self.assertEqual(r['meaning_review_status'],'rule_routed_not_expert_reviewed')

    def test_protocol_chunks_retain_registry_url_without_becoming_safety_results(self):
        p=create_compound_project('test')
        raw=json.dumps({'protocolSection':{'identificationModule':{'nctId':'NCT06727396'},
                         'eligibilityModule':{'eligibilityCriteria':'Excluded if renal injury, arrhythmia or liver disease.'}},
                        'hasResults':False})
        # The second chunk lacks the eligibility heading. Whole document
        # provenance still establishes that it is protocol, not a result.
        p.documents=[doc('reg',raw,[SourceSegment('s1','JSON1-60',raw[:65]),
                                   SourceSegment('s2','JSON61-120','Renal injury, arrhythmia, liver disease.')])]
        r=build_toxicology_review(p); a=review_availability(r)
        self.assertEqual((a['document_count'],a['segment_count'],a['identified_study_count']),(1,2,1))
        self.assertEqual(a['observation_count'],0)
        self.assertTrue(all(not f['endpoint_keys'] and not f['observation_units'] for f in r['findings']))
        self.assertTrue(all(f['source_url']=='https://clinicaltrials.gov/study/NCT06727396' for f in r['findings']))

    def test_mentions_do_not_establish_independent_studies_or_select_arbitrary_url(self):
        p=source_provenance('Compare NCT06727396 and NCT06979973. https://example.org/a https://example.org/b')
        self.assertIsNone(p['study_id'])
        self.assertEqual(p['source_url'],'')
        self.assertEqual(len(p['mentioned_study_ids']),2)
        self.assertEqual(p['independent_study_status'],'not_established')
        self.assertEqual(source_provenance('https://user:password@example.org/private')['source_urls'],[])

    def test_29_segment_layout_is_four_documents_three_identified_registries_not_29_studies(self):
        # Reproduce the source-layout counting issue without copying a drug
        # study or inventing observed toxicology outcomes.
        p=create_compound_project('synthetic counting fixture')
        for i,nct in enumerate(['NCT04488900','NCT06727396','NCT06979973']):
            raw=json.dumps({'protocolSection':{'identificationModule':{'nctId':nct}}})
            chunks=[SourceSegment(f's{j}',f'JSON block{j}','Renal or liver disease excludes enrollment.') for j in range(5)]
            p.documents.append(doc(f'reg{i}',raw,chunks))
        memo='Quantitative NOAEL is not reported.'
        p.documents.append(doc('memo',memo,[SourceSegment(f'm{j}',f'memo{j}',memo) for j in range(14)]))
        a=review_availability(build_toxicology_review(p))
        self.assertEqual((a['document_count'],a['segment_count'],a['identified_study_count']),(4,29,3))
        self.assertEqual(a['source_count_unit'],'source_passages_not_studies')
        self.assertIsNone(a['independent_study_count'])
        self.assertEqual(a['observation_count'],0)

    def test_extraction_remains_available_but_non_toxic_potency_leaves_toxicity_measurements(self):
        p=create_compound_project('test')
        p.documents=[doc('p','CETP IC50 0.21 nM.\nIC50 9 uM.\nRat oral NOAEL 10 mg/kg/day for28days.')]
        r=build_toxicology_review(p)
        self.assertEqual([(v['metric'],v['value']) for v in r['measurements']],[('NOAEL',10)])
        self.assertEqual([v['value'] for v in r['pharmacology_values']],[.21])
        self.assertEqual([v['value'] for v in r['unresolved_values']],[9])


class SharedCaseProjectionTests(unittest.TestCase):
    def test_review_counts_use_actual_accepted_statuses_without_counting_rejections_as_proposals(self):
        p=case()
        p.assertions=[EvidenceAssertion.from_dict({'assertion_id':str(i),'review_status':status})
                      for i,status in enumerate(['제안됨','승인','수정','거절'])]
        counts=build_case_summary(p)['counts']
        self.assertEqual((counts['proposed_assertion_count'],counts['accepted_assertion_count'],counts['rejected_assertion_count']),(1,2,1))

    def test_exact_public_case_preserves_actual_pharmacology_and_qualified_safety(self):
        p=case();before=p.to_dict();s=build_case_summary(p)
        self.assertEqual(s['schema_version'],'ntr-case-summary-1')
        self.assertEqual(s['counts']['identified_study_count'],3)
        self.assertEqual(s['counts']['structured_source_count'],7)
        self.assertEqual(s['counts']['document_count'],0)
        self.assertIsNone(s['counts']['independent_study_count'])
        self.assertEqual(s['counts']['toxicity_value_count'],0)
        self.assertEqual(s['counts']['accepted_assertion_count'],0)
        self.assertEqual(sorted(v['value'] for v in s['pharmacology_values']),[.21,40,70])
        self.assertTrue(any(v['qualifier']=='up_to_approximately' for v in s['pharmacology_values']))
        card=next(x for x in s['endpoints'] if x['key']=='cardiac')
        self.assertEqual(card['status'],'reported_observations')
        self.assertTrue(card['observations'])
        self.assertEqual(card['numeric_values'],[])
        self.assertEqual(p.to_dict(),before)
        json.dumps(s,allow_nan=False)

    def test_registry_enrollment_never_enters_organ_toxicity_or_pharmacology(self):
        s=build_case_summary(case())
        all_values=[*s['pharmacology_values'],*s['unresolved_values'],
                    *(v for ep in s['endpoints'] for v in ep['numeric_values'])]
        self.assertFalse(any(v.get('value') in [88,44,24] for v in all_values))
        self.assertEqual(s['excluded_context_counts']['study_registration'],3)

    def test_shared_source_links_complete_and_existing_CV_studies_are_audited_first(self):
        s=build_case_summary(case());ids={x['source_id'] for x in s['sources']}
        for ep in s['endpoints']:
            for x in [*ep['observations'],*ep['numeric_values']]:
                self.assertTrue(set(x['source_ids'])<=ids)
        plan=next(x for x in s['study_plan'] if x['endpoint_key']=='cardiac')
        self.assertEqual(plan['next_action_type'],'audit_existing_studies')
        self.assertEqual({x['test_key'] for x in plan['existing_evidence_audit']},{'herg','blood_pressure','telemetry'})
        self.assertTrue(all(x['new_test_required'] is None for x in plan['existing_evidence_audit']))

    def test_source_change_changes_all_projection_hashes_without_approving_it(self):
        p=case();s1=build_case_summary(p)
        p.case_evidence['observations'][0]['statement_ko']='정정된 원문 설명'
        s2=build_case_summary(p)
        self.assertNotEqual(s1['summary_sha256'],s2['summary_sha256'])
        self.assertFalse(p.assertions)
        self.assertIsNone(p.last_result)

    def test_mislabeled_criteria_or_target_potency_do_not_enter_organ_observations(self):
        p=case();base=deepcopy(p.case_evidence['observations'][0])
        base.update(observation_id='wrong1',kind='clinical_observation',endpoint_keys=['liver'],
                    statement_ko='간질환이 있으면 제외',statement_en='Exclusion criteria: liver injury.',numeric_value=None)
        p.case_evidence['observations'].append(base)
        s=build_case_summary(p)
        self.assertFalse(any(o['observation_id']=='wrong1' for e in s['endpoints'] for o in e['observations']))
        self.assertEqual(s['excluded_context_counts']['declared_observation_contains_only_non_result_context'],1)

    def test_source_bound_compound_name_and_strict_json_are_enforced_in_projection(self):
        p=case();p.case_evidence['compound_name']='other';p.case_evidence['aliases']=[]
        with self.assertRaises(ValueError):build_case_summary(p)
        p=case();p.case_evidence['observations'][0]['numeric_value']=float('nan')
        with self.assertRaises(ValueError):build_case_summary(p)


if __name__=='__main__':unittest.main()
