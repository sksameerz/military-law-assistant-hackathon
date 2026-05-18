# Technical Documentation: Military Law AI Assistant V3

## 1. Project Overview
The **Military Law AI Assistant V3** is a specialized Decision Support System designed for secure, air-gapped military environments. It leverages Retrieval-Augmented Generation (RAG) and Large Language Models (LLMs) to analyze legal incidents, frame charges based on the Army Act/Rules, and suggest procedural steps for legal reviews.

---

## 2. System Architecture
The application follows a modern **Decoupled Client-Server Architecture** optimized for local execution without internet dependency.

### 2.1 Technology Stack
- **Frontend**: React 18+ (Vite), Vanilla CSS (Custom Dark Mode UI).
- **Backend**: FastAPI (Python 3.10+).
- **LLM Engine**: Ollama (Running Gemma 3-12B locally).
- **Embedding Engine**: Sentence-Transformers (SBERT - `all-MiniLM-L6-v2`).
- **PDF Processing**: PyMuPDF (fitz) for document parsing and snapshot rendering.
- **Persistence**: Local Filesystem (JSON, NumPy for vector indexing).

### 2.2 Component Diagram
```mermaid
graph TD
    User((User)) <--> Frontend[React Frontend]
    Frontend <--> Backend[FastAPI Backend]
    
    subgraph "Backend Orchestration"
        Backend --> RAG[RAG Logic /rag.py]
        Backend --> LLM[LLM Logic /llm.py]
        RAG <--> VectorStore[(Local Vector Store - .npy/.json)]
    end
    
    subgraph "External/Local Services"
        LLM <--> Ollama[Ollama - Local LLM Engine]
        Backend <--> PDF_Docs[Legal Manuals - .pdf]
    end
```

---

## 3. Core Features & Implementation

### 3.1 Incident Analysis & Charge Framing
- **Input**: User pastes a raw incident report.
- **Logic**: The backend retrieves relevant legal clauses and feeds them into the LLM with a highly structured prompt.
- **Implementation**: `main.py` -> `/api/v1/analyze` endpoint.

### 3.2 Live Streaming UI
- **Logic**: To provide a responsive "Thinking" experience, LLM tokens are streamed directly to the UI as they are generated.
- **Implementation**: Uses `StreamingResponse` in FastAPI and `fetch` with `ReadableStream` in React.

### 3.3 High-Fidelity Provenance (Source Linking)
- **Feature**: Every charge and procedural step is linked back to the exact source document, page, and chunk.
- **Technical Detail**: The LLM is instructed to include provenance tags in its JSON output. The frontend parses these and allows clicking to view a **Live PDF Snapshot** (rendered via fitz).

### 3.4 Interactive Chat Support
- **Feature**: Follow-up questions about the specific case.
- **Logic**: Context-aware retrieval (Retrieves information specific to the current incident and query).

---

## 4. RAG Implementation (Retrieval-Augmented Generation)

The RAG pipeline is the "brain" of the application, ensuring that the AI provides legally grounded facts rather than hallucinations.

### 4.1 Ingestion Phase (`rag.py`)
1. **Parsing**: `fitz` extracts text from legal PDFs.
2. **Chunking**: Text is split into ~300-word segments with 50-word overlaps to maintain context.
3. **Embedding**: Each chunk is converted into a 384-dimensional vector using `SentenceTransformer`.
4. **Indexing**: Vectors are saved as a NumPy array (`.npy`) and metadata as a JSON file.

### 4.2 Retrieval Phase (`rag.py`)
1. **Query Embedding**: The user's incident or query is embedded into a vector.
2. **Semantic Search**: Fast cosine similarity search is performed against the local vector index using Dot Product (Matrix Multiplication).
3. **Augmentation**: The top `K` most relevant chunks are retrieved and prefixed to the LLM prompt as "Reference Context".

---

## 5. Agentic Features & Reasoning
While the current version does not use a decentralized "Multi-Agent" framework (like LangGraph or AutoGen), it utilizes **Structured Reasoning & Task Decomposition**:

1. **Structured Output Control**: The LLM is forced to output a complex JSON schema. This acts as a single "Brain" agent performing multiple sub-tasks:
    - **Legal Analyst**: Identifying charge sections.
    - **Procedure Expert**: Generating SOP checklists.
    - **Strategy Planner**: Formulating witness questioning strategies.
    - **JAG Validator**: Evaluating sufficiency for evidence.
2. **Deterministic Post-Processing**: The backend validates the JSON sanity before sending it to the frontend, ensuring the "Agentic" output meets legal standards.

---

## 6. Security & Audit Logging
The application is designed for **Air-Gapped Compliance**:
- **Zero External API Calls**: All embeddings and generations happen on the host machine.
- **Audit Logging**: `main.py` implements a `RotatingFileHandler` that stores user activities in `app_audit.log`. It is restricted to **100MB** with cyclic rewrites to prevent storage exhaustion on secure machines.

---

## 7. Code Map (Key Functions)

| Feature | Phase | File | Function |
| :--- | :--- | :--- | :--- |
| **PDF Ingestion** | Backend | `rag.py` | `ingest_pdfs()` |
| **Search/Retrieve** | Backend | `rag.py` | `retrieve()` |
| **LLM Streaming** | Backend | `llm.py` | `generate_json_response_stream()` |
| **API Entrypoint** | Backend | `main.py` | `analyze_incident()` |
| **Audit Logging** | Backend | `main.py` | `logger.info()` |
| **UI State** | Frontend | `App.jsx` | `handleAnalyze()` |
| **PDF Export** | Frontend | `App.jsx` | `handleExport()` |
| **CSS Layout** | Styling | `index.css` | `.app-container` |

---

## 8. Export Capabilities
The application includes a specialized **PDF Exporter**. To ensure maximum reliability in air-gapped environments, it uses a **Hybrid Local Generation** approach:
- A hidden, simplified HTML template is rendered with the analysis data.
- `html2pdf.js` captures this clean, professional document.
- The result is sent back to the backend to be persisted in the `/export` folder.
