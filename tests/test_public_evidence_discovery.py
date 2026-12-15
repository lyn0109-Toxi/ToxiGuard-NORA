from __future__ import annotations

from copy import deepcopy
import json
import unittest
from unittest.mock import Mock, patch

from nora.case_summary import build_case_summary
from nora.compound_review import create_compound_project
from nora.case_evidence_service import apply_case_evidence
from nora.public_case_library import public_case_evidence
from nora.public_evidence_discovery import (
    BASE, MAX_RESPONSE_BYTES, _get_json, discover_clinical_trials,
    registration_evidence, merge_reference_evidence,
)


def study(nct='NCT06727396', count=44):
    return {'protocolSection':{'identificationModule':{'nctId':nct,'briefTitle':'Public registry metadata fixture'},
            'statusModule':{'overallStatus':'COMPLETED','lastUpdatePostDateStruct':{'date':'2026-02-27'}},
            'designModule':{'enrollmentInfo':{'count':count,'type':'ACTUAL'}}},'hasResults':False}


def discover(records=None):
    return discover_clinical_trials('CKD-508',transport=lambda _: {'studies':records or [study()]})


class Response:
    def __init__(self,raw=b'{}',url=BASE):self.raw,self.url=raw,url
    def __enter__(self):return self
    def __exit__(self,*_):return False
    def geturl(self):return self.url
    def read(self,limit):return self.raw[:limit]


class PublicDiscoveryTests(unittest.TestCase):
    def test_explicit_bounded_transport_contains_only_the_user_query(self):
        seen=[]
        out=discover_clinical_trials('CKD-508 & test',transport=lambda u:(seen.append(u) or {'studies':[study()]}))
        self.assertIn('query.intr=CKD-508+%26+test',seen[0])
        self.assertEqual(len(seen),1)
        self.assertEqual(out['records'][0]['enrollment'],44)
        self.assertFalse(out['records'][0]['has_results'])
        self.assertTrue(any('not verified compound identity' in s for s in out['warnings']))
        for q in ['',None,'x'*201,'name\nprivate','name\x00']:
            with self.subTest(query=q):
                with self.assertRaises(ValueError):discover_clinical_trials(q,transport=lambda _:self.fail('must not send invalid query'))

    def test_direct_id_is_normalized_and_mismatched_response_rejected(self):
        out=discover_clinical_trials('nct06727396',transport=lambda _:study())
        self.assertEqual(out['query_url'],BASE+'/NCT06727396')
        with self.assertRaises(ValueError):discover_clinical_trials('NCT04488900',transport=lambda _:study())

    def test_absent_or_empty_results_do_not_flip_false_results_posted_to_true(self):
        for results in [None,{}]:
            st=study();st['resultsSection']=results
            self.assertFalse(discover([st])['records'][0]['has_results'])
        st=study();st['hasResults']=True
        self.assertTrue(discover([st])['records'][0]['has_results'])
        st=study();st['resultsSection']={'participantFlowModule':{}}
        self.assertTrue(discover([st])['records'][0]['has_results'])

    def test_malformed_nested_registry_shapes_fail_with_value_errors(self):
        mutations=[lambda s:s.update(protocolSection=None),
                   lambda s:s['protocolSection'].update(identificationModule=[]),
                   lambda s:s['protocolSection'].update(statusModule='bad'),
                   lambda s:s['protocolSection'].update(designModule=None),
                   lambda s:s['protocolSection']['designModule'].update(enrollmentInfo=[]),
                   lambda s:s['protocolSection']['statusModule'].update(lastUpdatePostDateStruct=[]),
                   lambda s:s.update(hasResults='false'),lambda s:s.update(resultsSection=[]),
                   lambda s:s['protocolSection']['identificationModule'].update(nctId='bad'),
                   lambda s:s['protocolSection']['identificationModule'].update(briefTitle=None)]
        for mutate in mutations:
            st=study();mutate(st)
            with self.subTest(mutator=repr(mutate)):
                with self.assertRaises(ValueError):discover([st])
        for raw in [[],{'studies':{}},{'studies':[None]},{'studies':[study()]*6}]:
            with self.subTest(raw_type=type(raw).__name__):
                with self.assertRaises(ValueError):discover_clinical_trials('test',transport=lambda _,d=raw:d)
        with self.assertRaises(ValueError):discover([study(),study()])

    def test_invalid_enrollment_is_unknown_not_zero_or_numeric_infinity(self):
        for value in [True,-1,1.5,'44',float('inf'),10**400]:
            with self.subTest(value_type=type(value).__name__):
                self.assertIsNone(discover([study(count=value)])['records'][0]['enrollment'])
        self.assertEqual(discover([study(count=0)])['records'][0]['enrollment'],0)

    def test_import_requires_explicit_valid_unique_selection_and_canonical_records(self):
        d=discover([study(),study('NCT04488900',88)])
        for selected in [[],None,'NCT06727396',[{}],['bad'],['NCT06727396']*2,['NCT06979973']]:
            with self.subTest(selection=repr(selected)):
                with self.assertRaises(ValueError):registration_evidence(d,selected,compound_name='CKD-508')
        with self.assertRaises(ValueError):registration_evidence(d,['NCT06727396'],compound_name=None)
        for key,value in [('url','https://evil.example/NCT06727396'),('has_results','false'),('enrollment',True)]:
            damaged=deepcopy(d);damaged['records'][0][key]=value
            with self.subTest(key=key):
                with self.assertRaises(ValueError):registration_evidence(damaged,['NCT06727396'],compound_name='CKD-508')
        damaged=deepcopy(d);damaged['records']=[None]
        with self.assertRaises(ValueError):registration_evidence(damaged,['NCT06727396'],compound_name='CKD-508')

    def test_registered_size_stays_reference_metadata_not_toxicity_or_verified_identity(self):
        d=discover();facts=registration_evidence(d,['NCT06727396'],compound_name='new candidate')
        self.assertEqual(facts['observations'][0]['kind'],'study_registration')
        self.assertEqual(facts['observations'][0]['numeric_value'],44)
        self.assertTrue(any('identity require review' in x for x in facts['observations'][0]['limitations']))
        p=create_compound_project('new candidate');apply_case_evidence(p,facts)
        s=build_case_summary(p)
        self.assertEqual(s['counts']['identified_study_count'],1)
        self.assertEqual(s['counts']['toxicity_value_count'],0)
        self.assertEqual(s['counts']['observation_count'],0)
        self.assertFalse(s['pharmacology_values'])
        self.assertEqual(s['compound']['identity_status'],'name_only_structure_not_verified')
        self.assertFalse(p.assertions)

    def test_registry_refresh_updates_enrollment_once_without_mutating_original_or_losing_other_metadata(self):
        old=public_case_evidence();before=deepcopy(old)
        incoming=registration_evidence(discover([study(count=45)]),['NCT06727396'],compound_name='CKD-508')
        original_source=next(s['source_id'] for s in old['sources'] if s['study_id']=='NCT06727396')
        extra=deepcopy(next(o for o in old['observations'] if o['kind']=='study_registration'))
        extra.update(observation_id='duration-metadata',source_id=original_source,numeric_value=28,unit='days',qualifier='registered_duration')
        old['observations'].append(extra)
        merged=merge_reference_evidence(old,incoming,compound_name='CKD-508')
        self.assertEqual(len(merged['sources']),len(old['sources']))
        self.assertEqual(next(s['source_id'] for s in merged['sources'] if s['study_id']=='NCT06727396'),original_source)
        enrolled=[o for o in merged['observations'] if o['source_id']==original_source and o['unit']=='participants']
        self.assertEqual([o['numeric_value'] for o in enrolled],[45])
        self.assertTrue(any(o['observation_id']=='duration-metadata' for o in merged['observations']))
        self.assertEqual(old,{**before,'observations':[*before['observations'],extra]})
        again=merge_reference_evidence(merged,incoming,compound_name='CKD-508')
        self.assertEqual(again,merged)

    def test_same_trial_publication_is_not_overwritten_by_registry_metadata(self):
        old=public_case_evidence();source=next(s for s in old['sources'] if s['study_id']=='NCT06727396')
        sid=source['source_id'];source.update(source_type='journal_article',url='https://example.org/paper',title='Publication report')
        incoming=registration_evidence(discover(),['NCT06727396'],compound_name='CKD-508')
        merged=merge_reference_evidence(old,incoming,compound_name='CKD-508')
        self.assertEqual(next(s for s in merged['sources'] if s['source_id']==sid)['title'],'Publication report')
        self.assertEqual(len(merged['sources']),len(old['sources'])+1)

    def test_merger_does_not_silently_drop_limits_or_mutate_on_failure(self):
        old=public_case_evidence();old['limitations']=[f'constraint{i}' for i in range(20)]
        before=deepcopy(old)
        incoming=registration_evidence(discover(),['NCT06727396'],compound_name='CKD-508')
        with self.assertRaises(ValueError):merge_reference_evidence(old,incoming,compound_name='CKD-508')
        self.assertEqual(old,before)

    def test_transport_bounds_destination_size_json_and_redirects(self):
        for url in ['http://clinicaltrials.gov/api/v2/studies','https://evil.example/api/v2/studies',
                    'https://u:p@clinicaltrials.gov/api/v2/studies','https://clinicaltrials.gov:444/api/v2/studies']:
            with patch.dict(_get_json.__globals__, {'urlopen':Mock(side_effect=AssertionError('not allowed to request'))}):
                with self.subTest(url=url):
                    with self.assertRaises(ValueError):_get_json(url)
        for raw,url in [(b'{}','http://clinicaltrials.gov/api/v2/studies'),
                        (b'{}','https://evil.example/studies'),(b'x'*(MAX_RESPONSE_BYTES+1),BASE),
                        (b'{bad',BASE),(b'{"x":NaN}',BASE),(b'['*5000+b']'*5000,BASE)]:
            with patch.dict(_get_json.__globals__, {'urlopen':Mock(return_value=Response(raw,url))}):
                with self.subTest(raw_size=len(raw),url=url):
                    with self.assertRaises(ValueError):_get_json(BASE)


if __name__=='__main__':unittest.main()
