from __future__ import annotations

import json
import re
from typing import Any, Dict, List


def extract_json_object(raw: str) -> Dict[str, Any]:
    """Safely extract a JSON object from an LLM response (including fenced markdown blocks)."""
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def build_critic_prompt(original_task: str, agent_outputs: List[Dict[str, str]]) -> str:
    sections = []
    for item in agent_outputs:
        sections.append(f"### Agent: {item['agent_name']} ({item['role']})\n{item['output'][:4500]}")
    joined = "\n\n".join(sections)
    return (
        "Audit the following multi-agent outputs against the original task.\n"
        "Respond ONLY with a valid JSON object matching this exact schema:\n"
        "{\n"
        '  "consensus_level": "high" | "medium" | "low",\n'
        '  "evidence_status": "grounded" | "mixed" | "insufficient",\n'
        '  "agreements": ["concrete point agents agree on"],\n'
        '  "disagreements": [{"topic": "...", "positions": ["Agent A: ...", "Agent B: ..."], "resolution": "..."}],\n'
        '  "unsupported_claims": [{"claim": "...", "agent": "...", "reason": "..."}],\n'
        '  "missing_evidence": ["what data or source is still needed"],\n'
        '  "overall_assessment": "concise factual assessment",\n'
        '  "agent_reliability_notes": [{"agent": "...", "evidence_rating": "strong|moderate|weak", "note": "..."}]\n'
        "}\n\n"
        "Do NOT treat confident tone as verified truth. Flag any specific number, date, or pricing claim lacking source verification.\n\n"
        f"## Original Task\n{original_task}\n\n"
        f"## Agent Outputs\n{joined}"
    )


def normalize_confidence_map(raw_critic_text: str, agent_names: List[str]) -> Dict[str, Any]:
    parsed = extract_json_object(raw_critic_text)
    if parsed and ("agreements" in parsed or "disagreements" in parsed):
        return {
            "verified_by_critic": True,
            "consensus_level": parsed.get("consensus_level", "medium"),
            "evidence_status": parsed.get("evidence_status", "mixed"),
            "agreements": parsed.get("agreements", [])[:8],
            "disagreements": parsed.get("disagreements", [])[:8],
            "unsupported_claims": parsed.get("unsupported_claims", [])[:8],
            "missing_evidence": parsed.get("missing_evidence", [])[:8],
            "overall_assessment": parsed.get("overall_assessment", ""),
            "agent_reliability_notes": parsed.get("agent_reliability_notes", []),
            "note": "Self-reported model confidence is NOT treated as verified accuracy. Indicators reflect critic audit and evidence checks.",
        }
    return {
        "verified_by_critic": bool(raw_critic_text.strip()),
        "consensus_level": "medium",
        "evidence_status": "mixed",
        "agreements": [],
        "disagreements": [],
        "unsupported_claims": [],
        "missing_evidence": ["Critic returned unstructured prose; inspect the critic output directly for details."],
        "overall_assessment": raw_critic_text[:800],
        "agent_reliability_notes": [{"agent": name, "evidence_rating": "unverified", "note": "Review raw critic notes."} for name in agent_names],
        "note": "Self-reported model confidence is NOT treated as verified accuracy.",
    }
