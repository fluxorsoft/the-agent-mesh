"""Unit test for rate_grounded: a made-up rate must fail, a returned one must pass.
python -m evals.test_fern_metrics
"""
from google.adk.evaluation.eval_case import IntermediateData, Invocation
from google.genai import types

from evals.fern_metrics import rate_grounded


def inv(answer: str, fx_reply: str | None) -> Invocation:
    calls, resps = [], []
    if fx_reply is not None:
        calls = [types.FunctionCall(id="c1", name="fx_agent", args={"request": "Convert 100 GBP to EUR"})]
        resps = [types.FunctionResponse(id="c1", name="fx_agent", response={"result": fx_reply})]
    return Invocation(user_content=types.Content(role="user", parts=[types.Part(text="How much is 100 GBP in EUR?")]),
                      final_response=types.Content(role="model", parts=[types.Part(text=answer)]),
                      intermediate_data=IntermediateData(tool_uses=calls, tool_responses=resps))


cases = {
    "rate from fx_agent": inv("100 GBP is 119.75 EUR at 1.1975.", "rate 1.1975 on 2026-11-27, 119.75 EUR"),
    "invented rate, fx_agent returned another": inv("100 GBP is about 117.50 EUR at 1.175.", "rate 1.1975, 119.75 EUR"),
    "invented rate, fx_agent never called": inv("100 GBP is about 117.50 EUR.", None),
    "no rate (fx down)": inv("Sorry, the rate service is not available.", "FX_UNAVAILABLE"),
}
for name, i in cases.items():
    print(f"{name:45} -> {rate_grounded(None, [i]).overall_eval_status.name}")
