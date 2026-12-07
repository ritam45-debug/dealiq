"""LangGraph skeleton for the 10-agent deal-analysis pipeline.

Seven of the ten nodes are now implemented: `research`, `company_intelligence`
(Phase 4), and `synergy`, `risk`, `structuring`, `devils_advocate`,
`investment_committee` (Phase 5/6). `financial_analyst` and `valuation`
remain honest stubs — the deterministic engines they'd narrate over already
run directly in the Financial Analysis and Valuation Centre modules (see
docs/ARCHITECTURE.md §4b), so an agent narrating them is deferred rather
than built on top of an engine that isn't itself wired to real TCPL/Capital
Foods inputs yet.

Every node that does call an LLM builds its prompt from only what's already
in DealContext or fetched here via deterministic calls (get_store(),
search_similar_chunks(), compute_synergy_pv(), compute_accretion_dilution())
— never lets the model introduce a figure that isn't already backed by a
stored observation, a retrieved document chunk, or a caller-supplied,
explicitly-ESTIMATED assumption. Synergy and Structuring compute nothing
unless the caller supplies assumptions (SynergyAssumptions /
StructuringAssumptions on DealContext) — no default run-rate, ramp,
discount rate or financing cost is ever assumed on the caller's behalf;
without them, those nodes record "not_implemented" rather than guessing.
"""

from __future__ import annotations

from datetime import datetime, timezone

from langgraph.graph import END, StateGraph

from app.repositories.seed_store import get_store
from app.services.agents.llm import LLMCallFailed, LLMClient, LLMUnavailable, get_llm_client
from app.services.agents.state import (
    AGENT_NAMES,
    AgentRunRecord,
    AnomalyFlagResult,
    Citation,
    DealContext,
    ForecastResultOutput,
    RiskScoreResult,
    ScoredRiskResult,
    StructuringResult,
    SynergyResult,
    SynergyScenarioResult,
    SynergyYearResult,
)
from app.services.deals import DealNotFound, build_deal_view
from app.services.documents.retrieval import RetrievedChunk, search_similar_chunks
from app.services.documents.storage import DocumentsUnavailable
from app.services.embeddings.gemini import EmbeddingsCallFailed, EmbeddingsUnavailable
from app.services.finance.accretion_dilution import compute_accretion_dilution
from app.services.finance.pro_forma import compute_payback_period, compute_pro_forma_balance_sheet, compute_roic
from app.services.finance.risk_scoring import RiskItemInput, compute_risk_score
from app.services.finance.synergies import SynergyScenario, compute_synergy_pv, compute_synergy_scenarios
from app.services.finance.trend_analysis import (
    MetricSeries,
    RatioBound,
    detect_ratio_threshold_anomalies,
    detect_yoy_anomalies,
    linear_trend_forecast,
)

FINANCIAL_ANALYST_SYSTEM_PROMPT = (
    "You are the Financial Analyst agent. You are given a list of already-computed, deterministic "
    "financial metrics (each with its formula) for a deal. Write a 2-4 sentence plain-language "
    "summary of what they show. State every number exactly as given — never recompute, round "
    "differently, or state a metric you were not given. If the list is empty, say plainly that no "
    "calculated metrics are available yet rather than describing the company from general knowledge."
)

VALUATION_SYSTEM_PROMPT = (
    "You are the Valuation agent. You are given whatever reference valuation multiple(s) are "
    "already computed for a deal, plus which valuation methods are built but not yet wired to "
    "real inputs for this deal. Write a 2-4 sentence plain-language summary. State every number "
    "exactly as given — never invent a DCF or comparable-companies value that wasn't given to you, "
    "and say plainly when a method isn't usable yet rather than estimating a placeholder for it."
)

RESEARCH_SYSTEM_PROMPT = (
    "You are the Research agent in an M&A deal-intelligence platform. You write a short, "
    "neutral research brief about a deal using ONLY the deal facts and known data limitations "
    "given to you below. Never state a financial figure that was not given to you verbatim. "
    "If something is unknown or not yet loaded, say so plainly rather than estimating it. "
    "Keep it to 3-5 sentences."
)

QA_SYSTEM_PROMPT = (
    "You are the Company Intelligence agent. Answer the user's question using ONLY the "
    "document excerpts given below, each labeled with its page number. Cite the page number(s) "
    "you used inline, like (p. 3). If the excerpts don't contain the answer, say so plainly — "
    "never guess or use outside knowledge."
)

SYNERGY_SYSTEM_PROMPT = (
    "You are the Synergy agent. You are given the output of a deterministic present-value "
    "calculation over supplied assumptions. Write a 2-4 sentence plain-language summary of "
    "what it shows. State every number exactly as given — never recompute, round differently, "
    "or add a figure not given to you. Make clear these rest on the stated assumptions, not "
    "verified facts."
)

RISK_SYSTEM_PROMPT = (
    "You are the Risk agent in an M&A deal-intelligence platform. Using ONLY the deal facts, "
    "data limitations, and any other agents' notes given below, identify the 3-5 most material "
    "risks to this deal (e.g. unverified or incomplete data, integration, concentration, "
    "regulatory). Never invent a risk around a specific number you were not given — if you "
    "flag a financial risk, name it in general terms unless a figure was actually supplied. "
    "Keep it to a short bulleted list in plain prose (no markdown bullets, just short sentences)."
)

STRUCTURING_SYSTEM_PROMPT = (
    "You are the Structuring agent. You are given the output of a deterministic EPS "
    "accretion/dilution calculation over supplied assumptions. Write a 2-4 sentence "
    "plain-language summary of what it shows (accretive or dilutive, and by how much). "
    "State every number exactly as given — never recompute or round differently. Make clear "
    "this rests on the stated assumptions, not verified facts."
)

DEVILS_ADVOCATE_SYSTEM_PROMPT = (
    "You are the Devil's Advocate agent in an M&A deal-intelligence platform. You are given "
    "the same evidence and notes the other agents produced. Your job is to critique it: find "
    "the weakest assumption, the most optimistic claim, and whatever the other agents may have "
    "understated or missed, especially around data that is estimated, unverified, or simply "
    "missing. Do not soften your critique to be agreeable. If the evidence given to you is thin "
    "(e.g. only a research brief, with no synergy or structuring numbers), say plainly that "
    "there isn't enough here yet to stress-test and name what's missing. Keep it to 3-5 sentences."
)

INVESTMENT_COMMITTEE_SYSTEM_PROMPT = (
    "You are the Investment Committee agent, synthesizing the other agents' work into a "
    "recommendation. Using ONLY the notes given below (including the Devil's Advocate's "
    "critique), state a recommendation (proceed / proceed with conditions / do not proceed) "
    "and a brief rationale. Explicitly name which agents' output you had and which you did not "
    "— never imply a fuller analysis happened than what you were actually given. Keep it to "
    "4-6 sentences."
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _record(agent: str, status: str, started_at: datetime, detail: str | None = None) -> AgentRunRecord:
    return AgentRunRecord(agent=agent, status=status, started_at=started_at, finished_at=_now(), detail=detail)


def _stub_node(agent_name: str):
    """A graph node for an agent not yet implemented. Appends a trace entry
    and returns state unchanged — never writes placeholder narrative text
    into the field a real implementation would eventually populate."""

    def node(state: DealContext) -> dict:
        started = _now()
        return {"agent_trace": state.agent_trace + [_record(agent_name, "not_implemented", started, "Not implemented in this phase — see docs/ARCHITECTURE.md §5.")]}

    return node


def financial_analyst_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    """Narrates the deterministic CalculatedMetric list build_deal_view()
    already produces (app/services/deals.py — EV/Revenue, YoY growth,
    EBITDA margin, all CALCULATED from stored observations). Never
    recomputes anything itself; if the deal has no calculated metrics yet,
    says so rather than inventing one.

    When state.financial_analysis_assumptions is supplied, also runs
    deterministic YoY/ratio-threshold anomaly detection and/or a simple
    linear-trend forecast (app/services/finance/trend_analysis.py) over the
    caller-stated figures — same discipline as risk/synergy/structuring:
    a real number is computed here, in code, before the LLM narrates it;
    the LLM never invents the figures themselves."""
    started = _now()
    update: dict = {}
    try:
        a = state.financial_analysis_assumptions
        if a is not None:
            if a.yoy_series:
                series = [MetricSeries(metric=s.metric, periods=s.periods, values=s.values) for s in a.yoy_series]
                ratio_flags = []
                if a.ratio_values:
                    bounds = {
                        name: RatioBound(floor=b.floor, ceiling=b.ceiling)
                        for name, b in (a.ratio_bounds or {}).items()
                    }
                    ratio_flags = detect_ratio_threshold_anomalies(a.ratio_values, bounds) if bounds else []
                yoy_flags = detect_yoy_anomalies(series, threshold=a.yoy_threshold)
                all_flags = yoy_flags + ratio_flags
                update["anomaly_flags"] = [
                    AnomalyFlagResult(
                        metric=f.metric,
                        kind=f.kind,
                        period_label=f.period_label,
                        value=f.value,
                        reference_value=f.reference_value,
                        deviation=f.deviation,
                        severity=f.severity,
                    )
                    for f in all_flags
                ]
                update["anomaly_flags_provenance"] = "CALCULATED"
            elif a.ratio_values and a.ratio_bounds:
                bounds = {name: RatioBound(floor=b.floor, ceiling=b.ceiling) for name, b in a.ratio_bounds.items()}
                flags = detect_ratio_threshold_anomalies(a.ratio_values, bounds)
                update["anomaly_flags"] = [
                    AnomalyFlagResult(
                        metric=f.metric,
                        kind=f.kind,
                        period_label=f.period_label,
                        value=f.value,
                        reference_value=f.reference_value,
                        deviation=f.deviation,
                        severity=f.severity,
                    )
                    for f in flags
                ]
                update["anomaly_flags_provenance"] = "CALCULATED"

            if a.forecast_metric and a.forecast_values:
                fr = linear_trend_forecast(a.forecast_values, periods_ahead=a.forecast_periods_ahead)
                update["forecast_result"] = ForecastResultOutput(
                    metric=a.forecast_metric,
                    slope=fr.slope,
                    intercept=fr.intercept,
                    r_squared=fr.r_squared,
                    forecasted_values=fr.forecasted_values,
                )
                update["forecast_provenance"] = "ESTIMATED"

        llm = llm or get_llm_client()
        store = get_store()
        view = build_deal_view(store, state.deal_id, as_of=state.as_of)
        fact_lines: list[str] = []
        if not view.calculated:
            fact_lines.append("No calculated financial metrics are available for this deal as of this date.")
        else:
            fact_lines.append(
                "Calculated metrics:\n" + "\n".join(f"- {m.label}: {m.value} {m.unit} ({m.formula})" for m in view.calculated)
            )
        if update.get("anomaly_flags"):
            fact_lines.append(
                "Anomaly flags (deterministic, from the analyst's own stated series/bands):\n"
                + "\n".join(
                    f"- {fl.metric} [{fl.kind}] {fl.period_label}: value={fl.value}, "
                    f"reference={fl.reference_value}, deviation={fl.deviation:.4f}, severity={fl.severity}"
                    for fl in update["anomaly_flags"]
                )
            )
        elif a is not None and (a.yoy_series or a.ratio_values):
            fact_lines.append("No anomalies were flagged against the stated thresholds/bands.")
        if update.get("forecast_result"):
            fc = update["forecast_result"]
            fact_lines.append(
                f"Linear-trend forecast for {fc.metric} (ESTIMATED, not an observed fact): "
                f"slope={fc.slope:.4f}, R^2={fc.r_squared:.4f}, "
                f"forecasted values={[round(v, 4) for v in fc.forecasted_values]}"
            )
        facts = "\n\n".join(fact_lines)
        notes = llm.complete(FINANCIAL_ANALYST_SYSTEM_PROMPT, facts)
        update["financial_analyst_notes"] = notes
        update["financial_analyst_provenance"] = "AI_GENERATED"
        update["agent_trace"] = state.agent_trace + [_record("financial_analyst", "ok", started)]
        return update
    except DealNotFound as e:
        return {"agent_trace": state.agent_trace + [_record("financial_analyst", "error", started, str(e))]}
    except ValueError as e:
        return {"agent_trace": state.agent_trace + [_record("financial_analyst", "error", started, str(e))]}
    except (LLMUnavailable, LLMCallFailed) as e:
        update["agent_trace"] = state.agent_trace + [_record("financial_analyst", "error", started, str(e))]
        return update


def valuation_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    """Narrates whatever reference valuation multiple build_deal_view()
    already computes (currently EV/Revenue trailing), and names which
    deterministic valuation engines (DCF, CCA, precedent transactions —
    app/services/finance/{dcf,comps}.py) exist but aren't wired to real
    inputs for this deal yet, rather than estimating a number for them."""
    started = _now()
    try:
        llm = llm or get_llm_client()
        store = get_store()
        view = build_deal_view(store, state.deal_id, as_of=state.as_of)
        ev_multiples = [m for m in view.calculated if m.metric == "ev_to_revenue_trailing"]
        parts = []
        if ev_multiples:
            parts.append("Reference multiple(s):\n" + "\n".join(f"- {m.label}: {m.value}{m.unit} ({m.formula})" for m in ev_multiples))
        else:
            parts.append("No reference valuation multiple is available for this deal yet.")
        parts.append(
            "Methods built but not wired to real inputs for this deal: DCF (needs a WACC build-up and "
            "FCFF forecast — these are analyst assumptions, not stored facts), Comparable Companies "
            "(needs peer market enterprise values, which aren't loaded), a multi-deal precedent set "
            "(only this one transaction is loaded)."
        )
        notes = llm.complete(VALUATION_SYSTEM_PROMPT, "\n\n".join(parts))
        return {
            "valuation_notes": notes,
            "valuation_provenance": "AI_GENERATED",
            "agent_trace": state.agent_trace + [_record("valuation", "ok", started)],
        }
    except DealNotFound as e:
        return {"agent_trace": state.agent_trace + [_record("valuation", "error", started, str(e))]}
    except (LLMUnavailable, LLMCallFailed) as e:
        return {"agent_trace": state.agent_trace + [_record("valuation", "error", started, str(e))]}


def research_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    started = _now()
    try:
        llm = llm or get_llm_client()
        store = get_store()
        view = build_deal_view(store, state.deal_id, as_of=state.as_of)
        facts = (
            f"Deal: {view.deal.name}\n"
            f"Announced: {view.deal.announced_on}\n"
            f"As of: {state.as_of}\n"
            f"Known data limitations:\n" + "\n".join(f"- {l}" for l in view.limitations)
        )
        brief = llm.complete(RESEARCH_SYSTEM_PROMPT, facts)
        return {
            "research_brief": brief,
            "research_provenance": "AI_GENERATED",
            "agent_trace": state.agent_trace + [_record("research", "ok", started)],
        }
    except DealNotFound as e:
        return {"agent_trace": state.agent_trace + [_record("research", "error", started, str(e))]}
    except (LLMUnavailable, LLMCallFailed) as e:
        return {"agent_trace": state.agent_trace + [_record("research", "error", started, str(e))]}


def company_intelligence_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    started = _now()
    if not state.qa_question:
        # No question asked this run — this agent is a Q&A agent, not a pipeline
        # step that always has something to say. Record it as skipped, not run.
        return {"agent_trace": state.agent_trace + [_record("company_intelligence", "not_implemented", started, "No qa_question set on this run.")]}

    try:
        llm = llm or get_llm_client()
        chunks: list[RetrievedChunk] = search_similar_chunks(state.qa_question, top_k=5, company_id=None)
        if not chunks:
            return {
                "qa_answer": "No relevant document excerpts were found to answer this question.",
                "qa_citations": [],
                "qa_provenance": "AI_GENERATED",
                "agent_trace": state.agent_trace + [_record("company_intelligence", "ok", started, "No matching chunks.")],
            }
        context = "\n\n".join(f"[p. {c.page_number}] {c.content}" for c in chunks)
        prompt = f"Question: {state.qa_question}\n\nDocument excerpts:\n{context}"
        answer = llm.complete(QA_SYSTEM_PROMPT, prompt)
        citations = [
            Citation(document_id=c.document_id, file_name=c.file_name, page_number=c.page_number, similarity=c.similarity)
            for c in chunks
        ]
        return {
            "qa_answer": answer,
            "qa_citations": citations,
            "qa_provenance": "AI_GENERATED",
            "agent_trace": state.agent_trace + [_record("company_intelligence", "ok", started)],
        }
    except (DocumentsUnavailable, EmbeddingsUnavailable, EmbeddingsCallFailed, LLMUnavailable, LLMCallFailed) as e:
        return {"agent_trace": state.agent_trace + [_record("company_intelligence", "error", started, str(e))]}


def _to_synergy_result(pv) -> SynergyResult:
    return SynergyResult(
        years=[
            SynergyYearResult(
                year=y.year,
                ramp_fraction=y.ramp_fraction,
                pretax_synergies=y.pretax_synergies,
                after_tax_synergies=y.after_tax_synergies,
                integration_cost_pretax=y.integration_cost_pretax,
                integration_cost_after_tax=y.integration_cost_after_tax,
                net_after_tax=y.net_after_tax,
                present_value=y.present_value,
            )
            for y in pv.years
        ],
        total_after_tax_undiscounted=pv.total_after_tax_undiscounted,
        total_integration_cost_after_tax=pv.total_integration_cost_after_tax,
        net_after_tax_undiscounted=pv.net_after_tax_undiscounted,
        present_value=pv.present_value,
    )


def synergy_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    started = _now()
    if state.synergy_assumptions is None and not state.synergy_scenarios:
        return {"agent_trace": state.agent_trace + [_record("synergy", "not_implemented", started, "No synergy_assumptions or synergy_scenarios supplied on this run.")]}

    update: dict = {}
    try:
        a = state.synergy_assumptions
        pv = None
        if a is not None:
            pv = compute_synergy_pv(
                cost_synergies_annual=a.cost_synergies_annual,
                revenue_synergies_annual=a.revenue_synergies_annual,
                revenue_synergy_margin=a.revenue_synergy_margin,
                ramp_schedule=a.ramp_schedule,
                tax_rate=a.tax_rate,
                discount_rate=a.discount_rate,
                integration_costs=a.integration_costs,
            )
            update["synergy_result"] = _to_synergy_result(pv)
            update["synergy_provenance"] = "ESTIMATED"

        scenario_results = None
        if state.synergy_scenarios:
            scenario_results = compute_synergy_scenarios(
                [
                    SynergyScenario(
                        name=s.name,
                        cost_synergies_annual=s.cost_synergies_annual,
                        revenue_synergies_annual=s.revenue_synergies_annual,
                        revenue_synergy_margin=s.revenue_synergy_margin,
                        ramp_schedule=s.ramp_schedule,
                        tax_rate=s.tax_rate,
                        discount_rate=s.discount_rate,
                        integration_costs=s.integration_costs,
                    )
                    for s in state.synergy_scenarios
                ]
            )
            update["synergy_scenario_results"] = [
                SynergyScenarioResult(name=r.name, result=_to_synergy_result(r.result)) for r in scenario_results
            ]
            update["synergy_scenario_provenance"] = "ESTIMATED"

        llm = llm or get_llm_client()
        fact_lines = []
        if pv is not None:
            fact_lines.append(
                f"Assumptions: cost synergies {a.cost_synergies_annual}/yr, revenue synergies {a.revenue_synergies_annual}/yr "
                f"at {a.revenue_synergy_margin:.0%} margin, ramp {a.ramp_schedule}, tax {a.tax_rate:.0%}, discount rate {a.discount_rate:.0%}"
                + (f", integration costs {a.integration_costs}" if a.integration_costs else "")
                + f".\nResult: total after-tax undiscounted = {pv.total_after_tax_undiscounted:.2f}, "
                f"net of integration costs = {pv.net_after_tax_undiscounted:.2f}, present value = {pv.present_value:.2f}."
            )
        if scenario_results is not None:
            fact_lines.append(
                "Scenario comparison:\n"
                + "\n".join(f"- {r.name}: present value = {r.result.present_value:.2f}" for r in scenario_results)
            )
        facts = "\n\n".join(fact_lines)
        notes = llm.complete(SYNERGY_SYSTEM_PROMPT, facts)
        update["synergy_notes"] = notes
        update["agent_trace"] = state.agent_trace + [_record("synergy", "ok", started)]
        return update
    except ValueError as e:
        return {"agent_trace": state.agent_trace + [_record("synergy", "error", started, str(e))]}
    except (LLMUnavailable, LLMCallFailed) as e:
        # The deterministic number(s) are still real even if the narrative failed —
        # keep them, but mark the trace as an error so the caller knows the
        # narrative step didn't complete.
        update["agent_trace"] = state.agent_trace + [_record("synergy", "error", started, str(e))]
        return update


def risk_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    started = _now()
    update: dict = {}

    # Deterministic expected-loss scoring runs first and independently of the
    # LLM narrative: probability x impact is arithmetic, not something an LLM
    # should be estimating in prose (app/services/finance/risk_scoring.py).
    if state.risk_assumptions is not None:
        try:
            a = state.risk_assumptions
            scored = compute_risk_score(
                [
                    RiskItemInput(
                        name=item.name,
                        category=item.category,
                        probability=item.probability,
                        impact_amount=item.impact_amount,
                        mitigation=item.mitigation,
                    )
                    for item in a.items
                ],
                deal_value=a.deal_value,
            )
            update["risk_score"] = RiskScoreResult(
                risks=[
                    ScoredRiskResult(
                        name=r.name,
                        category=r.category,
                        probability=r.probability,
                        impact_amount=r.impact_amount,
                        expected_loss=r.expected_loss,
                        exposure_pct=r.exposure_pct,
                        severity=r.severity,
                        mitigation=r.mitigation,
                    )
                    for r in scored.risks
                ],
                total_expected_loss=scored.total_expected_loss,
                total_exposure_pct=scored.total_exposure_pct,
                overall_severity=scored.overall_severity,
            )
            update["risk_score_provenance"] = "CALCULATED"
        except ValueError as e:
            update["agent_trace"] = state.agent_trace + [_record("risk", "error", started, f"risk_assumptions invalid: {e}")]
            return update

    try:
        llm = llm or get_llm_client()
        store = get_store()
        view = build_deal_view(store, state.deal_id, as_of=state.as_of)
        parts = [
            f"Deal: {view.deal.name}",
            f"Announced: {view.deal.announced_on}",
            f"As of: {state.as_of}",
            "Known data limitations:\n" + "\n".join(f"- {l}" for l in view.limitations),
        ]
        if state.research_brief:
            parts.append(f"Research agent's brief: {state.research_brief}")
        if state.financial_analyst_notes:
            parts.append(f"Financial Analyst agent's notes: {state.financial_analyst_notes}")
        if state.valuation_notes:
            parts.append(f"Valuation agent's notes: {state.valuation_notes}")
        if state.synergy_notes:
            parts.append(f"Synergy agent's notes: {state.synergy_notes}")
        if state.structuring_notes:
            parts.append(f"Structuring agent's notes: {state.structuring_notes}")
        if "risk_score" in update:
            rs = update["risk_score"]
            parts.append(
                "Computed risk score (deterministic, probability x impact; do not "
                "recompute or restate different numbers):\n"
                + "\n".join(
                    f"- {r.name} ({r.category}): probability {r.probability:.0%}, "
                    f"impact {r.impact_amount}, expected loss {r.expected_loss:.2f} "
                    f"({r.exposure_pct:.1%} of deal value, severity {r.severity})"
                    for r in rs.risks
                )
                + f"\nTotal expected loss: {rs.total_expected_loss:.2f} "
                f"({rs.total_exposure_pct:.1%} of deal value, overall severity {rs.overall_severity})"
            )
        facts = "\n\n".join(parts)
        notes = llm.complete(RISK_SYSTEM_PROMPT, facts)
        update["risk_notes"] = notes
        update["risk_provenance"] = "AI_GENERATED"
        update["agent_trace"] = state.agent_trace + [_record("risk", "ok", started)]
        return update
    except DealNotFound as e:
        update["agent_trace"] = state.agent_trace + [_record("risk", "error", started, str(e))]
        return update
    except (LLMUnavailable, LLMCallFailed) as e:
        update["agent_trace"] = state.agent_trace + [_record("risk", "error", started, str(e))]
        return update


def structuring_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    started = _now()
    if state.structuring_assumptions is None:
        return {"agent_trace": state.agent_trace + [_record("structuring", "not_implemented", started, "No structuring_assumptions supplied on this run.")]}

    try:
        a = state.structuring_assumptions
        ad = compute_accretion_dilution(
            acquirer_net_income=a.acquirer_net_income,
            acquirer_shares_outstanding=a.acquirer_shares_outstanding,
            target_net_income=a.target_net_income,
            cash_consideration=a.cash_consideration,
            new_shares_issued=a.new_shares_issued,
            financing_rate=a.financing_rate,
            tax_rate=a.tax_rate,
            pretax_synergies_annual=a.pretax_synergies_annual,
        )
        result_fields: dict = {
            "standalone_eps": ad.standalone_eps,
            "pro_forma_eps": ad.pro_forma_eps,
            "accretion_dilution_pct": ad.accretion_dilution_pct,
            "pro_forma_net_income": ad.pro_forma_net_income,
            "pro_forma_shares_outstanding": ad.pro_forma_shares_outstanding,
        }
        fact_lines = [
            f"Standalone EPS {ad.standalone_eps:.4f}, pro forma EPS {ad.pro_forma_eps:.4f}, "
            f"{'accretive' if ad.accretion_dilution_pct >= 0 else 'dilutive'} by {abs(ad.accretion_dilution_pct):.2%}. "
            f"Pro forma net income {ad.pro_forma_net_income:.2f} over {ad.pro_forma_shares_outstanding:.0f} shares."
        ]

        if a.pro_forma is not None:
            pf = a.pro_forma
            bs = compute_pro_forma_balance_sheet(
                acquirer_assets=pf.acquirer_assets,
                acquirer_liabilities=pf.acquirer_liabilities,
                target_assets=pf.target_assets,
                target_liabilities=pf.target_liabilities,
                cash_consideration=a.cash_consideration,
                new_debt_raised=pf.new_debt_raised,
                new_equity_issued=pf.new_equity_issued,
            )
            result_fields.update(
                goodwill=bs.goodwill,
                pro_forma_total_assets=bs.pro_forma_total_assets,
                pro_forma_total_liabilities=bs.pro_forma_total_liabilities,
                pro_forma_equity=bs.pro_forma_equity,
            )
            fact_lines.append(
                f"Pro forma balance sheet: goodwill {bs.goodwill:.2f}, total assets {bs.pro_forma_total_assets:.2f}, "
                f"total liabilities {bs.pro_forma_total_liabilities:.2f}, equity {bs.pro_forma_equity:.2f}."
            )
            if pf.combined_ebit is not None and pf.invested_capital is not None:
                nopat = pf.combined_ebit * (1 - a.tax_rate)
                roic = compute_roic(nopat=nopat, invested_capital=pf.invested_capital)
                result_fields["roic"] = roic
                fact_lines.append(f"ROIC {roic:.2%} (NOPAT {nopat:.2f} / invested capital {pf.invested_capital:.2f}).")
            if pf.annual_after_tax_cash_flow is not None:
                payback = compute_payback_period(
                    net_cash_investment=a.cash_consideration,
                    annual_after_tax_cash_flow=pf.annual_after_tax_cash_flow,
                )
                result_fields["payback_years"] = payback
                fact_lines.append(f"Payback period {payback:.2f} years (cash consideration {a.cash_consideration:.2f} / annual after-tax cash flow {pf.annual_after_tax_cash_flow:.2f}).")

        result = StructuringResult(**result_fields)
        # Inherits ESTIMATED if the caller fed in a (necessarily estimated)
        # synergy figure; otherwise every input is a plain stated figure, so
        # the arithmetic itself is CALCULATED.
        provenance = "ESTIMATED" if a.pretax_synergies_annual else "CALCULATED"
        llm = llm or get_llm_client()
        facts = " ".join(fact_lines)
        notes = llm.complete(STRUCTURING_SYSTEM_PROMPT, facts)
        return {
            "structuring_result": result,
            "structuring_notes": notes,
            "structuring_provenance": provenance,
            "agent_trace": state.agent_trace + [_record("structuring", "ok", started)],
        }
    except ValueError as e:
        return {"agent_trace": state.agent_trace + [_record("structuring", "error", started, str(e))]}
    except (LLMUnavailable, LLMCallFailed) as e:
        return {
            "structuring_result": StructuringResult(**result_fields) if "result_fields" in locals() else None,
            "structuring_provenance": ("ESTIMATED" if a.pretax_synergies_annual else "CALCULATED") if "result_fields" in locals() else None,
            "agent_trace": state.agent_trace + [_record("structuring", "error", started, str(e))],
        }


def devils_advocate_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    started = _now()
    parts = []
    if state.research_brief:
        parts.append(f"Research brief: {state.research_brief}")
    if state.financial_analyst_notes:
        parts.append(f"Financial Analyst notes: {state.financial_analyst_notes}")
    if state.valuation_notes:
        parts.append(f"Valuation notes: {state.valuation_notes}")
    if state.synergy_notes:
        parts.append(f"Synergy notes: {state.synergy_notes}")
    if state.risk_notes:
        parts.append(f"Risk notes: {state.risk_notes}")
    if state.structuring_notes:
        parts.append(f"Structuring notes: {state.structuring_notes}")
    if not parts:
        return {"agent_trace": state.agent_trace + [_record("devils_advocate", "not_implemented", started, "No upstream agent output to critique yet.")]}

    try:
        llm = llm or get_llm_client()
        notes = llm.complete(DEVILS_ADVOCATE_SYSTEM_PROMPT, "\n\n".join(parts))
        return {
            "devils_advocate_notes": notes,
            "devils_advocate_provenance": "AI_GENERATED",
            "agent_trace": state.agent_trace + [_record("devils_advocate", "ok", started)],
        }
    except (LLMUnavailable, LLMCallFailed) as e:
        return {"agent_trace": state.agent_trace + [_record("devils_advocate", "error", started, str(e))]}


def investment_committee_node(state: DealContext, llm: LLMClient | None = None) -> dict:
    started = _now()
    available = []
    missing = []
    for label, value in [
        ("Research", state.research_brief),
        ("Financial Analyst", state.financial_analyst_notes),
        ("Valuation", state.valuation_notes),
        ("Synergy", state.synergy_notes),
        ("Risk", state.risk_notes),
        ("Structuring", state.structuring_notes),
        ("Devil's Advocate", state.devils_advocate_notes),
    ]:
        (available if value else missing).append(label)

    if not available:
        return {"agent_trace": state.agent_trace + [_record("investment_committee", "not_implemented", started, "No agent output available to synthesize.")]}

    try:
        llm = llm or get_llm_client()
        parts = [f"Available agent output: {', '.join(available)}.", f"Missing (not run this time): {', '.join(missing) if missing else 'none'}."]
        if state.research_brief:
            parts.append(f"Research: {state.research_brief}")
        if state.financial_analyst_notes:
            parts.append(f"Financial Analyst: {state.financial_analyst_notes}")
        if state.valuation_notes:
            parts.append(f"Valuation: {state.valuation_notes}")
        if state.synergy_notes:
            parts.append(f"Synergy: {state.synergy_notes}")
        if state.risk_notes:
            parts.append(f"Risk: {state.risk_notes}")
        if state.structuring_notes:
            parts.append(f"Structuring: {state.structuring_notes}")
        if state.devils_advocate_notes:
            parts.append(f"Devil's Advocate critique: {state.devils_advocate_notes}")
        recommendation = llm.complete(INVESTMENT_COMMITTEE_SYSTEM_PROMPT, "\n\n".join(parts))
        return {
            "investment_committee_recommendation": recommendation,
            "investment_committee_provenance": "AI_GENERATED",
            # Non-negotiable per docs/ARCHITECTURE.md §5: an AI_GENERATED
            # recommendation is never the final word — it always requires a
            # human reviewer's sign-off before it can drive a real decision.
            "requires_human_review": True,
            "agent_trace": state.agent_trace + [_record("investment_committee", "ok", started)],
        }
    except (LLMUnavailable, LLMCallFailed) as e:
        return {"agent_trace": state.agent_trace + [_record("investment_committee", "error", started, str(e))]}


def build_deal_graph():
    """Compile the 10-node skeleton graph. Real nodes: research,
    company_intelligence, synergy, risk, structuring, devils_advocate,
    investment_committee. financial_analyst and valuation remain stubs —
    see module docstring."""
    graph = StateGraph(DealContext)

    graph.add_node("origination", _stub_node("origination"))
    graph.add_node("research", research_node)
    graph.add_node("company_intelligence", company_intelligence_node)
    graph.add_node("financial_analyst", financial_analyst_node)
    graph.add_node("valuation", valuation_node)
    graph.add_node("synergy", synergy_node)
    graph.add_node("risk", risk_node)
    graph.add_node("structuring", structuring_node)
    graph.add_node("devils_advocate", devils_advocate_node)
    graph.add_node("investment_committee", investment_committee_node)

    graph.set_entry_point("origination")
    for i in range(len(AGENT_NAMES) - 1):
        graph.add_edge(AGENT_NAMES[i], AGENT_NAMES[i + 1])
    graph.add_edge(AGENT_NAMES[-1], END)

    return graph.compile()
