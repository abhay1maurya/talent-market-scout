
import os
import json

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from tools.adzuna import search_jobs

load_dotenv()

llm = ChatGoogleGenerativeAI(
    model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
)

# Bind the Adzuna tool to Gemini.
llm_with_tools = llm.bind_tools([search_jobs])

messages = [
    (
        "system",
        "You are a talent market research assistant. "
        "Use the search_jobs tool to retrieve real job postings. "
        "Do not invent job market data."
    ),
    (
        "human",
        "Research the Data Analyst hiring market in Bangalore, India. "
        "Search for postings published in the last 30 days. "
        "Retrieve up to 10 postings."
    ),
]

print("ASKING GEMINI TO SELECT A TOOL...\n")

response = llm_with_tools.invoke(messages)

if not response.tool_calls:
    print("ERROR: Gemini did not select a tool.")
    print("Model response:", response.content)
    raise SystemExit(1)

for call in response.tool_calls:
    print("Selected tool:", call["name"])
    print("Generated arguments:", call["args"])

    if call["name"] != "search_jobs":
        raise RuntimeError(f"Unexpected tool: {call['name']}")

    print("\nEXECUTING SELECTED TOOL...\n")

    result = search_jobs.invoke(call["args"])
    data = json.loads(result)

    if data.get("error"):
        print("API ERROR:", data["error"])
    else:
        print("Source:", data["source"])
        print("Total matching jobs:", data["total_matches"])
        print("Retrieved jobs:", data["retrieved_count"])

print("\nGEMINI TOOL-CALL TEST COMPLETED")
