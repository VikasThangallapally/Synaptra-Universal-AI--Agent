from app.agents.orchestrator.routing import determine_intent


def test_general_routing():
    assert determine_intent("Explain Python decorators", "auto", None) == "general"


def test_document_routing():
    assert determine_intent("Summarize it", "document", None) == "document"


def test_calculation_routing():
    assert determine_intent("Calculate 10 + 5", "auto", None) == "calculation"


def test_current_information_routes_to_web_search():
    assert determine_intent("What is the latest update?", "auto", None) == "web_search"
