from __future__ import annotations

import json
import math
import unittest

from nora.toxicology_data import (
    ToxicityMeasurement, UNKNOWN, extract_toxicity_measurements,
    measurement_display_value, measurement_groups, metric_summary,
)


def finding(text, **overrides):
    """Deterministic parser fixture; these are not clinical/toxicology evidence."""
    row = {
        "finding_id": "fixture-1", "text": text,
        "heading": "Toxicity > Reported study values",
        "endpoint_keys": ["general_toxicity"],
        "source_name": "Parser fixture", "source_url": "https://example.org/study/1",
        "pubchem_url": "https://pubchem.ncbi.nlm.nih.gov/compound/1#section=Toxicity",
    }
    row.update(overrides)
    return row


def parse(text, **overrides):
    return extract_toxicity_measurements([finding(text, **overrides)])


class ToxicologyDataTests(unittest.TestCase):
    def test_terminal_hydrate_note_is_not_a_dose_denominator(self):
        iv, = parse("LD50 Rat iv 23,600 ug/kg /Tacrolimus hydrate/")
        self.assertEqual((iv.value, iv.unit, iv.route), (23600, "µg/kg", "intravenous"))
        self.assertEqual((iv.test_substance, iv.substance_scope), ("Tacrolimus hydrate", "source_form"))
        self.assertIn("source_substance_form_requires_review", iv.warnings)
        oral, = parse("LD50 Rat oral 134 mg/kg /Tacrolimus hydrate/")
        self.assertEqual((oral.value, oral.test_substance), (134, "Tacrolimus hydrate"))
        for text in ("NOAEL 100 mg/kg/week/", "NOAEL 100 mg/kg/week /Tacrolimus hydrate/",
                     "NOAEL 100 mg/kg /week hydrate/", "NOAEL 100 mg/kg /hydrate/"):
            self.assertEqual(parse(text), [], text)
        self.assertEqual(type(iv).from_dict(iv.to_dict()), iv)

    def test_gestational_window_is_retained_without_duration_conversion(self):
        for window in ("GD7-17", "GD6–18", "GD 7 to 17"):
            row, = parse(f"NOAEL 1.0 mg/kg in rat oral exposure {window}.")
            self.assertEqual(row.duration, window)
            self.assertTrue(row.context_complete)

    def test_explicit_noael_preserves_numeric_and_full_source_context(self):
        text = "Rat oral gavage, 90 days: NOAEL = 100 mg/kg bw/day."
        value, = parse(text, study_context="Study A: repeat-dose assessment.")
        self.assertEqual((value.metric, value.value, value.unit), ("NOAEL", 100, "mg/kg/day"))
        self.assertEqual((value.species, value.route, value.duration), ("rat", "oral (gavage)", "90 days"))
        self.assertTrue(value.context_complete)
        self.assertEqual(value.source_excerpt, text)
        self.assertEqual(value.source_context, "Study A: repeat-dose assessment.")
        self.assertEqual(value.source_url, "https://example.org/study/1")
        self.assertEqual(value.value_text, "100")

    def test_ld50_does_not_create_noael(self):
        values = parse("Rat oral single-dose LD50 = 2 g/kg.")
        self.assertEqual([x.metric for x in values], ["LD50"])
        self.assertEqual(metric_summary(values, "NOAEL")["status"], "no_data")

    def test_noel_absent_effects_and_poisoning_are_not_noael(self):
        for text in ("Rat oral NOEL = 100 mg/kg/day.", "No adverse effects at 100 mg/kg/day.",
                     "Poisoning was reported following ingestion of 5 g/kg.",
                     "TDLo oral 200 mg/kg.", "DILI severity class 5."):
            with self.subTest(text=text):
                self.assertEqual(parse(text), [])

    def test_not_established_noael_does_not_bind_tested_dose(self):
        for text in ("NOAEL was not determined at 100 mg/kg/day.",
                     "NOAEL could not be established; rats received 100 mg/kg/day.",
                     "No NOAEL was established at 100 mg/kg/day.",
                     "NOAEL was not 100 mg/kg/day.", "NOAEL was not less than 100 mg/kg/day."):
            with self.subTest(text=text):
                self.assertEqual(parse(text), [])

    def test_post_value_unestablished_language_cannot_become_reported_noael(self):
        for text in ("A NOAEL of 100 mg/kg/day could not be established in rats after 28 days of oral exposure.",
                     "NOAEL 100 mg/kg/day was not established in rats orally for 28 days.",
                     "NOAEL 100 mg/kg/day was undetermined.",
                     "LD50 500 mg/kg and NOAEL 10 mg/kg/day could not be established."):
            with self.subTest(text=text):
                self.assertEqual(parse(text), [])

    def test_explicit_metric_and_unit_are_both_required(self):
        self.assertEqual(parse("Rat oral 90 days, 100 mg/kg/day."), [])
        self.assertEqual(parse("Rat oral NOAEL = 100."), [])
        self.assertEqual(parse("LD50 = 5", heading="DILI severity class 5"), [])

    def test_inequalities_preserve_bound_and_display(self):
        for sign, expected in ((">", ">"), ("≥", ">="), ("<=", "<="),
                               ("greater than", ">"), ("at least", ">="),
                               ("less than or equal to", "<="), ("up to", "<=")):
            with self.subTest(sign=sign):
                value, = parse(f"Rat oral LD50 {sign} 2,000 mg/kg.")
                self.assertEqual(value.comparator, expected)
                self.assertEqual(value.value, 2000)
                self.assertEqual(value.value_text, "2,000")
                self.assertEqual(measurement_display_value(value), f"{expected}2,000 mg/kg")

    def test_reported_range_has_no_invented_midpoint(self):
        value, = parse("Rat oral NOAEL = 50–100 mg/kg/day.")
        self.assertEqual((value.value, value.value_low, value.value_high), (None, 50, 100))
        self.assertEqual(value.comparator, "range")
        self.assertEqual(measurement_display_value(value), "50–100 mg/kg/day")

    def test_between_range_and_unassigned_list_are_distinct(self):
        value, = parse("NOAEL between 50 and 100 mg/kg/day.")
        self.assertEqual((value.value_low, value.value_high), (50, 100))
        self.assertEqual(parse("NOAEL 50 and 100 mg/kg/day."), [])
        self.assertEqual(parse("NOAEL values 50, 100, 200 mg/kg/day."), [])
        self.assertEqual(parse("NOAEL 100–50 mg/kg/day."), [])

    def test_each_metric_has_own_explicit_value(self):
        values = parse("Rat oral NOAEL 10 mg/kg/day and LOAEL 30 mg/kg/day.")
        self.assertEqual([(v.metric, v.value) for v in values], [("NOAEL", 10), ("LOAEL", 30)])

    def test_explicit_metric_does_not_select_first_alternative_or_sex_specific_value(self):
        for text in ("NOAEL 50 mg/kg/day or 100 mg/kg/day",
                     "NOAEL 50 mg/kg/day in males and 100 mg/kg/day in females"):
            with self.subTest(text=text):
                self.assertEqual(parse(text), [])
        value, = parse("NOAEL 50 mg/kg/day in rats orally for 28 days")
        self.assertEqual((value.value, value.unit), (50, "mg/kg/day"))
        values = parse("NOAEL 50 mg/kg/day and LOAEL 100 mg/kg/day")
        self.assertEqual([(value.metric, value.value) for value in values], [("NOAEL", 50), ("LOAEL", 100)])

    def test_mixed_animal_and_cell_metrics_do_not_share_study_context(self):
        text = "NOAEL 10 mg/kg/day in a 28-day rat oral study, whereas an in vitro IC50 was 5 µM"
        values = parse(text)
        self.assertEqual([(v.metric, v.value, v.unit) for v in values],
                         [("NOAEL", 10, "mg/kg/day"), ("IC50", 5, "µM")])
        for value in values:
            self.assertEqual((value.species, value.route, value.duration, value.study_type),
                             (UNKNOWN, UNKNOWN, UNKNOWN, "unknown"))
            self.assertFalse(value.context_complete)
            self.assertIn("multi_metric_context_not_attributed", value.warnings)
            self.assertEqual(value.source_excerpt, text)

    def test_different_animal_studies_in_one_clause_do_not_share_context(self):
        values = parse("Rat oral 28 days NOAEL 10 mg/kg/day and dog intravenous 90 days LOAEL 20 mg/kg/day")
        self.assertEqual([(v.metric, v.value) for v in values], [("NOAEL", 10), ("LOAEL", 20)])
        self.assertTrue(all((v.species, v.route, v.duration, v.study_type) ==
                            (UNKNOWN, UNKNOWN, UNKNOWN, "unknown") for v in values))

    def test_single_metric_animal_and_cell_context_remains_unchanged(self):
        animal, = parse("NOAEL 10 mg/kg/day in a 28-day rat oral study")
        self.assertEqual((animal.species, animal.route, animal.duration, animal.study_type),
                         ("rat", "oral", "28 days", "in_vivo"))
        self.assertTrue(animal.context_complete)
        cell, = parse("In vitro IC50 5 µM in human hepatocytes")
        self.assertEqual((cell.species, cell.study_type), ("human", "in_vitro"))
        self.assertNotIn("multi_metric_context_not_attributed", cell.warnings)

    def test_joint_metric_labels_with_respectively_are_not_guessed(self):
        self.assertEqual(parse("NOAEL and LOAEL were 10 and 30 mg/kg/day, respectively."), [])

    def test_separate_studies_keep_separate_contexts(self):
        values = parse("Rat oral, 90 days: NOAEL 100 mg/kg/day; dog oral, 28 days: NOAEL 50 mg/kg/day.")
        self.assertEqual([(v.species, v.duration, v.value) for v in values],
                         [("rat", "90 days", 100), ("dog", "28 days", 50)])
        self.assertEqual(len(measurement_groups(values)), 2)
        self.assertEqual(metric_summary(values, "NOAEL")["display_value"], "")

    def test_ambiguous_same_record_context_is_explicitly_unknown(self):
        value, = parse("NOAEL 100 mg/kg/day.", study_context="Rat and dog; oral and intravenous; 28 days and 90 days.")
        self.assertEqual((value.species, value.route, value.duration), (UNKNOWN, UNKNOWN, UNKNOWN))
        self.assertIn("multiple_species_in_context", value.warnings)
        self.assertIn("multiple_routes_in_context", value.warnings)
        self.assertIn("multiple_durations_in_context", value.warnings)
        self.assertFalse(value.context_complete)

    def test_adjacent_study_context_is_not_borrowed(self):
        value, = parse("Rat oral, 90 days: study completed; NOAEL 100 mg/kg/day.")
        self.assertEqual((value.species, value.route, value.duration), (UNKNOWN, UNKNOWN, UNKNOWN))
        self.assertIn("species_not_stated", value.warnings)

    def test_sibling_metric_cannot_supply_another_studys_conditions(self):
        context = "NOAEL 10 mg/kg/day, rat, oral, 28 days."
        value, = parse("LOAEL 20 mg/kg/day.", study_context=context)
        self.assertEqual(value.source_context, context)
        self.assertEqual((value.species, value.route, value.duration), (UNKNOWN, UNKNOWN, UNKNOWN))
        self.assertIn("sibling_metric_context_not_attributed", value.warnings)

    def test_single_heading_label_can_bind_pubchem_numeric_value(self):
        value, = parse("350 mg/kg", heading="Toxicity > LD50 (rat, oral)",
                       study_context='PubChem numeric source (JSON): {"Number": [350], "Unit": "mg/kg"}')
        self.assertEqual((value.metric, value.value, value.species, value.route), ("LD50", 350, "rat", "oral"))
        self.assertIn('"Number": [350]', value.source_context)

    def test_value_name_preserves_metric_binding(self):
        value, = parse("20 mg/kg/day", value_name="NOAEL", study_context="Rat oral 28 days.")
        self.assertEqual((value.metric, value.duration), ("NOAEL", "28 days"))

    def test_multiple_heading_labels_and_severity_class_do_not_bind(self):
        self.assertEqual(parse("100 mg/kg", heading="Toxicity > LD50 / NOAEL"), [])
        self.assertEqual(parse("5", heading="Toxicity > DILI Severity Class"), [])
        self.assertEqual(parse("100 mg/kg", heading="Toxicity > LD50 > Unlabelled result"), [])

    def test_multinumber_structured_array_does_not_become_one_level(self):
        for text in ("[200, 400] mg/kg/day", "[200,400] mg/kg/day"):
            with self.subTest(text=text):
                self.assertEqual(parse(text, value_name="NOAEL"), [])

    def test_bare_value_lists_do_not_select_the_final_number(self):
        for text in ("50, 100, 200 mg/kg/day", "50 or 100 mg/kg/day", "50, 100 or 200 mg/kg/day"):
            with self.subTest(text=text):
                self.assertEqual(parse(text, value_name="NOAEL"), [])
                self.assertEqual(parse(text, heading="Toxicity > NOAEL"), [])
        value, = parse("Rat oral 90 days: 100 mg/kg/day", value_name="NOAEL")
        self.assertEqual((value.value, value.species, value.route, value.duration), (100, "rat", "oral", "90 days"))

    def test_metadata_illustration_and_current_negation_block_bare_measurements(self):
        for metadata in ({"study_context": "Illustrative example, not an observed study measurement."},
                         {"value_name": "Illustrative NOAEL"},
                         {"heading": "Illustrative study > NOAEL"},
                         {"study_context": "The study level could not be established."},
                         {"value_name": "NOAEL not established"}):
            with self.subTest(metadata=metadata):
                self.assertEqual(parse("100 mg/kg/day", **dict({"value_name": "NOAEL"}, **metadata)), [])
        # The existing sibling metric filter prevents a different metric's
        # unestablished status from negating this independently labelled value.
        value, = parse("100 mg/kg/day", value_name="NOAEL", study_context="LOAEL was not established.")
        self.assertEqual(value.metric, "NOAEL")
        self.assertIn("sibling_metric_context_not_attributed", value.warnings)

    def test_same_information_denial_applies_to_explicit_and_bare_values(self):
        for text in ("NOAEL=100 mg/kg/day", "100 mg/kg/day"):
            for context in ("Not established in this study.", "NOAEL could not be established."):
                with self.subTest(text=text, context=context):
                    self.assertEqual(parse(text, value_name="NOAEL", study_context=context), [])
            independent, = parse(text, value_name="NOAEL", study_context="LOAEL could not be established.")
            self.assertEqual(independent.metric, "NOAEL")

    def test_same_information_prediction_is_scoped_to_current_metric(self):
        for text in ("NOAEL=100 mg/kg/day", "100 mg/kg/day"):
            with self.subTest(text=text):
                predicted, = parse(text, value_name="NOAEL", study_context="Predicted NOAEL from QSAR, rat oral 28 days.")
                self.assertEqual(predicted.evidence_kind, "predicted")
                self.assertEqual((predicted.species, predicted.route, predicted.duration), (UNKNOWN, UNKNOWN, UNKNOWN))
                independent, = parse(text, value_name="NOAEL", study_context="Predicted LOAEL from QSAR.")
                self.assertEqual(independent.evidence_kind, "reported")

    def test_metadata_bounds_cannot_be_dropped_from_bare_value_binding(self):
        self.assertEqual(parse("100 mg/kg/day", value_name="NOAEL >"), [])
        self.assertEqual(parse("100 mg/kg/day", value_name="NOAEL", study_context="NOAEL below 100 mg/kg/day"), [])
        definition, = parse("100 mg/kg/day", value_name="NOAEL", study_context="No observed adverse effect level")
        self.assertEqual((definition.value, definition.comparator), (100, "="))
        independent, = parse("100 mg/kg/day", value_name="NOAEL", study_context="LOAEL below 100 mg/kg/day")
        self.assertEqual((independent.value, independent.comparator), (100, "="))

    def test_prediction_flags_are_retained(self):
        value, = parse("Predicted LD50 = 450 mg/kg (QSAR).")
        self.assertEqual((value.evidence_kind, value.study_type), ("predicted", "in_silico"))
        self.assertIn("predicted_value_not_measured", value.warnings)
        value, = parse("LD50 450 mg/kg (predicted).")
        self.assertEqual(value.evidence_kind, "predicted")
        value, = parse("450 mg/kg", value_name="Predicted LD50")
        self.assertEqual(value.evidence_kind, "predicted")

    def test_rat_model_is_not_automatically_a_computational_prediction(self):
        value, = parse("Rat model, oral, single-dose LD50 = 450 mg/kg.")
        self.assertEqual(value.evidence_kind, "reported")
        self.assertEqual(value.study_type, "in_vivo")

    def test_predictions_do_not_leak_from_previous_metric(self):
        values = parse("Predicted LD50 450 mg/kg, measured NOAEL 10 mg/kg/day.")
        self.assertEqual([x.evidence_kind for x in values], ["predicted", "reported"])

    def test_units_normalize_without_converting_dose_scale(self):
        for original, normalized in (("µg/kg bw/day", "µg/kg/day"), ("ug/kg/day", "µg/kg/day"),
                                     ("mg kg−1 day−1", "mg/kg/day"), ("uM", "µM"),
                                     ("μM", "µM"), ("mM", "mM"), ("mg/L", "mg/L")):
            with self.subTest(unit=original):
                value, = parse(f"IC50 = 4 {original}.")
                self.assertEqual(value.unit, normalized)
                self.assertEqual(value.unit_text, original)
                self.assertEqual(value.value, 4)

    def test_unsupported_compound_units_are_not_truncated(self):
        for unit in ("mg/kg/week", "mg/kg/month", "mg/kg bw/week", "mg/kg per week",
                     "mg/kg/7 days", "mg kg−1 week−1", "mg/kg/day/week", "mg/L/week"):
            with self.subTest(unit=unit):
                self.assertEqual(parse(f"NOAEL=100 {unit}"), [])
                self.assertEqual(parse(f"100 {unit}", value_name="NOAEL"), [])
        # An LC50 concentration followed by its exposure time is not a dose
        # denominator. This common source notation keeps both explicit parts.
        value, = parse("LC50 (rat) = 8,000 ppm/4 hr")
        self.assertEqual((value.unit, value.duration), ("ppm", "4 hours"))

    def test_unparsed_bounds_or_combined_approximation_cannot_become_exact(self):
        for qualified in ("> ca. 500", "< ca. 500", "> approximately 500", "ca. 500", "under 500",
                          "no more than 500", "no greater than 500", "no less than 500",
                          "up to approximately 500", "exceeds 500", "exceeded 500", "maximum 500", "minimum 500"):
            with self.subTest(qualified=qualified):
                self.assertEqual(parse(f"LD50 {qualified} mg/kg"), [])
                self.assertEqual(parse(f"{qualified} mg/kg", value_name="LD50"), [])
        for word, expected in (("below", "<"), ("above", ">")):
            with self.subTest(word=word):
                explicit, = parse(f"NOAEL {word} 10 mg/kg/day")
                bare, = parse(f"{word} 10 mg/kg/day", value_name="NOAEL")
                self.assertEqual((explicit.comparator, bare.comparator), (expected, expected))

    def test_prediction_in_current_value_metadata_is_retained(self):
        for metadata in ("(rat, oral, QSAR prediction)", "(rat, oral, in silico)",
                         "in rat orally, QSAR prediction"):
            with self.subTest(metadata=metadata):
                value, = parse(f"LD50 500 mg/kg {metadata}")
                self.assertEqual((value.evidence_kind, value.study_type), ("predicted", "in_silico"))
                bare, = parse(f"500 mg/kg {metadata}", value_name="LD50")
                self.assertEqual(bare.evidence_kind, "predicted")

    def test_prediction_prefix_of_next_metric_is_not_current_value_metadata(self):
        for separator in (" and predicted ", ", predicted "):
            with self.subTest(separator=separator):
                values = parse("LD50 500 mg/kg" + separator + "NOAEL 10 mg/kg/day")
                self.assertEqual([value.evidence_kind for value in values], ["reported", "predicted"])

    def test_prediction_suffix_does_not_leak_into_next_metric_prefix(self):
        for separator in (" and ", ", "):
            with self.subTest(separator=separator):
                text = "LD50 500 mg/kg (rat, oral, QSAR prediction)" + separator
                values = parse(text + "NOAEL 10 mg/kg/day")
                self.assertEqual([value.evidence_kind for value in values], ["predicted", "reported"])
                values = parse(text + "predicted (QSAR) NOAEL 10 mg/kg/day")
                self.assertEqual([value.evidence_kind for value in values], ["predicted", "predicted"])

    def test_exact_predicted_ld50_then_measured_noael_regression(self):
        values = parse("LD50 450 mg/kg (predicted), measured NOAEL 10 mg/kg/day")
        self.assertEqual([value.evidence_kind for value in values], ["predicted", "reported"])

    def test_ambiguous_multi_metric_parenthetical_values_are_not_attributed(self):
        for text in ("LD50 500 mg/kg (rat, oral, QSAR prediction and NOAEL 10 mg/kg/day)",
                     "LD50 500 mg/kg (QSAR prediction, NOAEL 10 mg/kg/day)",
                     "(LD50 500 mg/kg and NOAEL 10 mg/kg/day)"):
            with self.subTest(text=text):
                self.assertEqual(parse(text), [])

    def test_scientific_notation_and_parenthesized_metric(self):
        value, = parse("Rat oral LD(50) = 1.2e3 mg/kg.")
        self.assertEqual((value.metric, value.value, value.value_text), ("LD50", 1200, "1.2e3"))
        value, = parse("LD₅₀ = 500 mg/kg.")
        self.assertEqual(value.metric, "LD50")

    def test_invalid_numbers_never_become_positive_finite_doses(self):
        for number in ("-100", "−100", "NaN", "Infinity", "1e999", "1,5"):
            with self.subTest(number=number):
                self.assertEqual(parse(f"NOAEL {number} mg/kg/day."), [])
        for number in ("- 100", "− 100", "-\t100", "−\n100"):
            with self.subTest(bare_number=number):
                self.assertEqual(parse(f"{number} mg/kg/day", value_name="NOAEL"), [])

    def test_bmdl_response_levels_remain_separate(self):
        values = parse("BMDL5 10 mg/kg/day; BMDL10 20 mg/kg/day.")
        self.assertEqual([v.metric for v in values], ["BMDL", "BMDL"])
        self.assertEqual([v.metric_label for v in values], ["BMDL5", "BMDL10"])
        self.assertEqual(len(measurement_groups(values)), 2)

    def test_age_is_not_an_exposure_duration(self):
        value, = parse("Rats aged 8 weeks, oral LD50 500 mg/kg.")
        self.assertEqual(value.duration, UNKNOWN)

    def test_special_species_and_lc50_exposure_duration(self):
        value, = parse("Guinea pig oral single-dose LD50 500 mg/kg.")
        self.assertEqual(value.species, "guinea pig")
        value, = parse("Non-human primate oral NOAEL 10 mg/kg/day.")
        self.assertEqual(value.species, "monkey")
        value, = parse("Fish 96 hours LC50 1 mg/L.")
        self.assertEqual(value.duration, "96 hours")
        self.assertIn("non_mammalian_study_context", value.warnings)

    def test_identical_rows_deduplicate_but_retain_source_ids(self):
        first = finding("Rat oral NOAEL 100 mg/kg/day.")
        second = dict(first, finding_id="fixture-2")
        values = extract_toxicity_measurements([first, second])
        self.assertEqual(len(values), 1)
        self.assertEqual(values[0].source_finding_ids, ("fixture-1", "fixture-2"))
        self.assertEqual(values[0].measurement_id, extract_toxicity_measurements([first])[0].measurement_id)

    def test_different_sources_or_conflicting_results_are_not_deduplicated(self):
        values = extract_toxicity_measurements([
            finding("Rat oral NOAEL 100 mg/kg/day."),
            finding("Rat oral NOAEL 100 mg/kg/day.", source_url="https://example.org/study/2"),
            finding("Rat oral NOAEL 50 mg/kg/day."),
        ])
        self.assertEqual(len(values), 3)
        group, = measurement_groups(values)
        self.assertEqual(len(group["records"]), 3)
        self.assertEqual(metric_summary(values, "NOAEL")["status"], "multiple_results")
        self.assertEqual(metric_summary(values, "NOAEL")["display_value"], "")

    def test_grouping_never_pools_different_units_routes_species_or_durations(self):
        values = extract_toxicity_measurements([
            finding("Rat oral 90 days NOAEL 100 mg/kg/day."),
            finding("Rat oral 90 days NOAEL 0.1 g/kg/day."),
            finding("Rat intravenous 90 days NOAEL 100 mg/kg/day."),
            finding("Dog oral 90 days NOAEL 100 mg/kg/day."),
            finding("Rat oral 28 days NOAEL 100 mg/kg/day."),
        ])
        self.assertEqual(len(measurement_groups(values)), 5)
        self.assertEqual(metric_summary(values, "NOAEL")["status"], "multiple_contexts")

    def test_json_roundtrip_retains_provenance_and_rejects_invalid_numeric_payloads(self):
        value, = parse("Rat oral 90 days NOAEL > 100 mg/kg/day.")
        payload = json.loads(json.dumps(value.to_dict(), ensure_ascii=False, allow_nan=False))
        self.assertEqual(ToxicityMeasurement.from_dict(payload), value)
        for bad in (math.nan, math.inf, -1, True, "100"):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    ToxicityMeasurement.from_dict(dict(payload, value=bad))

    def test_metric_summary_signals_missing_and_predicted_only(self):
        self.assertEqual(metric_summary([], "NOAEL")["status"], "no_data")
        values = parse("Predicted NOAEL 100 mg/kg/day.")
        summary = metric_summary(values, "NOAEL")
        self.assertEqual((summary["status"], summary["reported_count"], summary["predicted_count"]),
                         ("predicted_only", 0, 1))
        with self.assertRaises(ValueError):
            metric_summary([], "NOEL")

    def test_illustrative_examples_are_not_attributed_as_study_values(self):
        self.assertEqual(parse("Example: NOAEL 100 mg/kg/day."), [])
        self.assertEqual(parse("100 mg/kg/day", value_name="NOAEL", study_context="Example value for documentation."), [])
        self.assertEqual(parse("For example, NOAEL 100 mg/kg/day could be used."), [])
        self.assertEqual(parse("Hypothetical LD50 300 mg/kg."), [])
        for prefix in ("e.g., ", "E.G., ", "e.g. ", "e.g.: "):
            with self.subTest(prefix=prefix):
                self.assertEqual(parse(prefix + "NOAEL 100 mg/kg/day"), [])
                self.assertEqual(parse(prefix + "100 mg/kg/day", value_name="NOAEL"), [])


if __name__ == "__main__":
    unittest.main()
