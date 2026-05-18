import json
import logging
from typing import List, Dict, Any, Generator
from config import MODEL_LOCAL, MODEL_CLOUD, AGENT_TRACE_LOG, RETRIEVAL_TOP_K
from rag import retrieve, get_context_string
from llm import generate_json_response, generate_json_response_stream

# Setup Agent Trace Logging
logger = logging.getLogger("AgenticRAG")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.FileHandler(AGENT_TRACE_LOG, encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
    logger.addHandler(handler)

class AgentOrchestrator:
    def __init__(self, incident_text: str, demo_mode: bool = False):
        self.incident_text = incident_text
        self.demo_mode = demo_mode
        self.state = {
            "queries": [],
            "retrieved_context": "",
            "draft": {},
            "feedback": "",
            "iteration": 0,
            "max_iterations": 2,
            "trace": []
        }

    def add_trace(self, message: str) -> str:
        self.state["trace"].append(message)
        logger.info(message)
        print(f"[TRACE] {message}")
        return json.dumps({"type": "trace", "data": message}) + "\n"

    def plan(self) -> List[str]:
        """Decomposition Agent: Breaks incident into legal search queries."""
        self.add_trace(f"Agent: [Planner] | Task: Decomposing incident...")
        
        prompt = f"""
        You are a Legal Research Planner. Break down this military incident into 3-5 specific search queries 
        to find relevant sections in the Army Act and Rules.
        
        Incident: "{self.incident_text}"
        
        Output EXACTLY as a JSON list of strings.
        Example: ["Army Act Section 39 absence without leave", "Procedure for summary court martial", "punishment for disobedience"]
        """
        
        response = generate_json_response(prompt, demo_mode=self.demo_mode)
        if isinstance(response, list):
            self.state["queries"] = response
        else:
            # Fallback
            self.state["queries"] = [self.incident_text]
        
        self.add_trace(f"Search Queries Generated: {self.state['queries']}")
        return self.state["queries"]

    def retrieve_all(self):
        """Retriever: Fetches context for all generated queries."""
        self.add_trace(f"Agent: [Retriever] | Task: Executing multi-query retrieval...")
        all_results = []
        for q in self.state["queries"]:
            results = retrieve(q, top_k=RETRIEVAL_TOP_K)
            all_results.extend(results)
        
        # Deduplicate results based on chunk id
        seen_ids = set()
        unique_results = []
        for r in all_results:
            if r["id"] not in seen_ids:
                unique_results.append(r)
                seen_ids.add(r["id"])
        
        self.state["retrieved_context"] = get_context_string(unique_results[:20])
        self.add_trace(f"Retrieved {len(unique_results)} relevant legal chunks.")

    def synthesize(self) -> Generator[str, None, None]:
        """Synthesizer Agent: Generates the structured legal analysis."""
        self.add_trace(f"Agent: [Synthesizer] | Task: Drafting legal analysis...")
        
        prompt = f"""
        You are a Military Law Assistant. Analyze the incident and provide output structured EXACTLY 
        as the specified JSON format.
        
        Incident: "{self.incident_text}"
        Reference Context: "{self.state['retrieved_context']}"
        Feedback from previous iteration: "{self.state['feedback']}"
        
        Required JSON format:
        {{
          "decision": "READY FOR JAG REVIEW or DRAFT_REQUIRES_MORE_EVIDENCE",
          "missing_evidence_requirements": ["..."],
          "charges": [
            {{
              "section_number": "...",
              "section_name": "...",
              "confidence": 0.90,
              "description": "...",
              "elements": [
                {{
                  "matched_fact": "...",
                  "verbatim_act_text": "...",
                  "provenance": "[Source: ..., Page: ..., Chunk: ...]"
                }}
              ]
            }}
          ],
          "witnesses": [...],
          "board": {{...}},
          "sop": [...],
          "punishment": {{...}}
        }}
        """
        
        # We stream the synthesis because it's the main output
        for chunk in generate_json_response_stream(prompt, demo_mode=self.demo_mode):
            yield chunk

    def evaluate(self, draft_json: str) -> bool:
        """Evaluator Agent: Self-reflection on the generated draft."""
        self.add_trace(f"Agent: [Evaluator] | Task: Reviewing draft for accuracy...")
        
        prompt = f"""
        You are a Senior Legal Reviewer. Critique this Military Law Assistant draft against the provided context.
        Identify any:
        1. Hallucinated legal sections not in context.
        2. Missing evidence required for the charges.
        3. Incorrect mapping of facts to legal elements.
        
        Incident: "{self.incident_text}"
        Context: "{self.state['retrieved_context']}"
        Draft: "{draft_json}"
        
        Output EXACTLY as a JSON object:
        {{
          "status": "PASS" or "FAIL",
          "feedback": "Detailed feedback on what to improve or why it failed",
          "refined_queries": ["Optional: new search queries to fill gaps"]
        }}
        """
        
        eval_result = generate_json_response(prompt, demo_mode=self.demo_mode)
        self.state["feedback"] = eval_result.get("feedback", "")
        
        if eval_result.get("status") == "PASS":
            self.add_trace("Evaluation Passed: Draft is legally sound.")
            return True
        else:
            self.add_trace(f"Evaluation Failed: {self.state['feedback']}")
            if eval_result.get("refined_queries"):
                self.state["queries"] = eval_result["refined_queries"]
            return False

    def run(self) -> Generator[str, None, None]:
        """Main Orchestration Loop."""
        yield self.add_trace(f"Starting Agentic RAG Pipeline (Iteration {self.state['iteration'] + 1})")
        
        while self.state["iteration"] <= self.state["max_iterations"]:
            self.state["iteration"] += 1
            
            # Step 1: Plan
            if not self.state["queries"] or self.state["feedback"]:
                yield self.add_trace("Identifying legal search requirements...")
                self.plan()
                yield self.add_trace(f"Search Strategy: {', '.join(self.state['queries'])}")
            
            # Step 2: Retrieve
            yield self.add_trace("Querying military law database...")
            self.retrieve_all()
            
            # Step 3: Synthesize
            yield self.add_trace("Drafting structured legal analysis...")
            yield json.dumps({"type": "clear"}) + "\n"
            full_draft = ""
            for chunk in self.synthesize():
                full_draft += chunk
                yield json.dumps({"type": "token", "data": chunk}) + "\n"
            
            # Step 4: Evaluate
            yield self.add_trace("Self-Correction: Reviewing draft for accuracy...")
            if self.evaluate(full_draft):
                yield self.add_trace("Draft verified. Finalizing response.")
                break
            else:
                if self.state["iteration"] > self.state["max_iterations"]:
                    yield self.add_trace("Max iterations reached. Outputting best effort.")
                    break
                yield self.add_trace(f"Refining based on feedback: {self.state['feedback'][:100]}...")
                yield self.add_trace(f"Restarting loop (Attempt {self.state['iteration'] + 1})")
        
        yield self.add_trace("Agentic analysis pipeline complete.")
