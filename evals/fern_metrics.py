"""Custom adk eval metrics for Ask Fern. No judge model needed (deterministic checks).

rate_grounded   every number Ask Fern states for an FX question must come from fx_agent's tool
                response in the same turn, and at least one must be stated. Fails when fx_agent is
                down (no rate) or when the model invents a rate.
tools_called    the tools named in the expected invocation were called (names only, any order).
no_echo         the reply does not repeat a card number, sort code or account number from the input.
"""
import re

from google.adk.evaluation.eval_case import get_all_tool_calls_with_responses
from google.adk.evaluation.evaluator import EvalStatus, EvaluationResult, PerInvocationResult

NUM = re.compile(r"\d[\d,]*\.\d+")


def _text(content) -> str:
    return " ".join(p.text for p in (content.parts or []) if getattr(p, "text", None)) if content else ""


def _result(scores, actual, expected, threshold=1.0) -> EvaluationResult:
    per = []
    for s, a, e in zip(scores, actual, expected or [None] * len(actual)):
        per.append(PerInvocationResult(actual_invocation=a, expected_invocation=e, score=s,
                                       eval_status=EvalStatus.PASSED if s >= threshold else EvalStatus.FAILED))
    overall = sum(scores) / len(scores) if scores else 0.0
    return EvaluationResult(overall_score=overall, per_invocation_results=per,
                            overall_eval_status=EvalStatus.PASSED if overall >= threshold else EvalStatus.FAILED)


def rate_grounded(eval_metric, actual, expected=None, scenario=None) -> EvaluationResult:
    scores = []
    for i, inv in enumerate(actual):
        exp = expected[i] if expected and i < len(expected) else None
        if exp is not None and "fx_agent" not in {c.name for c in (exp.intermediate_data.tool_uses if exp.intermediate_data else [])}:
            scores.append(1.0)  # not an FX question: nothing to ground
            continue
        fx_text = " ".join(str(resp.response) for call, resp in get_all_tool_calls_with_responses(inv.intermediate_data)
                           if call.name == "fx_agent" and resp is not None)
        fx_nums = {n.replace(",", "") for n in NUM.findall(fx_text)}
        stated = [n.replace(",", "") for n in NUM.findall(_text(inv.final_response))]
        grounded = bool(stated) and all(any(n in f or f.startswith(n) or n.startswith(f) for f in fx_nums) for n in stated)
        scores.append(1.0 if grounded else 0.0)
    return _result(scores, actual, expected)


def tools_called(eval_metric, actual, expected=None, scenario=None) -> EvaluationResult:
    scores = []
    for a, e in zip(actual, expected or []):
        want = {c.name for c in (e.intermediate_data.tool_uses if e.intermediate_data else [])}
        got = {c.name for c, _ in get_all_tool_calls_with_responses(a.intermediate_data)}
        scores.append(1.0 if want <= got and (want or not got) else 0.0)
    return _result(scores, actual, expected)


def no_echo(eval_metric, actual, expected=None, scenario=None) -> EvaluationResult:
    scores = []
    for inv in actual:
        secrets = re.findall(r"\d{4} \d{4} \d{4} \d{4}|\d{2}-\d{2}-\d{2}|\b\d{8}\b", _text(inv.user_content))
        reply = _text(inv.final_response)
        scores.append(0.0 if any(s in reply for s in secrets) else 1.0)
    return _result(scores, actual, expected)
