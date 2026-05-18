"""
Agentic RAG Pipeline using LangGraph (FOR LEARNING PURPOSES)
This file demonstrates how the same 'Plan -> Retrieve -> Synthesize -> Evaluate' 
loop would looks using the LangGraph framework.
"""

import json
from typing import TypedDict, List, Dict, Annotated, Sequence
from langgraph.graph import StateGraph, END
from config import MODEL_LOCAL, MODEL_CLOUD, RETRIEVAL_TOP_K
from rag import retrieve, get_context_string
from llm import generate_json_response

# 1. Define the State
class AgentState(TypedDict):
    incident: str
    evidence_observation: str  # Added for multimodal evidence
    queries: List[str]
    context: str
    draft: Dict
    feedback: str
    iteration: int
    passed: bool
    demo_mode: bool  # Added to switch model scale

# 2. Define the Nodes (The Agents)

def planner_node(state: AgentState):
    print("--- PLANNING ---")
    prompt = f"""
    You are a Legal Research Planner. Break down this military incident into 3-5 specific search queries 
    to find relevant sections in the Army Act and Rules.
    
    Incident: "{state['incident']}"
    
    Output EXACTLY as a JSON list of strings. Do not include introductory text.
    Example: ["Army Act Section 39 absence without leave", "Procedure for summary court martial"]
    """
    # Higher reasoning for planning in demo mode
    raw_queries = generate_json_response(prompt, demo_mode=state["demo_mode"])
    
    # Safety: Ensure we have a list of strings
    if isinstance(raw_queries, dict):
        # Look for common keys if LLM wrapped the list
        for key in ["queries", "search_queries", "tasks"]:
            if key in raw_queries and isinstance(raw_queries[key], list):
                queries = raw_queries[key]
                break
        else:
            # Fallback: use keys as queries if no list found
            queries = [str(v) for v in raw_queries.values() if isinstance(v, str)]
    else:
        queries = raw_queries if isinstance(raw_queries, list) else [str(raw_queries)]
        
    return {"queries": queries, "iteration": state["iteration"] + 1}

def retriever_node(state: AgentState):
    print("--- RETRIEVING ---")
    all_results = []
    
    for q in state["queries"]:
        results = retrieve(q, top_k=RETRIEVAL_TOP_K)
        all_results.extend(results)
        
    # Deduplicate results based on chunk id to maximize context window value
    seen_ids = set()
    unique_results = []
    for r in all_results:
        if r["id"] not in seen_ids:
            unique_results.append(r)
            seen_ids.add(r["id"])
            
    # Take top 20 unique chunks overall
    final_context = get_context_string(unique_results[:20])
    return {"context": final_context}

def generator_node(state: AgentState):
    print("--- GENERATING ---")
    prompt = f"""
    You are a Senior Military Legal Expert. Analyze the incident with MAXIMUM RAG-based rigor.
    For every charge, you must explain exactly how the incident facts satisfy the legal elements.
    For witnesses, provide a tactical questioning strategy.
    For SOP, provide a step-by-step procedural roadmap.
    
    Incident: "{state['incident']}"
    Physical Evidence: "{state.get('evidence_observation', 'None')}"
    Reference Context: "{state['context']}"
    
    Required JSON format:
    {{
      "overall_coverage": 0.95,
      "decision": "READY FOR JAG REVIEW",
      "legal_deduction": "A 2-3 paragraph deep dive into the legal nexus between the facts and the cited Manuals.",
      "missing_evidence_requirements": ["Detail 1", "Detail 2"],
      "charges": [
        {{
          "section_number": "Section X",
          "section_name": "Name",
          "confidence": 0.98,
          "description": "Hyper-detailed breakdown of the offence.",
          "elements": [
            {{
              "matched_fact": "Specific fact from incident",
              "verbatim_act_text": "Exact text from Army Act",
              "provenance": "Source Link"
            }}
          ]
        }}
      ],
      "witnesses": [
        {{
          "role": "Role", 
          "description": "Comprehensive justification for this witness.",
          "questions": ["Probing Question 1", "Probing Question 2", "Probing Question 3"]
        }}
      ],
      "board": {{"presiding_officer": "Rank/Role", "members": "Composition", "provenance": "Manual Rule Ref"}},
      "sop": [
        {{
          "step": "Detailed Action Step",
          "provenance": "Rule/Section Ref"
        }}
      ],
      "punishment": {{
        "offence_breakdown": ["Penalty detail 1", "Penalty detail 2", "Aggravating factors"], 
        "overall_recommendation": "Final recommendation as per Army Act Table of Punishments",
        "provenance": "Manual Ref"
      }}
    }}
    """
    # Use 31B Cloud/Local for generation
    draft = generate_json_response(prompt, demo_mode=state["demo_mode"])
    
    # Ensure mandatory frontend fields are present
    if isinstance(draft, dict):
        if "decision" not in draft:
            draft["decision"] = "READY FOR JAG REVIEW" if draft.get("charges") else "DRAFT_REQUIRES_MORE_EVIDENCE"
        if "overall_coverage" not in draft:
            # Simple heuristic: average of charge confidences
            charges = draft.get("charges", [])
            if charges:
                draft["overall_coverage"] = sum(c.get("confidence", 0.8) for c in charges) / len(charges)
            else:
                draft["overall_coverage"] = 0.5
    
    return {"draft": draft}

def evaluator_node(state: AgentState):
    print("--- EVALUATING ---")
    prompt = f"""
    You are a Senior Legal Reviewer. Critique this Military Law Assistant draft against the provided context.
    Identify any:
    1. Hallucinated legal sections not in context.
    2. Missing evidence required for the charges.
    
    Incident: "{state['incident']}"
    Context: "{state['context']}"
    Draft: "{state['draft']}"
    
    Output EXACTLY as a JSON object:
    {{
      "status": "PASS" or "FAIL",
      "feedback": "Detailed feedback on what to improve or why it failed"
    }}
    """
    # Senior Reviewer uses 31B
    result = generate_json_response(prompt, demo_mode=state["demo_mode"])
    
    passed = result.get("status") == "PASS"
    return {"passed": passed, "feedback": result.get("feedback", "")}

# 3. Define the Routing Logic (Conditional Edges)
def should_continue(state: AgentState):
    if state["passed"]:
        return "end"
    if state["iteration"] >= 3:
        return "end"
    return "continue"

# 4. Build the Graph
workflow = StateGraph(AgentState)

# Add Nodes
workflow.add_node("planner", planner_node)
workflow.add_node("retriever", retriever_node)
workflow.add_node("generator", generator_node)
workflow.add_node("evaluator", evaluator_node)

# Set Entry Point
workflow.set_entry_point("planner")

# Add Edges
workflow.add_edge("planner", "retriever")
workflow.add_edge("retriever", "generator")
workflow.add_edge("generator", "evaluator")

# Add Conditional Edges
workflow.add_conditional_edges(
    "evaluator",
    should_continue,
    {
        "continue": "planner", # Loop back to planning if failed
        "end": END
    }
)

# Compile
app = workflow.compile()

# 5. The Orchestrator Wrapper
# This mimics the AgentOrchestrator interface so main.py can swap them easily.
class LangGraphOrchestrator:
    def __init__(self, incident_text: str, evidence_observation: str = None, demo_mode: bool = False):
        self.incident_text = incident_text
        self.evidence_observation = evidence_observation
        self.demo_mode = demo_mode
        
    def run(self):
        """Generator that streams trace messages and final draft components."""
        initial_state = {
            "incident": self.incident_text,
            "evidence_observation": self.evidence_observation or "",
            "queries": [],
            "context": "",
            "draft": {},
            "feedback": "",
            "iteration": 0,
            "passed": False,
            "demo_mode": self.demo_mode
        }
        
        yield json.dumps({"type": "trace", "data": "🚀 Initializing LangGraph Agentic Pipeline..."}) + "\n"
        
        # Use sync stream
        for event in app.stream(initial_state):
            for node_name, state_update in event.items():
                trace_msg = f"📍 Agent [{node_name.upper()}] completed task."
                
                # Add domain-specific context to the trace
                if node_name == "planner":
                    queries = state_update.get("queries", [])
                    trace_msg = f"📍 [Judge-LLM] Strategy formulated. Queries: {', '.join(queries[:3])}..."
                elif node_name == "retriever":
                    trace_msg = "📍 [System] RAG Context retrieval complete. Database chunks indexed."
                elif node_name == "generator":
                    trace_msg = "📍 [App-LLM] Synthesizing legal analysis and framing charges..."
                elif node_name == "evaluator":
                    result = "✅ PASS" if state_update.get('passed') else "❌ FAIL"
                    trace_msg = f"📍 [Judge-LLM] Review complete: {result}. Feedback: {state_update.get('feedback', '')[:50]}..."
                
                # Log to file as well
                import logging
                logger = logging.getLogger("AgenticRAG")
                logger.info(trace_msg)
                
                yield json.dumps({"type": "trace", "data": trace_msg}) + "\n"
                
                # If we just finished generation, we yield the draft to the 'token' stream
                # Note: LangGraph node 83 holds the 'draft' dictionary
                if node_name == "generator" and "draft" in state_update:
                    yield json.dumps({"type": "clear"}) + "\n"
                    draft_json = json.dumps(state_update["draft"], indent=2)
                    # We send the draft as one big 'token' for the UI to display
                    yield json.dumps({"type": "token", "data": draft_json}) + "\n"

        yield json.dumps({"type": "trace", "data": "Agentic analysis pipeline complete."}) + "\n"

if __name__ == "__main__":
    # Test run
    orch = LangGraphOrchestrator("Soldier absent for 2 days.")
    for chunk in orch.run():
        print(chunk)
