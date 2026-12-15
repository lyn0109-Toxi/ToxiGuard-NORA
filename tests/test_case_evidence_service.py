from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from nora.assessment_service import assess_project, project_snapshot, record_expert_review
from nora.assurance_demo import build_demo_project
from nora.case_evidence_service import MAX_BYTES, apply_case_evidence, load_case_evidence_json, validate_case_evidence
from nora.compound_review import create_compound_project
from nora.projects import ProjectBundle, ProjectStore, load_project_json, project_json_bytes
from nora.public_case_library import create_public_case, public_case_evidence, public_case_for_name


def payload():return public_case_evidence()


class CaseEvidenceServiceTests(unittest.TestCase):
    def test_explicit_aliases_bind_names_without_resolving_chemical_structure(self):
        data=payload()
        validate_case_evidence(data,compound_name=' acl-508 ')
        validate_case_evidence(data,compound_name='ＣＫＤ-５０８')
        for wrong in ['CKD-519','CKD508 hydrochloride','unknown']:
            with self.assertRaises(ValueError):validate_case_evidence(data,compound_name=wrong)
        self.assertEqual(public_case_for_name('  acl-508  '),'ckd508')
        self.assertIsNone(public_case_for_name('CKD-519'))
        self.assertIsNone(public_case_for_name(None))
        with self.assertRaises(ValueError):public_case_evidence('../../private')

    def test_unknown_keys_shapes_types_and_missing_source_links_rejected(self):
        mutations=[lambda d:d.update(extra=True),lambda d:d.update(sources={}),
                   lambda d:d.update(aliases='ACL-508'),lambda d:d.update(aliases=['']),
                   lambda d:d['sources'][0].update(url=None),lambda d:d['sources'][0].update(extra=1),
                   lambda d:d['observations'][0].update(source_id='missing'),
                   lambda d:d['observations'][0].update(endpoint_keys=['unknown']),
                   lambda d:d['observations'][0].update(endpoint_keys=['liver','liver']),
                   lambda d:d['observations'][0].update(kind='approved_negative'),
                   lambda d:d['observations'][0].update(statement_ko='',statement_en='')]
        for mut in mutations:
            d=payload();mut(d)
            with self.subTest(mutation=repr(mut)):
                with self.assertRaises(ValueError):validate_case_evidence(d)

    def test_nonfinite_huge_integer_and_booleans_cannot_be_numeric_observations(self):
        for value in [float('nan'),float('inf'),-float('inf'),True,'0.21',10**400]:
            d=payload();d['observations'][0].update(numeric_value=value,unit='nM')
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(ValueError):validate_case_evidence(d)
        d=payload();d['observations'][0].update(kind='missing_data',numeric_value=0,unit='nM')
        with self.assertRaises(ValueError):validate_case_evidence(d)

    def test_source_and_observation_ids_unique_and_urls_credential_free_https(self):
        d=payload();d['sources'].append(deepcopy(d['sources'][0]))
        with self.assertRaises(ValueError):validate_case_evidence(d)
        d=payload();d['observations'].append(deepcopy(d['observations'][0]))
        with self.assertRaises(ValueError):validate_case_evidence(d)
        for url in ['javascript:alert(1)','file:///private/data','http://example.org','https:///missing','https://a:b@example.org/x']:
            d=payload();d['sources'][0]['url']=url
            with self.subTest(url=url):
                with self.assertRaises(ValueError):validate_case_evidence(d)

    def test_bounded_json_parser_rejects_duplicate_nonfinite_invalid_encoding_and_depth(self):
        for raw in [b'{"schema_version":"a","schema_version":"b"}',b'{"x":NaN}',b'\xff',
                    b'['*5000+b']'*5000,b' '* (MAX_BYTES+1),b'{not-json}']:
            with self.subTest(prefix=raw[:25]):
                with self.assertRaises(ValueError):load_case_evidence_json(raw)
        encoded=json.dumps(payload(),ensure_ascii=False).encode('utf-8-sig')
        self.assertEqual(load_case_evidence_json(encoded),payload())

    def test_size_and_record_limits_fail_without_mutating_project(self):
        d=payload();d['sources']=[{**d['sources'][0],'source_id':f's{i}'} for i in range(33)]
        with self.assertRaises(ValueError):validate_case_evidence(d)
        d=payload();d['observations']=[{**d['observations'][0],'observation_id':str(i)} for i in range(129)]
        with self.assertRaises(ValueError):validate_case_evidence(d)
        p=create_public_case();before=p.to_dict();d=payload();d['observations'][0]['source_id']='missing'
        with self.assertRaises(ValueError):apply_case_evidence(p,d)
        self.assertEqual(p.to_dict(),before)
        with self.assertRaises(ValueError):apply_case_evidence(ProjectBundle.new(),payload())

    def test_json_sqlite_and_legacy_roundtrip_preserve_references_without_assertion_approval(self):
        p=create_public_case();loaded=load_project_json(project_json_bytes(p))
        self.assertEqual(loaded.case_evidence,p.case_evidence)
        self.assertEqual(len(loaded.case_evidence['observations']),14)
        self.assertFalse(loaded.documents or loaded.assertions or loaded.structure_runs)
        self.assertIsNone(loaded.last_result)
        self.assertFalse(loaded.assessment_input.supporting_evidence.expert_reviewed)
        with tempfile.TemporaryDirectory() as tmp:
            store=ProjectStore(Path(tmp)/'projects.db');store.save(p)
            got=store.load(p.project_id)
            self.assertEqual(got.case_evidence,p.case_evidence)
        old=ProjectBundle.new().to_dict();old.pop('case_evidence')
        self.assertEqual(ProjectBundle.from_dict(old).case_evidence,{})
        wrong=p.to_dict();wrong['case_evidence']=None
        with self.assertRaises(ValueError):ProjectBundle.from_dict(wrong)

    def test_reference_updates_expire_prior_expert_attestation_without_raising_role(self):
        # The assurance demo is explicitly synthetic software evidence. The
        # reference note below is likewise a test fixture, not a CKD conclusion.
        p=build_demo_project(); original=project_snapshot(p)
        self.assertTrue(assess_project(p).audit['expert_review_valid'])
        d=payload();d['compound_name']=p.assessment_input.product.active_substance;d['aliases']=[]
        apply_case_evidence(p,d)
        self.assertNotEqual(project_snapshot(p),original)
        r=assess_project(p)
        self.assertFalse(r.audit['expert_review_valid'])
        self.assertLessEqual(r.evidence_role,3)
        record_expert_review(p,'Synthetic software reviewer','Synthetic source snapshot refresh')
        old=project_snapshot(p)
        p.case_evidence['limitations'].append('A new source-scope limitation')
        self.assertNotEqual(project_snapshot(p),old)
        self.assertFalse(assess_project(p).audit['expert_review_valid'])

    def test_library_returns_fresh_mutable_copies_and_never_seeds_high_role_evidence(self):
        a=public_case_evidence();a['sources'][0]['title']='changed'
        self.assertNotEqual(a,public_case_evidence())
        p=create_public_case();self.assertEqual(assess_project(p).evidence_role,0)
        d=deepcopy(p.case_evidence);d['observations'][0]['statement_ko']='수정된 참고 설명'
        apply_case_evidence(p,d)
        self.assertEqual(assess_project(p).evidence_role,0)
        self.assertFalse(p.assertions)


if __name__=='__main__':unittest.main()
