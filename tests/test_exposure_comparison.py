from copy import deepcopy
import json
import unittest

from nora.exposure_comparison import compare_exposure_concentrations, exposure_comparison_json


def example():
    # Deliberately synthetic arithmetic fixture, not CKD-508 measurements.
    return {'project_id':'SYNTHETIC-PROJECT','compound_name':'Synthetic candidate','endpoint_key':'cardiac',
        'assay':{'analyte':'parent','value':'10','unit':'uM','metric':'IC50','numeric_role':'toxicity_response',
                 'endpoint_key':'cardiac','readout_id':'cardiac_ion_current','readout':'hERG current',
                 'system':'Recombinant human hERG cell system','duration':'acute equilibrium',
                 'concentration_basis':'unbound_measured','qualifier':'exact_point',
                 'unbound_basis_reference':'Measured free concentration in assay medium',
                 'source_reference':'Synthetic assay fixture','source_location':'Table 2',
                 'source_excerpt':'Unbound hERG IC50 was 10 uM.'},
        'human':{'analyte':'parent','value':'100','unit':'nM','metric':'Cmax','species':'human','population':'Healthy adults',
                 'regimen':'Steady state at the studied regimen','concentration_basis':'unbound_reported',
                 'qualifier':'exact_point','unbound_basis_reference':'Reported free plasma concentration',
                 'source_reference':'Synthetic human PK fixture','source_location':'Table 3',
                 'source_excerpt':'Human unbound Cmax was 100 nM.'}}


class ExposureComparisonTests(unittest.TestCase):
    def blocked(self,p,code=None):
        report=compare_exposure_concentrations(p)
        self.assertEqual(report['status'],'blocked')
        self.assertIsNone(report['ratio'])
        self.assertEqual(report['normalized'],{})
        if code:self.assertIn(code,[x['code'] for x in report['issues']])
        return report

    def test_mismatched_analytes_are_never_divided(self):
        p=example()
        p["assay"]["analyte"]="parent"
        del p["human"]["analyte"]
        self.blocked(p,"analyte_mismatch")
        p["human"]["analyte"]="metabolite"
        self.blocked(p,"analyte_mismatch")
        p["human"]["analyte"]="parent"
        self.assertEqual(compare_exposure_concentrations(p)["ratio"],100)

    def test_unbound_herg_to_human_cmax_molar_units(self):
        r=compare_exposure_concentrations(example())
        self.assertEqual(r['status'],'calculated_conditional')
        self.assertEqual(r['ratio'],100)
        self.assertEqual(r['normalized']['assay']['unit'],'nM')

    def test_human_micromolar_concentration_is_equivalent_to_nanomolar(self):
        p=example();p['human'].update(value='.1',unit='uM',source_excerpt='Human unbound Cmax was 0.1 uM.')
        self.assertEqual(compare_exposure_concentrations(p)['ratio'],100)

    def test_millimolar_and_micromolar_source_values_convert_within_family(self):
        p=example();p['assay'].update(value='.01',unit='mM',source_excerpt='Unbound hERG IC50 was 0.01 mM.')
        self.assertEqual(compare_exposure_concentrations(p)['ratio'],100)

    def test_mass_concentrations_convert_ug_per_ml_to_ng_per_ml(self):
        p=example();p['assay'].update(unit='ug/mL',source_excerpt='Unbound hERG IC50 was 10 ug/mL.')
        p['human'].update(unit='ng/mL',source_excerpt='Human unbound Cmax was 100 ng/mL.')
        self.assertEqual(compare_exposure_concentrations(p)['ratio'],100)

    def test_mg_per_litre_and_ug_per_ml_are_equivalent(self):
        p=example();p['assay'].update(unit='mg/L',source_excerpt='Unbound hERG IC50 was 10 mg/L.')
        p['human'].update(value='.1',unit='ug/mL',source_excerpt='Human unbound Cmax was 0.1 ug/mL.')
        self.assertEqual(compare_exposure_concentrations(p)['ratio'],100)

    def test_micro_symbols_and_lowercase_mass_ml_are_supported(self):
        p=example();p['assay'].update(unit='µg/mL',source_excerpt='Unbound hERG IC50 was 10 μg/ml.')
        p['human'].update(unit='ng/mL',source_excerpt='Human unbound Cmax was 100 ng/ml.')
        self.assertEqual(compare_exposure_concentrations(p)['ratio'],100)

    def test_source_unit_conversion_can_match_equivalent_input_without_inventing_value(self):
        p=example();p['assay']['source_excerpt']='Unbound hERG IC50 was 10000 nM.'
        self.assertEqual(compare_exposure_concentrations(p)['ratio'],100)

    def test_mass_to_molar_conversion_is_blocked_even_if_molecular_weight_supplied(self):
        p=example();p['human'].update(unit='ng/mL',source_excerpt='Human unbound Cmax was 100 ng/mL.')
        p['verified_molecular_weight']=500
        self.blocked(p,'unit_family_mismatch')

    def test_total_human_cmax_cannot_be_used_with_unbound_assay_concentration(self):
        p=example();p['human']['concentration_basis']='total'
        self.blocked(p,'human_unbound_required')

    def test_nominal_assay_concentration_cannot_be_silently_assumed_free(self):
        p=example();p['assay']['concentration_basis']='nominal'
        self.blocked(p,'assay_unbound_required')

    def test_declared_free_basis_does_not_replace_free_source_information(self):
        for part in ['assay','human']:
            p=example();p[part]['source_excerpt']=p[part]['source_excerpt'].replace('unbound ','').replace('Unbound ','')
            self.blocked(p,part+'_source_value_not_supported')

    def test_source_page_or_table_location_is_required(self):
        p=example();p['assay']['source_location']=''
        self.blocked(p,'assay_source_location_required')

    def test_missing_human_population_or_regimen_defers_comparison(self):
        for field in ['population','regimen','unbound_basis_reference']:
            p=example();p['human'][field]='unknown'
            self.blocked(p,'human_'+field+'_required')

    def test_incorrect_copied_source_number_is_not_accepted(self):
        p=example();p['human']['source_excerpt']='Human unbound Cmax was 200 nM.'
        self.blocked(p,'human_source_value_not_supported')

    def test_reported_bounds_are_not_coerced_to_exact_point_estimates(self):
        for value in ['> 10','<10','≥10','approximately 10']:
            p=example();p['assay']['value']=value
            self.blocked(p,'assay_positive_finite_required')
        for excerpt in ['Unbound hERG IC50 was >10 uM.','Unbound hERG IC50 was approximately 10 uM.']:
            p=example();p['assay']['source_excerpt']=excerpt
            self.blocked(p,'assay_source_value_not_supported')

    def test_approximate_or_unknown_qualifier_requires_another_analysis(self):
        p=example();p['assay']['qualifier']='approximately'
        self.blocked(p,'assay_point_estimate_required')

    def test_multicharacter_and_word_bounds_in_source_are_not_point_values(self):
        for excerpt in ['Unbound hERG IC50 was >=10 uM.','Unbound hERG IC50 was <= 10 uM.',
                        'Unbound hERG IC50 was at least 10 uM.','Unbound hERG IC50 was up to 10 uM.',
                        '유리농도 hERG IC50는 10 uM 이상이다.']:
            with self.subTest(excerpt=excerpt):
                p=example();p['assay']['source_excerpt']=excerpt
                self.blocked(p,'assay_source_value_not_supported')

    def test_mention_of_free_fraction_does_not_turn_total_cmax_into_free_cmax(self):
        p=example();p['human']['source_excerpt']='Total Cmax was 100 nM; unbound fraction was 0.1.'
        self.blocked(p,'human_source_value_not_supported')
        p['human']['value']='10'
        p['human']['source_excerpt']='Total Cmax was 100 nM; unbound Cmax was 10 nM.'
        self.assertEqual(compare_exposure_concentrations(p)['ratio'],1000)

    def test_another_control_concentration_cannot_borrow_the_ic50_metric(self):
        for separator in ['; ','. ','\n']:
            p=example()
            p['assay']['source_excerpt']='Unbound hERG IC50 was 1 uM'+separator+'unbound control concentration was 10 uM.'
            self.blocked(p,'assay_source_value_not_supported')

    def test_unbound_basis_must_belong_to_the_cmax_value_clause(self):
        p=example();p['human']['source_excerpt']='Cmax was 100 nM; the unbound fraction was 0.1.'
        self.blocked(p,'human_source_value_not_supported')

    def test_multiple_distinct_concentrations_in_one_clause_require_manual_binding(self):
        for text in ['Unbound hERG IC50 was 1 uM and unbound control was 10 uM.',
                     'Unbound hERG IC50 was 1 uM, control concentration was 10 uM.']:
            p=example();p['assay']['source_excerpt']=text
            self.blocked(p,'assay_source_value_not_supported')
        p=example();p['assay']['source_excerpt']='Unbound hERG IC50 was 10 uM (10000 nM).'
        self.assertEqual(compare_exposure_concentrations(p)['ratio'],100)

    def test_other_endpoint_number_cannot_borrow_ic50_from_another_sentence(self):
        p=example();p['assay']['source_excerpt']='Unbound hERG IC50 was 1 uM. Unbound assay-control EC50 was 10 uM.'
        self.blocked(p,'assay_source_value_not_supported')

    def test_separately_reported_herg_point_does_not_adopt_or_block_a_cetp_number(self):
        p=example();p['assay']['source_excerpt']='Unbound CETP IC50 was 0.21 nM; unbound hERG IC50 was 10 uM.'
        self.assertEqual(compare_exposure_concentrations(p)['ratio'],100)

    def test_cetp_pharmacology_role_cannot_become_toxicity_ratio(self):
        p=example();p['assay'].update(value='.21',unit='nM',numeric_role='pharmacology',readout='CETP inhibition',
            source_excerpt='Unbound CETP IC50 was 0.21 nM.')
        self.blocked(p,'pharmacology_not_toxicity')

    def test_relabelling_cetp_as_toxicity_response_does_not_bypass_target_guard(self):
        p=example();p['assay'].update(value='.21',unit='nM',numeric_role='toxicity_response',readout='CETP억제 활성',
            source_excerpt='Unbound CETP IC50 was 0.21 nM.')
        self.blocked(p,'pharmacology_not_toxicity')

    def test_herg_label_does_not_adopt_a_cetp_source_concentration(self):
        p=example();p['assay'].update(value='.21',unit='nM',source_excerpt='Unbound CETP IC50 was 0.21 nM.')
        self.blocked(p,'assay_source_value_not_supported')

    def test_noael_dose_is_not_a_response_concentration(self):
        p=example();p['assay'].update(metric='NOAEL',unit='mg/kg',source_excerpt='NOAEL was 10 mg/kg.')
        r=self.blocked(p,'unsupported_assay_metric')
        self.assertIn('assay_unsupported_unit',[i['code'] for i in r['issues']])

    def test_missing_nonfinite_and_unrepresentable_numbers_are_blocked(self):
        for value in [None,'','NaN','inf',float('nan'),float('inf'),'1e9999',10**1000,True,[],{}]:
            with self.subTest(value=str(value)[:30]):
                p=example();p['human']['value']=value;self.blocked(p)

    def test_zero_or_negative_values_do_not_create_division_or_safety_result(self):
        for part in ['assay','human']:
            for value in ['0','-1',0,-.1]:
                p=example();p[part]['value']=value
                self.blocked(p,part+'_positive_finite_required')

    def test_extreme_positive_inputs_cannot_export_infinite_ratio(self):
        p=example();p['assay'].update(value='1e300',unit='nM',source_excerpt='Unbound hERG IC50 was 1e300 nM.')
        p['human'].update(value='1e-300',source_excerpt='Human unbound Cmax was 1e-300 nM.')
        self.blocked(p,'unrepresentable_ratio')

    def test_active_organ_and_readout_must_match(self):
        p=example();p['endpoint_key']='liver'
        self.blocked(p,'readout_endpoint_mismatch')

    def test_pk_endpoint_is_not_a_toxicity_response(self):
        p=example();p['endpoint_key']='exposure'
        self.blocked(p,'toxicity_endpoint_required')

    def test_auc_or_animal_exposure_cannot_replace_human_cmax(self):
        for change in [{'metric':'AUC'},{'species':'monkey'}]:
            p=example();p['human'].update(change)
            self.blocked(p,'human_cmax_required')

    def test_protocol_or_missing_data_text_is_not_an_observed_point(self):
        for text in ['Eligibility: unbound Cmax was 100 nM.','Human unbound Cmax was 100 nM but not measured.']:
            p=example();p['human']['source_excerpt']=text
            self.blocked(p,'human_source_value_not_supported')

    def test_lower_ratio_never_creates_risk_band_or_safe_decision(self):
        p=example();p['human'].update(value='100000',source_excerpt='Human unbound Cmax was 100000 nM.')
        r=compare_exposure_concentrations(p)
        self.assertEqual(r['ratio'],.1)
        self.assertIsNone(r['safety_decision'])
        self.assertNotIn('risk_band',r)
        self.assertFalse(r['evidence_role_changed'])

    def test_inputs_are_not_mutated_and_export_keeps_full_conditions_sources(self):
        p=example();before=deepcopy(p)
        r=compare_exposure_concentrations(p)
        self.assertEqual(p,before)
        exported=json.loads(exposure_comparison_json(r))
        self.assertEqual(exported['input_context'],p)
        self.assertEqual(len(exported['input_sha256']),64)
        self.assertFalse(exported['assessment_inputs_changed'])

    def test_malformed_containers_and_oversize_payload_block_without_exception(self):
        for payload in [None,[],{'endpoint_key':[],'assay':{'concentration_basis':[]},'human':{}},
                        {**example(),'huge':'x'*33000}]:
            with self.subTest(payload_type=type(payload).__name__):self.blocked(payload)


if __name__=='__main__':unittest.main()


