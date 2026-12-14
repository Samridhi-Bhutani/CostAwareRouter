from backend.app.rag.evidence_validation import validate_grounded_answer
from backend.app.router.validation import validate_direct_answer

CHUNKS = [{"label": "S1", "chunkId": "abc-0001", "content": "The policy repo rate was kept at 6.50 per cent."},
          {"label": "S2", "chunkId": "abc-0002", "content": "CRR was reduced by 50 basis points to 4.0 per cent."}]


def test_grounded_answer_valid():
    r = validate_grounded_answer("The repo rate stayed at 6.50% [S1]. CRR fell to 4% [S2].", CHUNKS)
    assert r["valid"] and r["cited_chunk_ids"] == ["abc-0001", "abc-0002"]


def test_short_grounded_number_with_page():
    chunks = [{"label": "S1", "chunkId": "annual-results", "pageOrSection": "Page 56",
               "content": "Net sales for 2018 were 32,765 million."}]
    query = "What were net sales in 2018?"
    assert validate_grounded_answer("$32,765 million (p. 56) [S1].", chunks, query=query)["valid"]
    assert not validate_grounded_answer("$32,765 million (page 14) [S1].", chunks, query=query)["valid"]
    assert not validate_grounded_answer("$99,000 million [S1].", chunks, query=query)["valid"]
    assert not validate_grounded_answer("[S1].", chunks, query=query)["valid"]


def test_grounded_answer_missing_citation():
    assert not validate_grounded_answer("The repo rate stayed at 6.50%.", CHUNKS)["valid"]


def test_grounded_answer_invented_source():
    r = validate_grounded_answer("The repo rate stayed at 6.50% [S7].", CHUNKS)
    assert not r["valid"] and r["invalid_citations"] == ["S7"]


def test_grounded_answer_unsupported_number():
    r = validate_grounded_answer("The repo rate stayed at 6.25% [S1].", CHUNKS)
    assert not r["valid"] and "6.25%" in r["unsupported_numbers"]


def test_percentage_must_match_as_percentage_not_date_digit():
    chunks = [{"label": "S1", "chunkId": "x-0", "content": "Directions dated July 2, 2025: no pre-payment charges."}]
    assert not validate_grounded_answer("Charges are capped at 2% [S1].", chunks)["valid"]


def test_number_must_be_in_cited_chunk_not_any_chunk():
    r = validate_grounded_answer("CRR fell to 4% [S1].", CHUNKS)
    assert not r["valid"]


def test_irrelevant_citation_cannot_establish_a_document_omission():
    chunks = [{"label": "S1", "chunkId": "paper", "content": "TAT-QA evaluates numerical reasoning."}]
    result = validate_grounded_answer(
        "[S1] The effective interest rate at sanction is not specified in this loan agreement.", chunks
    )
    assert not result["valid"] and "absent from the entire document" in result["reason"]


def test_explicit_negative_term_can_be_supported():
    chunks = [{"label": "S1", "chunkId": "agreement", "content": "No foreclosure charge applies."}]
    assert validate_grounded_answer("No foreclosure charge applies to this loan [S1].", chunks)["valid"]


def test_nonnumeric_claim_cannot_use_an_unrelated_citation():
    query = "What documents are needed for a reimbursement claim?"
    chunks = [{"label": "S1", "chunkId": "handbook",
               "content": "Employees may reserve a meeting room through the facilities portal."}]
    result = validate_grounded_answer(
        "Submit receipts and a signed reimbursement form [S1].", chunks, query=query
    )
    assert not result["valid"] and "does not match the question" in result["reason"]


def test_unrelated_citation_cannot_supply_number_to_a_relevant_claim():
    chunks = [
        {"label": "S1", "chunkId": "policy", "content": "The policy sets a deadline for expense reimbursement."},
        {"label": "S2", "chunkId": "calendar", "content": "The maintenance window lasts 30 days."},
    ]
    result = validate_grounded_answer("The expense reimbursement deadline is 30 days [S1, S2].",
                                     chunks, query="What is the expense reimbursement deadline?")
    assert not result["valid"] and "30" in result["unsupported_numbers"]


def test_grounded_bank_ratio_must_match_the_requested_population():
    query = "What was the CET1 capital ratio of scheduled commercial banks?"
    chunks = [
        {"label": "S1", "chunkId": "subset", "content": "The CET1 ratio of the select 46 banks was 13.9 per cent."},
        {"label": "S2", "chunkId": "aggregate", "content":
         "The CRAR and CET1 ratios of SCBs stood at 16.7 per cent and 14.0 per cent, respectively."},
    ]
    rejected = validate_grounded_answer("The reported CET1 ratio was 13.9% [S1].", chunks, query=query)
    assert not rejected["valid"] and "population" in rejected["reason"]
    assert not validate_grounded_answer("The ratio for select 46 banks was 13.9% [S1].", chunks, query=query)["valid"]
    assert validate_grounded_answer("The aggregate CET1 ratio was 14.0% [S2].", chunks, query=query)["valid"]
    assert not validate_grounded_answer("The aggregate CET1 ratio was 16.7% [S2].", chunks, query=query)["valid"]
    assert validate_grounded_answer("The reported CET1 ratio was 13.9% [S1].", chunks,
                                    query="What was the CET1 ratio for the select 46 banks?")["valid"]


def test_number_cannot_borrow_citation_from_another_sentence():
    for answer in (
        "CRR fell to 4% [S1]. The CRR decision was announced [S2].",
        "CRR fell to 4%. [S1] The CRR decision was announced. [S2]",
    ):
        result = validate_grounded_answer(answer, CHUNKS)
        assert not result["valid"] and "4%" in result["unsupported_numbers"]


def test_currency_scale_matches_only_compatible_amounts():
    chunks = [{"label": "S1", "chunkId": "x", "content": "The limit is INR 100 lakh."}]
    assert validate_grounded_answer("The maximum permitted limit is ₹1 crore [S1].", chunks)["valid"]
    assert not validate_grounded_answer("The maximum permitted limit is ₹100 [S1].", chunks)["valid"]
    assert not validate_grounded_answer("The maximum permitted limit is 100 lakh [S1].", chunks)["valid"]


def test_direct_answer_checks():
    assert validate_direct_answer("A savings account is a deposit account that pays interest.", "SUCCESS")["valid"]
    assert not validate_direct_answer("", "SUCCESS")["valid"]
    assert not validate_direct_answer("I don't know the answer to that question, sorry.", "SUCCESS")["valid"]
    assert not validate_direct_answer("储蓄账户是一种银行存款账户，可以获得利息收入和资金安全保障。", "SUCCESS")["valid"]
    assert not validate_direct_answer("A long enough answer that was cut off at the", "SUCCESS", "length")["valid"]
    assert not validate_direct_answer("Fine answer text here.", "MODEL_ERROR")["valid"]


def test_direct_answer_rbi_figures_warning():
    r = validate_direct_answer("The RBI repo rate is 6.5% according to the latest policy decision.", "SUCCESS")
    assert r["valid"] and r["warnings"]


def test_citation_only_answer_is_rejected():
    r = validate_grounded_answer("[S1]", CHUNKS)
    assert not r["valid"] and "answer has no content besides citations" in r["issues"]
