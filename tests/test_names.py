from __future__ import annotations

from labelpath.textutil import (
    clip_text,
    core_name,
    first_mention_snippet,
    generic_matches_seed,
    normalize_name,
    snippet_around,
)


def test_warfarin_matches_sodium_salt():
    assert generic_matches_seed("WARFARIN SODIUM", "warfarin")
    assert core_name("WARFARIN SODIUM") == "warfarin"


def test_combination_product_is_not_the_single_component():
    assert not generic_matches_seed(
        "AMOXICILLIN AND CLAVULANATE POTASSIUM", "amoxicillin"
    )
    assert generic_matches_seed(
        "AMOXICILLIN AND CLAVULANATE POTASSIUM",
        "amoxicillin and clavulanate potassium",
    )


def test_word_boundary_match_and_snippet():
    text = "Avoid concomitant use of warfarin with aspirin because of bleeding risk."
    snippet = first_mention_snippet(text, "aspirin")
    assert snippet is not None
    assert "aspirin" in snippet.lower()
    # "iron" as a bare word should be findable, but "iron deficiency" must not
    # count as a mention of "iron sucrose".
    assert first_mention_snippet("treated for iron deficiency anemia", "iron sucrose") is None


def test_normalize_biosimilar_suffix():
    assert normalize_name("epoetin alfa-epbx") == "epoetin alfa"


def test_common_salt_and_ester_forms_match_seed():
    assert generic_matches_seed("EDOXABAN TOSYLATE", "edoxaban")
    assert generic_matches_seed("FOSFOMYCIN TROMETHAMINE", "fosfomycin")
    assert generic_matches_seed("OLMESARTAN MEDOXOMIL", "olmesartan")
    assert generic_matches_seed("FLUTICASONE PROPIONATE", "fluticasone")
    assert generic_matches_seed("TRIAMCINOLONE ACETONIDE", "triamcinolone")
    assert generic_matches_seed("SODIUM FERRIC GLUCONATE COMPLEX", "sodium ferric gluconate")
    # Combination products must still not match a single-ingredient seed.
    assert not generic_matches_seed("AMLODIPINE AND OLMESARTAN MEDOXOMIL", "olmesartan")
    assert not generic_matches_seed("ALENDRONATE SODIUM AND CHOLECALCIFEROL", "cholecalciferol")


def test_longer_condition_phrase_wins_overlap():
    from labelpath.textutil import nonoverlapping_phrase_hits
    text = "Malignant hypertension is listed as a contraindication."
    hits = dict(nonoverlapping_phrase_hits(text, ["hypertension", "malignant hypertension"]))
    assert "malignant hypertension" in hits
    assert "hypertension" not in hits


def test_snippet_around_snaps_to_word_boundaries():
    text = "alpha beta midwordgamma delta epsilon zeta"
    start = text.index("midwordgamma")
    end = start + len("midwordgamma")
    # Radius 8 starts inside "beta" ("ta midw...") and ends inside "delta" ("...mma del").
    snippet = snippet_around(text, start, end, radius=8)
    assert "midwordgamma" in snippet
    assert not snippet.startswith("...ta ")
    assert not snippet.endswith("del...")
    body = snippet
    if body.startswith("..."):
        body = body[3:]
    if body.endswith("..."):
        body = body[:-3]
    words = text.split()
    tokens = body.split()
    assert tokens
    assert tokens[0] in words
    assert tokens[-1] in words


def test_clip_text_snaps_to_word_boundary():
    text = "one two three four five six"
    clipped = clip_text(text, 12)
    assert clipped.endswith("...")
    assert " " not in clipped[:-3] or not clipped[:-3].endswith("t")
    assert clipped == "one two..."
    assert clip_text("short text", 40) == "short text"


# --- Context filters used by ingest -----------------------------------------

from labelpath.textutil import (  # noqa: E402
    class_phrase_spans,
    contraindication_hit_excluded,
    first_allowed_mention,
    indication_hit_excluded,
    nonoverlapping_phrase_hits,
    sentence_bounds,
)


def _indication_hits(text, phrases):
    return dict(nonoverlapping_phrase_hits(text, phrases, exclude=indication_hit_excluded))


def test_sentence_bounds_skip_abbreviations():
    text = "Use with other agents (e.g., on angina, heart failure). Next sentence."
    start = text.index("heart failure")
    lo, hi = sentence_bounds(text, start, start + len("heart failure"))
    assert text[lo:hi].startswith("Use with other agents")
    assert "Next sentence" not in text[lo:hi]


def test_not_indicated_sentence_is_not_an_indication():
    text = (
        "Tamsulosin capsules are indicated for treatment of the signs and symptoms of "
        "benign prostatic hyperplasia. Tamsulosin capsules are not indicated for the "
        "treatment of hypertension."
    )
    hits = _indication_hits(text, ["hypertension", "benign prostatic hyperplasia"])
    assert "benign prostatic hyperplasia" in hits
    assert "hypertension" not in hits


def test_limitations_of_use_cues_are_excluded():
    for text, phrase in (
        ("Finasteride tablets are not approved for the prevention of prostate cancer.", "prostate cancer"),
        ("Glimepiride should not be used for the treatment of type 1 diabetes mellitus.", "type 1 diabetes mellitus"),
        ("Important Limitations of Use: Not for treating type 1 diabetes mellitus.", "type 1 diabetes mellitus"),
        ("Overtreatment with levothyroxine may induce hyperthyroidism.", "hyperthyroidism"),
        ("The efficacy of baclofen in stroke, cerebral palsy, and Parkinson's disease has not been established.", "stroke"),
    ):
        assert _indication_hits(text, [phrase]) == {}, text


def test_without_excludes_but_with_or_without_keeps():
    negated = "Coronary artery disease in patients without heart failure or an ejection fraction < 40%."
    assert "heart failure" not in _indication_hits(negated, ["heart failure"])
    kept = "Inpatient treatment of acute DVT with or without pulmonary embolism."
    assert "pulmonary embolism" in _indication_hits(kept, ["pulmonary embolism"])


def test_antihypertensive_class_paragraph_is_not_an_indication():
    text = (
        "Lisinopril is indicated for the treatment of hypertension, to lower blood pressure. "
        "The largest and most consistent cardiovascular outcome benefit has been a reduction "
        "in the risk of stroke, but reductions in myocardial infarction and cardiovascular "
        "mortality also have been seen regularly. Relative risk reduction from blood pressure "
        "reduction is similar across populations with varying absolute risk, so the absolute "
        "benefit is greater in patients who are at higher risk independent of their hypertension "
        "(for example, patients with diabetes or hyperlipidemia). Many antihypertensive drugs "
        "have additional approved indications and effects (e.g., on angina, heart failure, or "
        "diabetic kidney disease). Lisinopril is indicated to reduce the risk of myocardial "
        "infarction in hemodynamically stable patients."
    )
    phrases = ["hypertension", "stroke", "myocardial infarction", "hyperlipidemia", "heart failure"]
    hits = _indication_hits(text, phrases)
    assert set(hits) == {"hypertension", "myocardial infarction"}
    # The kept myocardial infarction snippet is the label's own indication sentence.
    assert "hemodynamically stable" in hits["myocardial infarction"]


def test_contraindication_exception_clause_is_excluded():
    text = (
        "Warfarin is contraindicated in pregnancy, except in pregnant women with mechanical "
        "heart valves, who are at high risk of thromboembolism."
    )
    hits = dict(
        nonoverlapping_phrase_hits(
            text, ["pregnancy", "thromboembolism"], exclude=contraindication_hit_excluded
        )
    )
    assert "pregnancy" in hits
    assert "thromboembolism" not in hits


def test_snri_class_phrase_is_not_a_norepinephrine_mention():
    text = (
        "These include selective serotonin reuptake inhibitors, serotonin norepinephrine "
        "reuptake inhibitors, and NSAIDs."
    )
    assert first_allowed_mention(text, "norepinephrine", class_phrase_spans(text)) is None
    for variant in (
        "serotonin and norepinephrine reuptake inhibitors (SNRIs)",
        "serotonin-norepinephrine reuptake inhibitors",
        "a norepinephrine-dopamine reuptake inhibitor",
        "inhibits the reuptake of serotonin and norepinephrine",
    ):
        assert first_allowed_mention(variant, "norepinephrine", class_phrase_spans(variant)) is None, variant


def test_genuine_norepinephrine_mention_after_a_class_phrase_is_kept():
    text = (
        "Serotonergic agents include serotonin-norepinephrine reuptake inhibitors. "
        "Vasopressive agents (e.g., epinephrine, norepinephrine) may raise blood pressure."
    )
    span = first_allowed_mention(text, "norepinephrine", class_phrase_spans(text))
    assert span is not None
    assert span[0] > text.index("Vasopressive")
