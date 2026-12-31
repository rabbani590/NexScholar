"""The sections of a proposal, and how each of the eight fields changes them.

The wording of a field comes from its discipline pack where the pack has it: ethics, quality criteria and what must not be
imposed. A section that a field or approach does not need is left out at first, and the researcher can put it back.
"""

from __future__ import annotations

from app.modules.skills import catalog

SECTIONS: dict[str, tuple[str, str]] = {
    "abstract": ("Abstract", "The problem, aim, approach and expected contribution in 150 to 300 words. Write it last."),
    "introduction": ("Introduction", "What the research is about, why now, and how the proposal is built up."),
    "background": ("Background", "The setting and the concepts a reader outside your topic needs."),
    "problem": ("Problem statement", "One specific problem, who it affects, and evidence that it exists."),
    "gap": ("Research gap", "What earlier work leaves open, with the papers that show it and the searches that looked for an answer."),
    "objectives": ("Aim and objectives", "One aim, then three to five objectives that can be shown to be met."),
    "questions": ("Research questions", "Questions that the method can answer. Each belongs to an objective."),
    "hypotheses": ("Hypotheses", "Testable statements that follow from theory, with their direction."),
    "literature": ("Literature review", "The debate, not a list: what is agreed, what is disputed, and where this work stands."),
    "methodology": ("Methodology", "The design and why it fits the questions better than the alternatives."),
    "sampling": ("Sampling", "Who or what is studied, how they are chosen, how many, and why this number."),
    "collection": ("Data collection", "Instruments and procedures, step by step, with their validity and a pilot."),
    "analysis": ("Data analysis plan", "The analysis for each question, decided before the data are seen."),
    "ethics": ("Ethics and data protection", "Consent, risk, confidentiality, storage and the approvals that are needed."),
    "contribution": ("Expected contribution", "What will be known or possible afterwards, without promising a result."),
    "limitations": ("Limitations", "What the design cannot show, and what you do about it."),
    "timeline": ("Timeline", "Stages with dates, dependencies and time for things that go wrong."),
    "budget": ("Budget", "Each cost with its reason. The table is calculated from the budget list."),
    "references": ("References", "Built from the works you cite in the text."),
}
# What a field calls these sections and asks of them.
FIELD: dict[str, dict[str, tuple[str, str]]] = {
    "arts-humanities": {
        "objectives": ("Aim and objectives", "What the argument sets out to show, and the steps toward it."),
        "sampling": ("Sources and corpus", "The archives, editions, works or voices, why these, whether access is confirmed, and what the record omits."),
        "collection": ("Working with the material", "Visits, transcription, translation, recording and documentation."),
        "analysis": ("Way of reading and theoretical frame", "The approach to the material, what the theory makes visible, and the strongest objection."),
    },
    "computer-science-ai": {
        "sampling": ("Data sets and splits", "Versions, licences and sizes, the unit that must not cross splits, and when the split was fixed."),
        "collection": ("Implementation and experiments", "Baselines, tuning budget for each method, seeds, hardware and workloads."),
        "analysis": ("Evaluation plan", "The primary metric and why it suits the task, ablations, robustness and how results are compared."),
    },
    "engineering-technology": {
        "sampling": ("Test cases and design variables", "Specimens, prototypes or models, the factors and their levels, and the number of repeats."),
        "collection": ("Experiments and simulation", "Rigs, instruments, calibration, mesh and solver settings, and standards followed."),
        "analysis": ("Verification, validation and uncertainty", "Comparison with theory or experiment, uncertainty budget and acceptance criteria."),
    },
    "life-sciences": {
        "sampling": ("Organisms, samples and replication", "The experimental unit, biological and technical replicates, randomisation, and how the number was set."),
        "collection": ("Protocols and measurement", "Materials, protocols, controls, blinding and batch planning."),
    },
    "management-commerce": {
        "sampling": ("Sample and access", "Organisations or respondents, how access is agreed, sample size and non-response."),
        "collection": ("Data and measures", "Constructs, scales with their source, secondary databases or interviews, and steps against common method bias."),
    },
    "medical-health": {
        "sampling": ("Participants and sample size", "Eligibility, recruitment, and the sample size with effect, power and loss to follow-up, or the reasoning for a qualitative number."),
        "collection": ("Interventions, outcomes and measurement", "The primary outcome and its time point, instruments, blinding, and safety monitoring."),
        "ethics": ("Ethics, registration and safety", "Committee approval, consent and capacity, registration, data protection and adverse events."),
    },
    "physical-sciences": {
        "sampling": ("Samples, targets or parameter range", "What is measured or computed, and the range that the claim covers."),
        "collection": ("Measurement or computation", "Apparatus, calibration, observing time, code and convergence."),
        "analysis": ("Analysis and uncertainty", "Fits, comparison with theory, and statistical and systematic uncertainty."),
    },
    "social-sciences": {
        "sampling": ("Sampling and access", "Population, frame, strategy, access, and why this number is enough for this approach."),
        "collection": ("Fieldwork and instruments", "Questionnaires, interviews, observation or documents, with piloting and your own position."),
    },
}
APPROACHES = ("quantitative", "qualitative", "mixed", "experimental", "computational", "theoretical", "interpretive")
NO_HYPOTHESES = {"qualitative", "interpretive"}
MAIN = {"abstract", "introduction", "problem", "objectives", "literature", "methodology", "timeline"}


def build(discipline: str, approach: str) -> list[dict]:
    pack, own, out = catalog.disciplines()[discipline], FIELD.get(discipline, {}), []
    avoid = " ".join(pack.get("do_not_impose", []))
    for n, (key, plain) in enumerate(SECTIONS.items(), 1):
        title, guidance = own.get(key, plain)
        if key == "ethics":
            guidance += "\n" + "\n".join(f"- {x}" for x in pack.get("ethics", []))
        if key == "methodology":
            fitting = [m for m in pack.get("methodologies", []) if approach in m.get("approaches", [])]
            guidance += "".join(f"\n- {m['name']}: {m['when']}" + (f" Report it by {m['reporting_guideline']}." if m.get("reporting_guideline") else "") for m in fitting[:8])
        if key == "analysis":
            guidance += "".join(f"\n- {x}" for x in (pack.get("evaluation_criteria") or {}).get(approach, []))
        included = not (key == "hypotheses" and (approach in NO_HYPOTHESES or discipline == "arts-humanities")) and not (
            approach == "theoretical" and key in ("sampling", "collection"))
        if key == "hypotheses" and not included:
            guidance += f"\nLeft out because this field and approach do not ask for it. {avoid}"
        out.append({"key": key, "title": title, "guidance": guidance, "position": n, "included": included})
    return out
