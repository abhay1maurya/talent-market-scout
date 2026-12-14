
from langgraph.types import Command

from graph.workflow import build_graph


app = build_graph()


# --------------------------------
# TEST 1: Ambiguous hiring request
# --------------------------------

config = {
    "configurable": {
        "thread_id": "joveo-ambiguous-001"
    }
}

initial_state = {
    "role": "Engineer",
    "location": "Texas",
    "currency": "USD",
}

print("\nTEST 1: AMBIGUOUS REQUEST")

result = app.invoke(
    initial_state,
    config=config
)

# Check whether the graph paused
interrupts = result.get("__interrupt__", [])

if interrupts:

    print("\nAGENT PAUSED FOR CLARIFICATION")

    for item in interrupts:
        print(item.value)

    # Simulate the user's response
    answers = {
        "role": "Software Engineer",
        "location": "Austin, Texas",
        "seniority": "Mid-level",
        "work_mode": "On-site",
        "currency": "USD",
    }

    print("\nRESUMING GRAPH...")

    result = app.invoke(
        Command(resume=answers),
        config=config
    )

print("\nFINAL STATE:")
print(result)


# --------------------------------
# TEST 2: Clear hiring request
# --------------------------------

print("\n\nTEST 2: CLEAR REQUEST")

clear_config = {
    "configurable": {
        "thread_id": "joveo-clear-001"
    }
}

clear_state = {
    "role": "Data Analyst",
    "location": "Bangalore",
    "seniority": "Entry-level",
    "currency": "INR",
}

clear_result = app.invoke(
    clear_state,
    config=clear_config
)

print("\nCLEAR REQUEST RESULT:")
print(clear_result)

print("\nALL TESTS COMPLETED")
