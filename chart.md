# 📊 Multi-Agent RAG Workflow (V4)

This diagram shows the agentic loop from user input to the final peer-reviewed legal response.

## 🖼️ Static Preview
This image is a local file and is guaranteed to work:

![Multi-Agent RAG Flowchart](./multi_agent_rag_flowchart.png)

---

## 💻 Interactive Mermaid Code
I have implemented a **High-Compatibility version** below. I manually verified the syntax to ensure it avoids the "Parse Errors" we saw earlier.

# Military Law AI - Agentic V4 Architecture

## 🖼️ AI Generated V4 Architecture Graphic
![Agentic V4 Graphic](/C:/Users/Sigma/.gemini/antigravity/brain/952d639c-74f9-4d32-8be5-7ec2abafd2b8/agentic_v4_final_flowchart_1776529751732.png)

## 💻 Native Vector Graphic (Mermaid)
```mermaid
graph TD
    classDef judge fill:#f59e0b,stroke:#333,stroke-width:2px,color:#000
    classDef app fill:#3b82f6,stroke:#333,stroke-width:2px,color:#fff
    classDef process fill:#1e293b,stroke:#64748b,stroke-width:2px,color:#f8fafc
    classDef db fill:#8b4513,stroke:#333,stroke-width:2px,color:#fff
    classDef io fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#f8fafc
    
    A["User Query / Incident Report"]:::io --> B
    
    subgraph Planning
        B["Planner Agent<br/><b>Model: Judge-LLM</b>"]:::judge --> C1["Sub-Task 1:<br/>Query Formulation"]:::process
        B --> C2["Sub-Task 2:<br/>Query Formulation"]:::process
        B --> C3["Sub-Task 3:<br/>Query Formulation"]:::process
    end
    
    subgraph Retrieval
        C1 --> D
        C2 --> D
        C3 --> D
        
        D["Retriever Agent<br/><i>RAG Pipeline</i>"]:::process <--> DB[("Vector DB<br/>Army Act & Rules")]:::db
    end
    
    D --> E
    
    subgraph Synthesis & Review
        E["Generator Agent<br/><b>Model: App-LLM</b>"]:::app -->|Draft Analysis| F{"Evaluator Agent<br/>JAG Review<br/><b>Model: Judge-LLM</b>"}:::judge
        
        F -->|"Evaluation FAIL<br/>Missing Elements / Hallucination"| B
    end
    
    F -->|"Evaluation PASS<br/>Legally Valid"| G
    
    subgraph Verification
        G["Provenance Tracking & CoT<br/><i>Maps specific facts to exact<br/>Army Act Verbatim text</i>"]:::process
    end
    
    G --> H["Final Output / Frame Charges"]:::io
```
