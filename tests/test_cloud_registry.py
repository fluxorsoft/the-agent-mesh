"""The registry card fix (chapter 21): the placeholder address becomes the engine's real /a2a endpoint."""
import json

from mesh_common import cloud_registry as cr

ENTRY = {
    "name": "projects/p/locations/europe-west1/agents/x",
    "attributes": {"agentregistry.googleapis.com/system/RuntimeReference": {
        "uri": "//aiplatform.googleapis.com/projects/p/locations/europe-west1/reasoningEngines/123456789"}},
    "card": {"type": "A2A_AGENT_CARD", "content": json.dumps({
        "name": "fx_agent", "supportedInterfaces": [{"url": "http://localhost:9999/", "protocolBinding": "HTTP+JSON"}]})},
}


def test_real_url():
    assert cr.real_a2a_url(ENTRY) == ("https://europe-west1-aiplatform.googleapis.com/v1beta1/"
                                      "projects/p/locations/europe-west1/reasoningEngines/123456789/a2a")


def test_fixed_card():
    card = cr.fixed_card(ENTRY)
    assert card["supportedInterfaces"][0]["url"].endswith("/reasoningEngines/123456789/a2a")
    assert "localhost" not in json.dumps(card)


def test_newest_wins():
    rows = [{"displayName": "fx_agent", "createTime": "2026-01-01"}, {"displayName": "fx_agent", "createTime": "2026-11-29"},
            {"displayName": "Workspace Agent", "createTime": "2026-12-01"}]
    assert cr._newest(rows, "fx_agent")["createTime"] == "2026-11-29"
