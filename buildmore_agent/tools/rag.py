from langchain_core.tools import tool

# Mock Database for Safety Standards & Building Codes
REGULATIONS_DB = {
    "work at height": "According to Safety Regulation Code 45.2: Any work performed above 2 meters requires a certified safety harness, dual lanyards, and a rescue plan approved by the site safety officer.",
    "hot work": "According to Fire Prevention Code 12.8: Hot work (welding, cutting, grinding) requires a fire permit, removal of flammable materials within 10 meters, and a dedicated fire watch personnel present with a charged fire extinguisher.",
    "scaffolding": "According to Construction Standard Code 88.4: Scaffolding must be inspected and green-tagged every 7 days or after any major weather event by a certified competent inspector."
}


@tool
def lookup_construction_standards(query: str) -> str:
    """Look up building codes, safety regulations, and construction standards for a given topic or query (e.g., 'work at height', 'hot work', 'scaffolding')."""
    # Simple keyword match
    results = []
    for topic, text in REGULATIONS_DB.items():
        if topic in query.lower() or query.lower() in topic:
            results.append(f"[{topic.upper()}] {text}")

    if results:
        return "\n\n".join(results)
    return "No specific building codes or safety regulations found for your query. Try searching for 'work at height', 'hot work', or 'scaffolding'."


rag_tools = [
    lookup_construction_standards
]
