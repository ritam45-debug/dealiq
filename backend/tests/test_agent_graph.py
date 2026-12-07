"""Tests for app.services.agents.graph — the 10-agent LangGraph skeleton.

Node functions are tested directly with an injected mock LLMClient (not
through get_llm_client(), which would need a real-or-blocked network call —
see docs/ARCHITECTURE.md §5b). The full compiled graph is also exercised
end-to-end with get_llm_client and search_similar_chunks monkeypatched, to
prove the wiring itself (10 nodes, correct edges, state threading) works.
"""

from datetime import date
from unittest.mock import MagicMock

import pytest

from app.services.agents.graph import (
    build_deal_graph,
    company_intelligence_node,
    devils_advocate_node,
    financial_analyst_node,
    investment_committee_node,
    research_node,
    risk_node,
    structuring_node,
    synergy_node,
    valuation_node,
)
from app.services.agents.llm import LLMCallFailed, LLMUnavailable
from app.services.agents.state import (
    AGENT_NAMES,
    Citation,
    DealContext,
    FinancialAnalysisAssumptions,
    MetricSeriesInput,
    ProFormaAssumptions,
    RatioBoundInput,
    RiskAssumptions,
    RiskItem,
    StructuringAssumptions,
    SynergyAssumptions,
    SynergyScenarioAssumptions,
)
from app.services.deals import DealNotFound
from app.services.documents.retrieval import RetrievedChunk
from app.services.documents.storage import DocumentsUnavailable

REAL_DEAL_ID = "tcpl-capital-foods-2024"


def _base_state(**overrides) -> DealContext:
    fields = {"deal_id": REAL_DEAL_ID, "as_of": date(2026, 12, 7)}
    fields.update(overrides)
    return DealContext(**fields)


# --------------------------------------------------------------------------
# research_node
# --------------------------------------------------------------------------


def test_research_node_success_with_mocked_llm():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "This is a neutral research brief about the deal."
    state = _base_state()

    result = research_node(state, llm=mock_llm)

    assert result["research_brief"] == "This is a neutral research brief about the deal."
    assert result["research_provenance"] == "AI_GENERATED"
    assert len(result["agent_trace"]) == 1
    assert result["agent_trace"][0].agent == "research"
    assert result["agent_trace"][0].status == "ok"
    # The prompt sent to the LLM must be built from real deal facts, not invented ones.
    sent_prompt = mock_llm.complete.call_args[0][1]
    assert "Tata Consumer" in sent_prompt or REAL_DEAL_ID in sent_prompt or "Capital Foods" in sent_prompt


def test_research_node_unknown_deal_records_error_not_crash():
    mock_llm = MagicMock()
    state = _base_state(deal_id="not-a-real-deal")

    result = research_node(state, llm=mock_llm)

    assert result["agent_trace"][0].status == "error"
    mock_llm.complete.assert_not_called()


def test_research_node_llm_failure_records_error_not_crash():
    mock_llm = MagicMock()
    mock_llm.complete.side_effect = LLMCallFailed("network blocked")
    state = _base_state()

    result = research_node(state, llm=mock_llm)

    assert result["agent_trace"][0].status == "error"
    assert "network blocked" in result["agent_trace"][0].detail


# --------------------------------------------------------------------------
# company_intelligence_node
# --------------------------------------------------------------------------


def test_company_intelligence_node_skipped_without_question():
    mock_llm = MagicMock()
    state = _base_state()  # qa_question not set

    result = company_intelligence_node(state, llm=mock_llm)

    assert result["agent_trace"][0].status == "not_implemented"
    mock_llm.complete.assert_not_called()


def test_company_intelligence_node_answers_with_citations(monkeypatch):
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "The EBITDA margin was 15.28% (p. 2)."
    fake_chunks = [
        RetrievedChunk(document_id="doc-1", file_name="tcpl_q4.pdf", page_number=2, chunk_index=0, content="EBITDA was Rs 2,323 crore.", similarity=0.91),
    ]
    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", lambda *a, **k: fake_chunks)

    state = _base_state(qa_question="What was the EBITDA margin?")
    result = company_intelligence_node(state, llm=mock_llm)

    assert result["qa_answer"] == "The EBITDA margin was 15.28% (p. 2)."
    assert result["qa_provenance"] == "AI_GENERATED"
    assert len(result["qa_citations"]) == 1
    assert result["qa_citations"][0].page_number == 2
    assert result["qa_citations"][0].document_id == "doc-1"
    # The retrieved chunk's real content must have reached the prompt.
    sent_prompt = mock_llm.complete.call_args[0][1]
    assert "2,323" in sent_prompt
    assert "p. 2" in sent_prompt


def test_company_intelligence_node_no_matching_chunks(monkeypatch):
    mock_llm = MagicMock()
    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", lambda *a, **k: [])

    state = _base_state(qa_question="Something with no matches")
    result = company_intelligence_node(state, llm=mock_llm)

    assert "No relevant document excerpts" in result["qa_answer"]
    assert result["qa_citations"] == []
    mock_llm.complete.assert_not_called()  # never asks the LLM to answer from nothing


def test_company_intelligence_node_handles_documents_unavailable(monkeypatch):
    mock_llm = MagicMock()

    def raise_unavailable(*a, **k):
        raise DocumentsUnavailable("no database configured")

    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", raise_unavailable)

    state = _base_state(qa_question="Any question")
    result = company_intelligence_node(state, llm=mock_llm)

    assert result["agent_trace"][0].status == "error"
    assert "no database configured" in result["agent_trace"][0].detail


# --------------------------------------------------------------------------
# build_deal_graph — structural + end-to-end wiring
# --------------------------------------------------------------------------


def test_build_deal_graph_has_all_ten_agent_nodes():
    compiled = build_deal_graph()
    node_names = set(compiled.get_graph().nodes.keys()) - {"__start__", "__end__"}
    assert node_names == set(AGENT_NAMES)


def test_build_deal_graph_runs_end_to_end_with_mocked_llm(monkeypatch):
    monkeypatch.setattr("app.services.agents.graph.get_llm_client", lambda: MagicMock(complete=MagicMock(return_value="mocked output")))
    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", lambda *a, **k: [])

    compiled = build_deal_graph()
    initial = DealContext(deal_id=REAL_DEAL_ID, as_of=date(2026, 12, 7), qa_question="What happened?")
    result = compiled.invoke(initial)

    # research ran for real (mocked LLM), company_intelligence had a question but no chunks found
    assert result["research_brief"] == "mocked output"
    assert result["research_provenance"] == "AI_GENERATED"
    assert "No relevant document excerpts" in result["qa_answer"]

    # All 10 agents left a trace entry, in order.
    trace_agents = [r.agent for r in result["agent_trace"]]
    assert trace_agents == AGENT_NAMES

    # financial_analyst/valuation now narrate real (possibly empty) CalculatedMetric data.
    assert result.get("financial_analyst_notes") == "mocked output"
    assert result.get("financial_analyst_provenance") == "AI_GENERATED"
    assert result.get("valuation_notes") == "mocked output"
    assert result.get("valuation_provenance") == "AI_GENERATED"
    statuses = {r.agent: r.status for r in result["agent_trace"]}
    assert statuses["financial_analyst"] == "ok"
    assert statuses["valuation"] == "ok"

    # synergy/structuring need assumptions this run didn't supply — honest "not_implemented".
    assert statuses["synergy"] == "not_implemented"
    assert statuses["structuring"] == "not_implemented"
    assert result.get("synergy_result") is None
    assert result.get("structuring_result") is None

    # risk, devils_advocate and investment_committee all have something to run
    # on (research_brief at minimum) and use the same mocked LLM.
    assert statuses["risk"] == "ok"
    assert result["risk_notes"] == "mocked output"
    assert result["risk_provenance"] == "AI_GENERATED"
    assert statuses["devils_advocate"] == "ok"
    assert result["devils_advocate_notes"] == "mocked output"
    assert statuses["investment_committee"] == "ok"
    assert result["investment_committee_recommendation"] == "mocked output"


def test_build_deal_graph_handles_research_failure_without_crashing_rest(monkeypatch):
    monkeypatch.setattr("app.services.agents.graph.get_llm_client", lambda: MagicMock(complete=MagicMock(side_effect=LLMCallFailed("blocked"))))
    monkeypatch.setattr("app.services.agents.graph.search_similar_chunks", lambda *a, **k: [])

    compiled = build_deal_graph()
    initial = DealContext(deal_id=REAL_DEAL_ID, as_of=date(2026, 12, 7))
    result = compiled.invoke(initial)

    trace_by_agent = {r.agent: r.status for r in result["agent_trace"]}
    assert trace_by_agent["research"] == "error"
    assert result.get("research_brief") is None
    # The rest of the graph still ran to completion rather than aborting.
    assert len(result["agent_trace"]) == len(AGENT_NAMES)


# --------------------------------------------------------------------------
# synergy_node
# --------------------------------------------------------------------------


def test_synergy_node_without_assumptions_is_not_implemented():
    state = _base_state()
    result = synergy_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "not_implemented"
    assert "synergy_assumptions" in result["agent_trace"][0].detail


def test_synergy_node_computes_real_pv_with_mocked_narrative():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Synergies are worth a meaningful present value under these assumptions."
    assumptions = SynergyAssumptions(
        cost_synergies_annual=100, revenue_synergies_annual=50, revenue_synergy_margin=0.4,
        ramp_schedule=[0.5, 1.0], tax_rate=0.25, discount_rate=0.10,
    )
    state = _base_state(synergy_assumptions=assumptions)
    result = synergy_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["synergy_provenance"] == "ESTIMATED"
    assert result["synergy_result"].present_value == pytest.approx(40.909091 + 74.380165, rel=1e-5)
    assert result["synergy_notes"] == mock_llm.complete.return_value
    # The prompt given to the LLM must contain the real computed number, not a guess.
    prompt = mock_llm.complete.call_args.args[1]
    assert "115.29" in prompt or f"{result['synergy_result'].present_value:.2f}" in prompt


def test_synergy_node_rejects_bad_assumptions_as_error_not_crash():
    assumptions = SynergyAssumptions(
        cost_synergies_annual=-1, revenue_synergies_annual=0, revenue_synergy_margin=0,
        ramp_schedule=[1.0], tax_rate=0.1, discount_rate=0.1,
    )
    state = _base_state(synergy_assumptions=assumptions)
    result = synergy_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "error"
    assert result.get("synergy_result") is None


def test_synergy_node_keeps_real_number_even_if_narrative_llm_fails():
    mock_llm = MagicMock()
    mock_llm.complete.side_effect = LLMCallFailed("blocked")
    assumptions = SynergyAssumptions(
        cost_synergies_annual=10, revenue_synergies_annual=0, revenue_synergy_margin=0,
        ramp_schedule=[1.0], tax_rate=0.0, discount_rate=0.05,
    )
    state = _base_state(synergy_assumptions=assumptions)
    result = synergy_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "error"
    assert result["synergy_result"].present_value == pytest.approx(10 / 1.05)
    assert result["synergy_provenance"] == "ESTIMATED"


def test_synergy_node_nets_integration_costs():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Integration costs eat into year-one synergies."
    assumptions = SynergyAssumptions(
        cost_synergies_annual=100, revenue_synergies_annual=50, revenue_synergy_margin=0.4,
        ramp_schedule=[0.5, 1.0], tax_rate=0.25, discount_rate=0.10,
        integration_costs=[40, 10],
    )
    state = _base_state(synergy_assumptions=assumptions)
    result = synergy_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["synergy_result"].total_integration_cost_after_tax == pytest.approx(37.5)
    assert result["synergy_result"].net_after_tax_undiscounted == pytest.approx(97.5)
    prompt = mock_llm.complete.call_args.args[1]
    assert "integration costs" in prompt.lower()


def test_synergy_node_runs_multiple_scenarios():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Base case looks healthiest; conservative is still positive."
    scenarios = [
        SynergyScenarioAssumptions(
            name="Conservative", cost_synergies_annual=50, revenue_synergies_annual=0,
            revenue_synergy_margin=0, ramp_schedule=[1.0], tax_rate=0.25, discount_rate=0.10,
        ),
        SynergyScenarioAssumptions(
            name="Base", cost_synergies_annual=100, revenue_synergies_annual=50,
            revenue_synergy_margin=0.4, ramp_schedule=[0.5, 1.0], tax_rate=0.25, discount_rate=0.10,
        ),
    ]
    state = _base_state(synergy_scenarios=scenarios)
    result = synergy_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["synergy_scenario_provenance"] == "ESTIMATED"
    names = [r.name for r in result["synergy_scenario_results"]]
    assert names == ["Conservative", "Base"]
    assert result["synergy_scenario_results"][1].result.present_value == pytest.approx(40.909091 + 74.380165, rel=1e-5)
    # No single synergy_assumptions given -> that field stays unset.
    assert result.get("synergy_result") is None


def test_synergy_node_bad_scenario_is_error():
    scenarios = [
        SynergyScenarioAssumptions(
            name="Bad", cost_synergies_annual=-10, revenue_synergies_annual=0,
            revenue_synergy_margin=0, ramp_schedule=[1.0], tax_rate=0.1, discount_rate=0.1,
        ),
    ]
    state = _base_state(synergy_scenarios=scenarios)
    result = synergy_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "error"
    assert result.get("synergy_scenario_results") is None


# --------------------------------------------------------------------------
# financial_analyst_node / valuation_node
# --------------------------------------------------------------------------


def test_financial_analyst_node_narrates_real_calculated_metrics():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "EV/Revenue sits in a normal range for the sector."
    state = _base_state()
    result = financial_analyst_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["financial_analyst_notes"] == mock_llm.complete.return_value
    assert result["financial_analyst_provenance"] == "AI_GENERATED"
    prompt = mock_llm.complete.call_args.args[1]
    # Either real calculated metrics were fed in, or the node said plainly there were none —
    # never silence, and never a number it wasn't given.
    assert "Calculated metrics" in prompt or "No calculated financial metrics are available" in prompt


def test_financial_analyst_node_unknown_deal_records_error():
    state = _base_state(deal_id="does-not-exist")
    result = financial_analyst_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "error"
    assert result.get("financial_analyst_notes") is None


def test_financial_analyst_node_flags_real_yoy_and_ratio_anomalies():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Revenue growth and leverage both look unusual this period."
    assumptions = FinancialAnalysisAssumptions(
        yoy_series=[MetricSeriesInput(metric="revenue", periods=["FY23", "FY24"], values=[100.0, 200.0])],
        yoy_threshold=0.30,
        ratio_values={"net_debt_to_ebitda": 6.0},
        ratio_bounds={"net_debt_to_ebitda": RatioBoundInput(ceiling=4.0)},
    )
    state = _base_state(financial_analysis_assumptions=assumptions)
    result = financial_analyst_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["anomaly_flags_provenance"] == "CALCULATED"
    kinds = {f.kind for f in result["anomaly_flags"]}
    assert kinds == {"yoy_growth", "ratio_threshold"}
    prompt = mock_llm.complete.call_args.args[1]
    assert "Anomaly flags" in prompt


def test_financial_analyst_node_computes_real_linear_forecast():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Revenue is trending up at a steady rate."
    assumptions = FinancialAnalysisAssumptions(
        forecast_metric="revenue",
        forecast_values=[100.0, 110.0, 120.0, 130.0],
        forecast_periods_ahead=2,
    )
    state = _base_state(financial_analysis_assumptions=assumptions)
    result = financial_analyst_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["forecast_provenance"] == "ESTIMATED"
    assert result["forecast_result"].slope == pytest.approx(10.0)
    assert result["forecast_result"].forecasted_values == pytest.approx([140.0, 150.0])
    prompt = mock_llm.complete.call_args.args[1]
    assert "ESTIMATED" in prompt


def test_financial_analyst_node_bad_assumptions_is_error():
    assumptions = FinancialAnalysisAssumptions(forecast_metric="revenue", forecast_values=[100.0])
    state = _base_state(financial_analysis_assumptions=assumptions)
    result = financial_analyst_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "error"
    assert result.get("forecast_result") is None


def test_valuation_node_names_unwired_methods_rather_than_estimating():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "A reference multiple exists; DCF and CCA are not yet usable."
    state = _base_state()
    result = valuation_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["valuation_notes"] == mock_llm.complete.return_value
    assert result["valuation_provenance"] == "AI_GENERATED"
    prompt = mock_llm.complete.call_args.args[1]
    assert "DCF" in prompt and "Comparable Companies" in prompt


def test_valuation_node_unknown_deal_records_error():
    state = _base_state(deal_id="does-not-exist")
    result = valuation_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "error"
    assert result.get("valuation_notes") is None


# --------------------------------------------------------------------------
# risk_node
# --------------------------------------------------------------------------


def test_risk_node_success_grounds_prompt_in_real_deal_facts():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Key risks: unverified balance sheet data, integration risk."
    state = _base_state(research_brief="A short research brief.")
    result = risk_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["risk_notes"] == mock_llm.complete.return_value
    assert result["risk_provenance"] == "AI_GENERATED"
    prompt = mock_llm.complete.call_args.args[1]
    assert "Capital Foods" in prompt or "Tata Consumer" in prompt
    assert "A short research brief." in prompt


def test_risk_node_unknown_deal_records_error():
    state = _base_state(deal_id="does-not-exist")
    result = risk_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "error"
    assert result.get("risk_notes") is None


def test_risk_node_computes_real_expected_loss_score():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Integration risk dominates the exposure here."
    assumptions = RiskAssumptions(
        deal_value=1000,
        items=[
            RiskItem(name="Regulatory delay", category="Regulatory", probability=0.2, impact_amount=1000),
            RiskItem(name="Integration failure", category="Operational", probability=0.5, impact_amount=200, mitigation="100-day plan"),
        ],
    )
    state = _base_state(risk_assumptions=assumptions)
    result = risk_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["risk_score_provenance"] == "CALCULATED"
    assert result["risk_score"].total_expected_loss == pytest.approx(300.0)
    assert result["risk_score"].overall_severity == "critical"
    assert result["risk_score"].risks[0].name == "Regulatory delay"
    prompt = mock_llm.complete.call_args.args[1]
    assert "expected loss" in prompt.lower()


def test_risk_node_bad_risk_assumptions_is_error():
    assumptions = RiskAssumptions(
        deal_value=1000,
        items=[RiskItem(name="x", category="Other", probability=1.5, impact_amount=10)],
    )
    state = _base_state(risk_assumptions=assumptions)
    result = risk_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "error"
    assert result.get("risk_score") is None


def test_risk_node_llm_failure_keeps_real_score():
    mock_llm = MagicMock()
    mock_llm.complete.side_effect = LLMCallFailed("boom")
    assumptions = RiskAssumptions(
        deal_value=1000,
        items=[RiskItem(name="x", category="Other", probability=0.5, impact_amount=100)],
    )
    state = _base_state(risk_assumptions=assumptions)
    result = risk_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "error"
    assert result["risk_score"].total_expected_loss == pytest.approx(50.0)
    assert result.get("risk_notes") is None


# --------------------------------------------------------------------------
# structuring_node
# --------------------------------------------------------------------------


def test_structuring_node_without_assumptions_is_not_implemented():
    state = _base_state()
    result = structuring_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "not_implemented"


def test_structuring_node_computes_real_accretion_dilution():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "This deal is modestly accretive to EPS."
    assumptions = StructuringAssumptions(
        acquirer_net_income=1000, acquirer_shares_outstanding=500, target_net_income=100,
        cash_consideration=800, new_shares_issued=0, financing_rate=0.08, tax_rate=0.25,
        pretax_synergies_annual=40,
    )
    state = _base_state(structuring_assumptions=assumptions)
    result = structuring_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["structuring_result"].pro_forma_eps == pytest.approx(2.164)
    assert result["structuring_result"].accretion_dilution_pct == pytest.approx(0.082)
    # Fed a synergy figure in, so the result inherits ESTIMATED, not CALCULATED.
    assert result["structuring_provenance"] == "ESTIMATED"
    # No pro_forma assumptions supplied -> those fields stay unset.
    assert result["structuring_result"].goodwill is None
    assert result["structuring_result"].roic is None
    assert result["structuring_result"].payback_years is None


def test_structuring_node_computes_pro_forma_balance_sheet_roic_and_payback():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Pro forma leverage and returns look reasonable."
    assumptions = StructuringAssumptions(
        acquirer_net_income=1000, acquirer_shares_outstanding=500, target_net_income=100,
        cash_consideration=900, new_shares_issued=0, financing_rate=0.08, tax_rate=0.25,
        pro_forma=ProFormaAssumptions(
            acquirer_assets=5000, acquirer_liabilities=2000,
            target_assets=1200, target_liabilities=400,
            new_debt_raised=300, new_equity_issued=200,
            combined_ebit=800, invested_capital=4000,
            annual_after_tax_cash_flow=180,
        ),
    )
    state = _base_state(structuring_assumptions=assumptions)
    result = structuring_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    r = result["structuring_result"]
    assert r.goodwill == pytest.approx(300.0)
    assert r.pro_forma_total_assets == pytest.approx(5900.0)
    assert r.pro_forma_total_liabilities == pytest.approx(2700.0)
    assert r.pro_forma_equity == pytest.approx(3200.0)
    assert r.roic == pytest.approx((800 * 0.75) / 4000)
    assert r.payback_years == pytest.approx(900 / 180)
    prompt = mock_llm.complete.call_args.args[1]
    assert "ROIC" in prompt and "Payback" in prompt


def test_structuring_node_bad_pro_forma_assumptions_is_error():
    assumptions = StructuringAssumptions(
        acquirer_net_income=1000, acquirer_shares_outstanding=500, target_net_income=100,
        cash_consideration=900, tax_rate=0.25,
        pro_forma=ProFormaAssumptions(
            acquirer_assets=-1, acquirer_liabilities=0, target_assets=0, target_liabilities=0,
        ),
    )
    state = _base_state(structuring_assumptions=assumptions)
    result = structuring_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "error"
    assert result.get("structuring_result") is None


def test_structuring_node_without_synergies_is_calculated_not_estimated():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Dilutive deal."
    assumptions = StructuringAssumptions(
        acquirer_net_income=1000, acquirer_shares_outstanding=500, target_net_income=50,
        cash_consideration=0, new_shares_issued=200, financing_rate=0.0, tax_rate=0.25,
    )
    state = _base_state(structuring_assumptions=assumptions)
    result = structuring_node(state, llm=mock_llm)
    assert result["structuring_provenance"] == "CALCULATED"
    assert result["structuring_result"].accretion_dilution_pct < 0


def test_structuring_node_rejects_bad_assumptions_as_error_not_crash():
    assumptions = StructuringAssumptions(
        acquirer_net_income=0, acquirer_shares_outstanding=500, target_net_income=0,
        cash_consideration=0, new_shares_issued=0, financing_rate=0, tax_rate=0.1,
    )
    state = _base_state(structuring_assumptions=assumptions)
    result = structuring_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "error"
    assert result.get("structuring_result") is None


# --------------------------------------------------------------------------
# devils_advocate_node
# --------------------------------------------------------------------------


def test_devils_advocate_node_with_nothing_to_critique_is_not_implemented():
    state = _base_state()
    result = devils_advocate_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "not_implemented"


def test_devils_advocate_node_critiques_upstream_notes():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "The synergy assumptions look optimistic given no track record."
    state = _base_state(research_brief="Brief.", synergy_notes="Synergies look great.")
    result = devils_advocate_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["devils_advocate_notes"] == mock_llm.complete.return_value
    assert result["devils_advocate_provenance"] == "AI_GENERATED"
    prompt = mock_llm.complete.call_args.args[1]
    assert "Synergies look great." in prompt


# --------------------------------------------------------------------------
# investment_committee_node
# --------------------------------------------------------------------------


def test_investment_committee_node_with_nothing_available_is_not_implemented():
    state = _base_state()
    result = investment_committee_node(state, llm=MagicMock())
    assert result["agent_trace"][0].status == "not_implemented"


def test_investment_committee_node_synthesizes_and_names_whats_missing():
    mock_llm = MagicMock()
    mock_llm.complete.return_value = "Recommendation: proceed with conditions."
    state = _base_state(research_brief="Brief.", devils_advocate_notes="Be careful about X.")
    result = investment_committee_node(state, llm=mock_llm)
    assert result["agent_trace"][0].status == "ok"
    assert result["investment_committee_recommendation"] == mock_llm.complete.return_value
    assert result["investment_committee_provenance"] == "AI_GENERATED"
    prompt = mock_llm.complete.call_args.args[1]
    assert "Missing" in prompt
    assert "Synergy" in prompt  # named as missing since synergy_notes wasn't set
