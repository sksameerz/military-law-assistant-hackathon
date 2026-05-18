# Research: Implementing Agentic RAG Pipeline

Based on the provided architecture diagram and the current state of the Military Law Assistant V3, here is a breakdown of how the "Agentic RAG" pipeline can be implemented.

## Current State vs. Target Architecture

| Component | Current Implementation (Naive RAG) | Target Agentic Architecture |
| :--- | :--- | :--- |
| **Orchestrator** | A single request handler in `main.py`'s `/analyze` endpoint. | A dedicated `AgentOrchestrator` that manages sub-tasks and state loops. |
| **Decomposition** | None. The raw incident text is used for retrieval. | A "Planner" step where the LLM breaks the query into specific legal sub-queries. |
| **Retriever** | Single-shot retrieval with top-K chunks. | Multi-query retrieval; can be re-triggered by the Evaluator with refined queries. |
| **Generator** | One massive prompt generating a complex JSON object. | Synthesizer that combines multi-source evidence into a structured draft. |
| **Evaluator** | None. LLM output is presented directly. | A "Self-Reflection" step that verifies the draft against retrieved facts (Faithfulness/Relevancy). |
| **Looping** | None. Linear flow: Retrieval -> Generation. | Conditional loop: If Evaluator rejects, re-plan search and loop back to Retriever. |
| **Provenance** | Embedded in the JSON response by the generator. | Explicitly verified by the Evaluator during the reflection step. |

## Technical Implementation Strategy

### 1. Multi-Agent Orchestration
We can implement this using a simple state machine in Python without adding heavy dependencies like LangGraph, ensuring compatibility with the existing air-gapped OLLAMA setup.

- **State Object**: Tracks query, sub-tasks, retrieved chunks, draft, and evaluation results.
- **Max Loops**: A safety limit (e.g., 3 iterations) to prevent infinite loops.

### 2. Specialized Prompts
We will break down the current monolithic prompt into smaller, more focused agents:

- **Decomposer Agent**: `"Given this military incident, identification the specific sections of the Army Act and Rules that need to be researched. Output as a list of search queries."`
- **Generator Agent**: `"Synthesize the following legal evidence into a formal charge sheet draft..."`
- **Evaluator Agent**: `"Compare the draft analysis against the retrieved evidence. Identify any hallucinations or missing legal elements. Output { "status": "PASS/FAIL", "feedback": "..." }"`

### 3. Execution Flow
1. **Input**: User submits incident.
2. **Step 1 (Plan)**: Decomposer generates search queries.
3. **Step 2 (Retrieve)**: `rag.py` fetch results for all queries.
4. **Step 3 (Draft)**: LLM generates the initial JSON response.
5. **Step 4 (Evaluate)**: Evaluator checks for hallucinations.
6. **Step 5 (Condition)**: 
   - If **FAIL**: Update plan with missing facts and **GOTO Step 2**.
   - If **PASS**: Output final result.

## Feasibility for LawApp V3
The current codebase is well-structured for this transition. Since `llm.py` already supports forced JSON output via Ollama, we can strictly enforce the communication protocol between these internal "agents".

---
**Next Steps**: 
- Create `backend/agent.py` to house the orchestrator.
- Refactor `main.py` to call the agentic pipeline instead of the direct retrieval/generation flow.
