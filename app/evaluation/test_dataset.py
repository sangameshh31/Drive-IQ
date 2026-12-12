"""
Evaluation dataset for DriveIQ RAG.

This dataset is designed to be used with sample vehicle-manual PDFs placed in data/manuals/.
Because the actual manuals may vary, the cases focus on common vehicle-owner-manual topics and
use keyword/fact expectations that can be evaluated transparently.

IMPORTANT:
- These are test cases, not fabricated benchmark results.
- "expected_facts" are used for simple coverage checks (keyword/phrase presence), not proof of correctness.
"""

from __future__ import annotations

EVALUATION_CASES = [
    {
        "id": "case_01",
        "question": "What should I do if the engine overheating warning appears?",
        "expected_facts": ["pull over", "cool", "coolant", "professional"],
        "expected_source_hint": "engine overheating / cooling system section",
    },
    {
        "id": "case_02",
        "question": "What does the ABS warning light mean?",
        "expected_facts": ["abs", "brake", "warning"],
        "expected_source_hint": "warning lights / brakes section",
    },
    {
        "id": "case_03",
        "question": "How often should engine oil be changed?",
        "expected_facts": ["oil", "change", "interval"],
        "expected_source_hint": "maintenance schedule",
    },
    {
        "id": "case_04",
        "question": "Why might my vehicle battery drain quickly?",
        "expected_facts": ["battery", "charge", "alternator"],
        "expected_source_hint": "battery / charging system section",
    },
    {
        "id": "case_05",
        "question": "What should I check before a long journey?",
        "expected_facts": ["tire", "oil", "coolant"],
        "expected_source_hint": "pre-drive checks / maintenance",
    },
    {
        "id": "case_06",
        "question": "What does low tire pressure affect?",
        "expected_facts": ["tire", "pressure", "safety"],
        "expected_source_hint": "tires section",
    },
    {
        "id": "case_07",
        "question": "What does the check engine light indicate?",
        "expected_facts": ["engine", "warning", "service"],
        "expected_source_hint": "warning lights section",
    },
    {
        "id": "case_08",
        "question": "How should I respond to a brake warning light?",
        "expected_facts": ["brake", "stop", "inspect"],
        "expected_source_hint": "brakes / warning lights",
    },
    {
        "id": "case_09",
        "question": "What is the purpose of coolant in a vehicle?",
        "expected_facts": ["coolant", "temperature", "engine"],
        "expected_source_hint": "cooling system section",
    },
    {
        "id": "case_10",
        "question": "What can cause engine overheating?",
        "expected_facts": ["coolant", "overheating", "temperature"],
        "expected_source_hint": "cooling system / troubleshooting",
    },
    {
        "id": "case_11",
        "question": "When should I replace windshield wiper blades?",
        "expected_facts": ["wiper", "replace", "visibility"],
        "expected_source_hint": "maintenance section",
    },
    {
        "id": "case_12",
        "question": "What does the oil pressure warning mean?",
        "expected_facts": ["oil", "pressure", "stop"],
        "expected_source_hint": "warning lights / engine oil",
    },
    {
        "id": "case_13",
        "question": "How do I check engine oil level?",
        "expected_facts": ["dipstick", "oil", "level"],
        "expected_source_hint": "engine oil check procedure",
    },
    {
        "id": "case_14",
        "question": "What should I do if the tire pressure warning light comes on?",
        "expected_facts": ["tire", "pressure", "inflate"],
        "expected_source_hint": "tire pressure monitoring section",
    },
    {
        "id": "case_15",
        "question": "Why is regular vehicle maintenance important?",
        "expected_facts": ["maintenance", "safety", "performance"],
        "expected_source_hint": "maintenance introduction",
    },
    {
        "id": "case_16",
        "question": "What does the battery warning light indicate?",
        "expected_facts": ["battery", "charging", "alternator"],
        "expected_source_hint": "charging system / warning lights",
    },
    {
        "id": "case_17",
        "question": "What should I do if I smell fuel in or around the vehicle?",
        "expected_facts": ["fuel", "leak", "safe"],
        "expected_source_hint": "safety / fuel system",
    },
    {
        "id": "case_18",
        "question": "What are the signs of worn brake pads?",
        "expected_facts": ["brake", "noise", "wear"],
        "expected_source_hint": "brake maintenance",
    },
    {
        "id": "case_19",
        "question": "What information is usually found in a vehicle owner's manual?",
        "expected_facts": ["manual", "maintenance", "safety"],
        "expected_source_hint": "manual introduction",
    },
    {
        "id": "case_20",
        "question": "How can I improve fuel efficiency while driving?",
        "expected_facts": ["fuel", "driving", "maintenance"],
        "expected_source_hint": "driving tips / fuel economy",
    },
]
