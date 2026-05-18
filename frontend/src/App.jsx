import { useState, useRef, useEffect } from 'react'

function App() {
  const [incident, setIncident] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);

  const [chatQ, setChatQ] = useState("");
  const [chatLog, setChatLog] = useState([]);
  const [chatLoading, setChatLoading] = useState(false);

  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analyzeStreamText, setAnalyzeStreamText] = useState("");
  const [agentTrace, setAgentTrace] = useState([]);
  const [showTrace, setShowTrace] = useState(true);
  const [activeAgent, setActiveAgent] = useState(null); // 'planner', 'researcher', 'drafter', 'evaluator'
  const [agentMode, setAgentMode] = useState("langgraph"); // 'standard' or 'langgraph'

  const [expandedCoverage, setExpandedCoverage] = useState(false);
  const [expandedElements, setExpandedElements] = useState({});
  const [snapshotUrl, setSnapshotUrl] = useState(null);
  const [demoMode, setDemoMode] = useState(false); // Toggle for Cloud/Demo
  const [evidenceFile, setEvidenceFile] = useState(null);
  const [evidenceObservation, setEvidenceObservation] = useState("");
  const [isVisionLoading, setIsVisionLoading] = useState(false);
  const streamingPreRef = useRef(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    if (streamingPreRef.current) {
      streamingPreRef.current.scrollTop = streamingPreRef.current.scrollHeight;
    }
  }, [analyzeStreamText]);

  const openSnapshot = (provString) => {
    const sourceMatch = provString.match(/Source:\s*([^,\]]+)/);
    const pageMatch = provString.match(/Page:\s*(\d+)/);
    if (sourceMatch && pageMatch) {
      const filename = sourceMatch[1].trim();
      const page = pageMatch[1].trim();
      setSnapshotUrl(`http://127.0.0.1:8000/api/v1/document_snapshot?filename=${filename}&page=${page}`);
    } else {
      alert("Could not extract Source PDF and Page Number from this tag.");
    }
  };

  const toggleElements = (idx) => {
    setExpandedElements(prev => ({ ...prev, [idx]: !prev[idx] }));
  };


  const [exportingReport, setExportingReport] = useState(false);

  const handleExportMd = async () => {
    if (!result) return;
    const a = result.analysis;
    const now = new Date().toLocaleString('en-IN', { hour12: false });
    const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);

    let md = `# Military Law AI Assistant - Analysis Report
**Generated:** ${now}  
**System:** Gemma3-12B (Offline Mode / Air-Gapped)

---

## Incident Description
${incident}

---

## Analysis Decision
| Field | Value |
|:---|:---|
| **Decision** | ${a.decision} |
| **Aggregated Coverage** | ${(a.overall_coverage * 100).toFixed(0)}% |

`;

    let missing = a.missing_evidence_requirements || a.missing_evidence || a.guidelines || [];
    if (typeof missing === 'string') missing = [missing];

    if (Array.isArray(missing) && missing.length > 0) {
      md += `---
      
## Missing Evidence and Procedure Guidelines
For ensuring smooth & fair trial or when Coverage is below optimal threshold, Consider the following factual gaps:

`;
      missing.forEach(req => { md += `- ${req}\n`; });
      md += `\n`;
    }

    md += `---\n\n## Charges List\n`;
    if (a.charges) {
      a.charges.forEach((charge, i) => {
        md += `\n### ${i + 1}. Section ${charge.section_number} - ${charge.section_name}\n`;
        md += `**Confidence Score:** ${charge.confidence.toFixed(2)}  \n`;
        md += `**Description:** ${charge.description}\n\n`;
        md += `**Legal Elements:**\n`;
        charge.elements.forEach(el => {
          md += `- **Matched Fact:** ${el.matched_fact}  \n`;
          md += `  *Verbatim Act Text:* ${el.verbatim_act_text}  \n`;
          md += `  *Provenance:* ${el.provenance}\n`;
        });
      });
    }

    md += `\n---\n\n## Recommended Board\n`;
    md += `- **Presiding Officer:** ${a.board?.presiding_officer || ''}\n`;
    md += `- **Members:** ${a.board?.members || ''}\n`;
    if (a.board?.provenance) {
      const provArr = Array.isArray(a.board.provenance) ? a.board.provenance : [a.board.provenance];
      provArr.forEach(p => { md += `- *Source:* ${p}\n`; });
    }

    md += `\n---\n\n## Witnesses and Questioning Strategy\n`;
    if (a.witnesses) {
      a.witnesses.forEach((w, i) => {
        md += `\n### Witness ${i + 1}: ${w.role}\n`;
        md += `${w.description}\n\n`;
        md += `**Questions to Ask:**\n`;
        w.questions?.forEach(q => { md += `- ${q}\n`; });
      });
    }

    md += `\n---\n\n## Punishment Parameters\n`;
    if (a.punishment) {
      if (a.punishment.offence_breakdown) {
        md += `\n**Offence Breakdown:**\n`;
        a.punishment.offence_breakdown.forEach(o => { md += `- ${o}\n`; });
      }
      if (a.punishment.overall_recommendation) {
        md += `\n**Overall Recommendation:** ${a.punishment.overall_recommendation}\n`;
      }
    }

    md += `\n---\n\n## Recommended Sequence of Actions (SOP)\n`;
    if (a.sop) {
      a.sop.forEach((s, i) => {
        md += `${i + 1}. **${s.step || s}**`;
        if (s.provenance) md += `  \n   *Source:* ${s.provenance}`;
        md += `\n`;
      });
    }

    if (chatLog && chatLog.length > 0) {
      md += `\n---\n\n## Follow-Up Chat Session\n`;
      chatLog.forEach(msg => {
        if (msg.role === 'user') {
          md += `\n**Q:** ${msg.text}\n`;
        } else {
          md += `\n**A:** ${msg.text}\n`;
        }
      });
    }

    md += `\n---\n*Report exported from Military Law AI Assistant V3.*\n`;

    try {
      const res = await fetch('http://127.0.0.1:8000/api/v1/save_md', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: md, filename_prefix: `MilLaw_Report_${stamp}` })
      });
      const data = await res.json();
      if (data.filepath) {
        alert('Markdown report saved to: ' + data.filepath);
      } else {
        alert('Save failed: ' + JSON.stringify(data));
      }
    } catch (err) {
      alert('Error saving markdown: ' + err.message);
    }
  };

  const handleExportReportPdf = async () => {
    if (!result) return;
    setExportingReport(true);
    try {
      const payload = {
        incident_text: incident,
        analysis: result.analysis,
        chat_log: chatLog
      };
      const res = await fetch('http://127.0.0.1:8000/api/v1/generate_report_pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (data.filepath) {
        alert('Report PDF saved to: ' + data.filepath);
      } else {
        alert('Report generation failed: ' + JSON.stringify(data));
      }
    } catch (err) {
      alert('Error: ' + err.message);
    }
    setExportingReport(false);
  };

  const handleEvidenceUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    setEvidenceFile(file);
    setIsVisionLoading(true);
    setEvidenceObservation("");

    const formData = new FormData();
    formData.append("file", file);
    formData.append("incident_text", incident || "Preliminary evidence analysis");
    formData.append("demo_mode", demoMode);

    try {
      const res = await fetch('http://127.0.0.1:8000/api/v1/analyze_multimodal', {
        method: 'POST',
        body: formData,
      });
      const data = await res.json();
      if (data.status === "success") {
        setEvidenceObservation(data.observation);
      } else {
        setEvidenceObservation("⚠️ Vision Analysis Unavailable: " + (data.detail || "Server error"));
      }
    } catch (err) {
      console.error("Vision Error:", err);
      setEvidenceObservation("⚠️ Connection Error: Could not reach Vision Agent.");
    } finally {
      setIsVisionLoading(false);
    }
  };

  const handleAnalyze = async () => {
    if (!incident.trim()) return;
    setLoading(true);
    setIsAnalyzing(true);
    setResult(null);
    setAnalyzeStreamText("");
    setAgentTrace([]);
    setShowTrace(true);

    try {
      const res = await fetch("http://127.0.0.1:8000/api/v1/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
          incident_text: incident, 
          mode: agentMode, 
          demo_mode: demoMode,
          evidence_observation: evidenceObservation 
        })
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        alert("Verification failed on backend: " + (errData.detail || "Server error"));
        setLoading(false);
        setIsAnalyzing(false);
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");

      let fullJsonString = "";
      let sourceChunks = [];
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const textChunk = decoder.decode(value, { stream: true });
        buffer += textChunk;

        const lines = buffer.split("\n");
        buffer = lines.pop(); // keep last incomplete chunk

        for (const line of lines) {
          if (!line.trim()) continue;
          try {
            const parsed = JSON.parse(line);
            if (parsed.type === "sources") {
              sourceChunks = parsed.data;
            } else if (parsed.type === "trace") {
              setAgentTrace(prev => [...prev, parsed.data]);

              // Map trace text to visual agent nodes
              const txt = parsed.data.toLowerCase();
              if (txt.includes("strategy formulated") || txt.includes("identifying legal")) setActiveAgent("planner");
              else if (txt.includes("retrieval complete") || txt.includes("querying military")) setActiveAgent("researcher");
              else if (txt.includes("synthesizing") || txt.includes("drafting")) setActiveAgent("drafter");
              else if (txt.includes("review complete") || txt.includes("self-correction")) setActiveAgent("evaluator");
            } else if (parsed.type === "clear") {
              fullJsonString = "";
              setAnalyzeStreamText("");
            } else if (parsed.type === "token") {
              fullJsonString += parsed.data;
              setAnalyzeStreamText(prev => prev + parsed.data);
            }
          } catch (e) {
            console.error("Stream parse error:", line, e);
          }
        }
      }
      if (buffer.trim()) {
        try {
          const parsed = JSON.parse(buffer);
          if (parsed.type === "token") {
            fullJsonString += parsed.data;
            setAnalyzeStreamText(prev => prev + parsed.data);
          }
        } catch (e) { }
      }

      try {
        const extractJson = (str) => {
          const firstBrace = str.indexOf('{');
          const lastBrace = str.lastIndexOf('}');
          if (firstBrace !== -1 && lastBrace !== -1 && lastBrace > firstBrace) {
            return str.substring(firstBrace, lastBrace + 1);
          }
          return str;
        };

        const cleanJson = extractJson(fullJsonString.trim());
        const finalObj = JSON.parse(cleanJson);

        let overall_coverage = 0.0;
        if (finalObj.charges && finalObj.charges.length > 0) {
          const sum = finalObj.charges.reduce((acc, curr) => acc + (curr.confidence || 0), 0);
          overall_coverage = sum / finalObj.charges.length;
        }
        finalObj.overall_coverage = parseFloat(overall_coverage.toFixed(2));

        setResult({ analysis: finalObj, sources: sourceChunks });
      } catch (e) {
        alert("Failed to parse the generated analysis: " + e.message);
      }

    } catch (err) {
      alert("Error connecting to backend: " + err.message);
    }
    setLoading(false);
    setIsAnalyzing(false);
  };

  const handleChat = async () => {
    if (!chatQ) return;
    setChatLog(prev => [...prev, { role: 'user', text: chatQ }, { role: 'bot', text: '' }]);
    setChatLoading(true);
    const queryTemp = chatQ;
    setChatQ("");

    try {
      const res = await fetch("http://127.0.0.1:8000/api/v1/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
          incident_text: incident, 
          query: queryTemp,
          demo_mode: demoMode 
        })
      });

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });

        setChatLog(prev => {
          const newLog = [...prev];
          const lastIdx = newLog.length - 1;
          newLog[lastIdx] = {
            ...newLog[lastIdx],
            text: newLog[lastIdx].text + chunk
          };
          return newLog;
        });
      }
    } catch (err) {
      setChatLog(prev => {
        const newLog = [...prev];
        const lastIdx = newLog.length - 1;
        newLog[lastIdx] = {
          ...newLog[lastIdx],
          text: newLog[lastIdx].text + " [Error fetching reply]"
        };
        return newLog;
      });
    }
    setChatLoading(false);
  };

  const renderText = (text) => {
    if (!text) return "";
    return text.split('\n').map((line, i) => {
      const parts = line.split(/(\*\*.*?\*\*)/g);
      return (
        <span key={i}>
          {parts.map((part, j) =>
            part.startsWith('**') && part.endsWith('**')
              ? <strong key={j}>{part.slice(2, -2)}</strong>
              : part
          )}
          <br />
        </span>
      );
    });
  };

  return (
    <div className="app-container" id="export-root">

      {snapshotUrl && (
        <div className="modal-overlay" onClick={() => setSnapshotUrl(null)}>
          <div className="modal-content" onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <h3>Reference Snapshot</h3>
              <button className="modal-close" onClick={() => setSnapshotUrl(null)}>Close</button>
            </div>
            <img src={snapshotUrl} className="modal-image" alt="Evidence Document" />
          </div>
        </div>
      )}

      <header className="header-banner">
        <img src="/logo1.png" alt="Left Logo" className="header-logo" />
        <img src="/banner.jpg" alt="Indian Army" className="header-banner-img" />
        <img src="/logo2.png" alt="Right Logo" className="header-logo" />
      </header>

      <div style={{ textAlign: 'center', marginBottom: '1.5rem' }}>
        <h1 style={{ fontSize: '2rem', background: 'linear-gradient(90deg, #fff, #94a3b8)', WebkitBackgroundClip: 'text', WebkitTextFillColor: '' }}> 🏛️📕⚖️ Military Law AI Assistant ⚖️📕🏛️</h1>
      </div>

      <div className="panel input-section center-block">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 style={{ margin: 0 }}>Charge Framer</h2>
            <div className="model-selector-pill">
              <label className={`model-pill ${!demoMode ? 'active' : ''}`} onClick={() => setDemoMode(false)}>
                Ollama 31B (Offline)
              </label>
              <label className={`model-pill ${demoMode ? 'active' : ''}`} onClick={() => setDemoMode(true)}>
                Gemma Cloud (Demo)
              </label>
            </div>
        </div>
        <textarea
          value={incident}
          onChange={(e) => setIncident(e.target.value)}
          placeholder="Paste the incident report details here..."
        />

        {evidenceFile && (
          <div className="evidence-preview-panel">
            <div className="preview-header">
              <span>📎 Evidence Attached: {evidenceFile.name}</span>
              <button className="remove-btn" onClick={() => { setEvidenceFile(null); setEvidenceObservation(""); }}>✕</button>
            </div>
            {isVisionLoading ? (
              <div className="vision-scanning">
                <div className="scan-line"></div>
                <span>Scanning Physical Evidence...</span>
              </div>
            ) : evidenceObservation && (
              <div className="observation-box">
                <strong>Vision Agent Observation:</strong>
                <p>{evidenceObservation}</p>
              </div>
            )}
          </div>
        )}

        <div style={{ display: 'flex', gap: '1rem', marginTop: '1rem' }}>
          <button
            onClick={() => fileInputRef.current.click()}
            className="secondary-btn"
            style={{ flex: 0.5, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.5rem' }}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="17 8 12 3 7 8"></polyline><line x1="12" y1="3" x2="12" y2="15"></line></svg>
            Attach Evidence
          </button>
          <input 
            type="file" 
            ref={fileInputRef} 
            onChange={handleEvidenceUpload} 
            style={{ display: 'none' }} 
            accept="image/*"
          />
          <button
            onClick={handleAnalyze}
            disabled={loading || !incident.trim()}
            style={{ flex: 3 }}
          >
            {loading ? <div className="loader"></div> : `Analyze Incident (${agentMode === 'langgraph' ? 'Agentic V4' : 'Standard V3'})`}
          </button>

          <div className="mode-toggle-container" style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
            <label style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', textTransform: 'uppercase' }}>Agentic Implementation Mode</label>
            <select
              value={agentMode}
              onChange={(e) => setAgentMode(e.target.value)}
              style={{
                background: '#1e293b',
                color: 'white',
                border: '1px solid var(--border-color)',
                padding: '0.4rem',
                borderRadius: '6px',
                fontSize: '0.85rem'
              }}
            >
              <option value="standard">Python</option>
              <option value="langgraph">LangGraph</option>
            </select>
          </div>
        </div>

        {isAnalyzing && (
          <div className="agent-status-board" style={{ marginTop: '2rem' }}>
            <div className="board-grid">
              {[
                { id: 'planner', label: 'Planner', icon: '🎯', desc: 'Strategy' },
                { id: 'researcher', label: 'Researcher', icon: '🔍', desc: 'RAG' },
                { id: 'drafter', label: 'Drafter', icon: '⚖️', desc: 'Synthesis' },
                { id: 'evaluator', label: 'Evaluator', icon: '👨‍⚖️', desc: 'JAG Review' }
              ].map(agent => (
                <div
                  key={agent.id}
                  className={`agent-node ${activeAgent === agent.id ? 'active' : ''} ${agentTrace.some(t => t.toLowerCase().includes(agent.id) || (agent.id === 'researcher' && t.toLowerCase().includes('retrieval'))) ? 'completed' : ''}`}
                >
                  <div className="node-icon">{agent.icon}</div>
                  <div className="node-info">
                    <span className="node-label">{agent.label}</span>
                    <span className="node-desc">{agent.desc}</span>
                  </div>
                  {activeAgent === agent.id && <div className="node-pulse"></div>}
                </div>
              ))}
            </div>
          </div>
        )}

        {isAnalyzing && (
          <div className="agentic-trace-container" style={{ marginTop: '1.5rem' }}>
            <div
              className="trace-header"
              onClick={() => setShowTrace(!showTrace)}
              style={{
                cursor: 'pointer',
                background: '#1e293b',
                padding: '0.75rem',
                borderRadius: '8px 8px 0 0',
                display: 'flex',
                justifyContent: 'space-between',
                border: '1px solid #334155'
              }}
            >
              <h3 style={{ margin: 0, fontSize: '0.9rem', color: '#38bdf8' }}>🔍 Reasoning Trace (Agentic Loop)</h3>
              <span>{showTrace ? '−' : '+'}</span>
            </div>

            {showTrace && (
              <div className="trace-body" style={{
                background: '#0f172a',
                padding: '1rem',
                borderRadius: '0 0 8px 8px',
                maxHeight: '250px',
                overflowY: 'auto',
                border: '1px solid #334155',
                borderTop: 'none',
                fontFamily: 'monospace',
                fontSize: '0.8rem'
              }}>
                {agentTrace.map((entry, idx) => (
                  <div key={idx} style={{ marginBottom: '0.4rem', color: '#94a3b8' }}>
                    <span style={{ color: '#0ea5e9', marginRight: '0.5rem' }}>[{new Date().toLocaleTimeString()}]</span>
                    {entry}
                  </div>
                ))}
                <div className="cursor-blink" style={{ display: 'inline-block', width: '8px', height: '14px', background: '#38bdf8', marginLeft: '4px' }}></div>
              </div>
            )}
          </div>
        )}

        {isAnalyzing && !result && (
          <div className="dash-card witness-card" style={{ textAlign: 'left', marginTop: '1.5rem', background: 'rgba(0,0,0,0.3)', borderLeftColor: 'var(--accent-blu)' }}>
            <h3 style={{ color: 'var(--accent-blu)', marginBottom: '0.75rem' }}>📝 Live Streamed Response...</h3>
            <pre
              ref={streamingPreRef}
              style={{ whiteSpace: 'pre-wrap', color: '#94a3b8', maxHeight: '300px', overflowY: 'auto', padding: '0.5rem', fontSize: '0.85rem' }}
            >
              {analyzeStreamText}<span className="cursor-blink">...</span>
            </pre>
          </div>
        )}

        {result && result.sources && (
          <div className="source-list-box">
            <h4>Generated From Following Knowledge Chunks:</h4>
            <div className="source-scroller">
              {result.sources.map((s, i) => (
                <div key={i} className="source-item">
                  <span
                    className="source-tag"
                    style={{ cursor: 'pointer', textDecoration: 'underline' }}
                    onClick={() => setSnapshotUrl(`http://127.0.0.1:8000/api/v1/document_snapshot?filename=${s.meta.source}&page=${s.meta.page}`)}
                  >
                    {s.meta.source} (Page {s.meta.page}) [Chunk ID: {s.id}] 📷
                  </span>
                  <p>{s.text}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {
        result && (
          <div className="panel results-section">
            {/* COVERAGE & DECISION HEADER */}
            <div className="dashboard-title">
              <span style={{ fontSize: '1.2rem', color: 'var(--text-primary)' }}>
                <strong>Decision:</strong> <span style={{ color: result.analysis.overall_coverage >= 0.70 ? 'var(--success)' : 'var(--warning)' }}>{result.analysis.decision}</span> | <strong>Aggregated Coverage:</strong> {(result.analysis.overall_coverage * 100).toFixed(0)}%
              </span>
              <button onClick={handleExportMd} style={{ width: 'auto', background: '#6366f1', padding: '0.5rem 1rem', marginLeft: '0.5rem' }}>
                ⬇ Export as Markdown
              </button>
              <button onClick={handleExportReportPdf} disabled={exportingReport} style={{ width: 'auto', background: '#0ea5e9', padding: '0.5rem 1rem', marginLeft: '0.5rem' }}>
                {exportingReport ? 'Building Report...' : '📄 Export Report (PDF)'}
              </button>
            </div>

            {result.analysis.legal_deduction && (
              <div className="dash-card legal-deduction-card" style={{ gridColumn: '1 / -1', marginBottom: '1.5rem', background: 'rgba(99, 102, 241, 0.1)', borderLeft: '4px solid #6366f1', padding: '1.5rem' }}>
                <h3 style={{ color: '#818cf8', marginBottom: '0.75rem' }}>🧠 Legal Reasoning Deep Dive</h3>
                <p style={{ fontSize: '0.95rem', lineHeight: '1.6', color: '#cbd5e1' }}>{result.analysis.legal_deduction}</p>
              </div>
            )}

            <div className="dashboard-grid">

              {/* CHARGES LIST AREA */}
              <div className="dash-card" style={{ gridColumn: '1 / -1', padding: '0', background: 'transparent', borderLeft: 'none' }}>
                <h3 style={{ marginBottom: '1rem' }}>Aggregated Charges List</h3>

                <div className="charges-list">
                  {result.analysis.charges && result.analysis.charges.map((charge, idx) => (
                    <div key={idx} className="charge-item-card">
                      <div className="charge-header">
                        <h4>{charge.section_number} — {charge.section_name}</h4>
                        <span className="charge-score">score: {charge.confidence.toFixed(2)}</span>
                      </div>
                      <p className="charge-desc">{charge.description}</p>

                      <div className="elements-dropdown">
                        <div className="elements-toggle" onClick={() => toggleElements(idx)}>
                          ▼ Elements
                        </div>

                        {expandedElements[idx] !== false && (
                          <div className="elements-content">
                            {charge.elements.map((el, eIdx) => (
                              <div key={eIdx} className="element-row">
                                <span style={{ color: 'var(--success)', marginRight: '0.5rem' }}>✓</span>
                                <strong>{el.matched_fact}</strong>
                                <div className="element-verbatim">
                                  <em>{el.verbatim_act_text}</em>
                                </div>
                                <div className="prov-pill" style={{ marginTop: '0.5rem', display: 'inline-block', cursor: 'pointer' }} onClick={() => openSnapshot(el.provenance)}>
                                  📷 Provenance: {el.provenance}
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>

                    </div>
                  ))}
                </div>
              </div>

              {/* Board Requirements */}
              <div className="dash-card board-card">
                <h3>Recommended Board</h3>
                <p><strong>Presiding Officer:</strong> {result.analysis.board?.presiding_officer || "TBD"}</p>
                <p><strong>Members:</strong> {result.analysis.board?.members || "TBD"}</p>
                {result.analysis.board?.provenance && (
                  <div className="provenance-tags">
                    {Array.isArray(result.analysis.board.provenance)
                      ? result.analysis.board.provenance.map((p, idx) => <span key={idx} className="prov-pill" style={{ cursor: 'pointer' }} onClick={() => openSnapshot(p)}>📷 {p}</span>)
                      : <span className="prov-pill" style={{ cursor: 'pointer' }} onClick={() => openSnapshot(result.analysis.board.provenance)}>📷 {result.analysis.board.provenance}</span>}
                  </div>
                )}
              </div>

              {/* Punishment Range */}
              <div className="dash-card punishment-card">
                <h3>Punishment Parameters</h3>

                {result.analysis.punishment?.offence_breakdown && (
                  <ul style={{ marginBottom: '0.75rem', marginLeft: '1.5rem' }}>
                    {result.analysis.punishment.offence_breakdown.map((off, idx) => (
                      <li key={idx} style={{ marginBottom: '0.5rem' }}>{off}</li>
                    ))}
                  </ul>
                )}

                {result.analysis.punishment?.overall_recommendation && (
                  <p style={{ marginTop: '0.5rem' }}><strong>Overall Recommendation:</strong> {result.analysis.punishment.overall_recommendation}</p>
                )}

                {result.analysis.punishment?.provenance && (
                  <div className="provenance-tags" style={{ marginTop: '1rem' }}>
                    {Array.isArray(result.analysis.punishment.provenance)
                      ? result.analysis.punishment.provenance.map((p, idx) => <span key={idx} className="prov-pill" style={{ cursor: 'pointer' }} onClick={() => openSnapshot(p)}>📷 {p}</span>)
                      : <span className="prov-pill" style={{ cursor: 'pointer' }} onClick={() => openSnapshot(result.analysis.punishment.provenance)}>📷 {result.analysis.punishment.provenance}</span>}
                  </div>
                )}
              </div>

              {/* Witnesses */}
              <div className="dash-card witness-card" style={{ gridColumn: '1 / -1' }}>
                <h3>Identified Witnesses & Questioning Strategy</h3>
                <div className="witness-list" style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
                  {result.analysis.witnesses && result.analysis.witnesses.map((w, idx) => (
                    <div key={idx} className="witness-block" style={{ flex: '1 1 300px', background: 'rgba(0,0,0,0.1)', padding: '1rem', borderRadius: '8px', border: '1px solid var(--border-color)' }}>
                      <h4>{w.role}</h4>
                      <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>{w.description}</p>
                      <ul className="witness-questions" style={{ marginLeft: '1.2rem', marginTop: '0.5rem' }}>
                        {w.questions && w.questions.map((q, qidx) => <li key={qidx} style={{ fontSize: '0.9rem' }}>{q}</li>)}
                      </ul>
                    </div>
                  ))}
                </div>
              </div>

              {/* SOP Checklist */}
              <div className="dash-card" style={{ gridColumn: '1 / -1' }}>
                <h3>Recommended Sequence of Actions</h3>
                <ol className="sop-list" style={{ marginLeft: '1rem' }}>
                  {result.analysis.sop && result.analysis.sop.map((s, idx) => (
                    <li key={idx} style={{ marginBottom: '0.5rem' }}>
                      <strong>{s.step || s}</strong>
                      {s.provenance && <span style={{ display: 'block', fontSize: '0.8rem', color: 'var(--accent-blu)', marginTop: '0.2rem', cursor: 'pointer' }} onClick={() => openSnapshot(s.provenance)}>📷 {s.provenance}</span>}
                    </li>
                  ))}
                </ol>
              </div>
            </div>

            {/* MISSING EVIDENCE BLOCK — Relocated here */}
            {result.analysis.missing_evidence_requirements && result.analysis.missing_evidence_requirements.length > 0 && (
              <div className="dash-card missing-evidence-card" style={{ marginTop: '2rem' }}>
                <h3>⚠️ Missing Evidence & Procedure Guidelines</h3>
                <p style={{ fontSize: '0.85rem', marginBottom: '0.5rem', color: '#fca5a5' }}>For ensuring smooth & fair trial or when Coverage is below optimal threshold, Consider the following factual gaps:</p>
                <ul>
                  {result.analysis.missing_evidence_requirements.map((req, idx) => (
                    <li key={idx} style={{ marginBottom: '0.4rem' }}>{req}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Conversational Assistant */}
            <div className="chat-box">
              <h3 style={{ color: 'var(--accent-blu)', margin: '1rem 0' }}>Ask Follow-Up Queries</h3>
              <div className="chat-log">
                {chatLog.map((log, idx) => (
                  <div key={idx} className={`chat-msg ${log.role}`}>
                    {renderText(log.text)}
                    {chatLoading && idx === chatLog.length - 1 && <span className="cursor-blink" style={{ opacity: 0.5 }}>Thinking...</span>}
                  </div>
                ))}
              </div>
              <div className="chat-input-row">
                <input
                  type="text"
                  value={chatQ}
                  onChange={e => setChatQ(e.target.value)}
                  placeholder="Ex: Do we need summary of evidence if he pleads guilty?"
                  onKeyDown={e => e.key === 'Enter' && handleChat()}
                />
                <button onClick={handleChat} disabled={chatLoading} style={{ width: '100px' }}>Ask AI</button>
              </div>
            </div>
          </div>
        )
      }


      <footer className="app-footer">
        &copy; {new Date().getFullYear()} Military Law AI Assistant. All rights reserved.
        <br /> Developed by Major Satish Kumar Gupta, SM.
      </footer>

    </div >
  )
}

export default App
