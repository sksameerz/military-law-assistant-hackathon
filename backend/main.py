from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from rag import ingest_pdfs, retrieve, get_context_string
from llm import generate_json_response, generate_json_response_stream, chat_response_stream, generate_multimodal_response
from agent import AgentOrchestrator
from agent_langgraph import LangGraphOrchestrator  # Added for Agentic V4

# --- CONFIGURATION TOGGLE ---
USE_LANGGRAPH = True  # Set to True to use the new Multi-Agent pipeline
# ----------------------------

import os
import json
from pathlib import Path
from fpdf import FPDF
import datetime
import fitz
from fastapi.responses import Response
from config import PDF_DIR
import logging
from logging.handlers import RotatingFileHandler
import base64
from reportlab.lib.pagesizes import A4, legal
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable, ListFlowable, ListItem
import re

# Set up backend logging (100MB cyclic)
log_file = "app_audit.log"
logger = logging.getLogger("MilitaryLawApp")
logger.setLevel(logging.INFO)
handler = RotatingFileHandler(log_file, maxBytes=100*1024*1024, backupCount=1, encoding='utf-8')
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)

app = FastAPI(title="Military Law AI Assistant")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

EXPORT_DIR = Path("../export")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

# --- CONFIGURATION TOGGLE ---
USE_LANGGRAPH_DEFAULT = True  # Default mode
# ----------------------------

class IncidentRequest(BaseModel):
    incident_text: str
    mode: str = "langgraph"
    demo_mode: bool = False
    evidence_observation: str = None  # Optional observation from vision agent

class ChatRequest(BaseModel):
    query: str
    incident_text: str
    demo_mode: bool = False

class PdfSaveRequest(BaseModel):
    pdf_base64: str
    filename_prefix: str

class ReportRequest(BaseModel):
    incident_text: str
    analysis: dict
    chat_log: list = []

class MdSaveRequest(BaseModel):
    content: str
    filename_prefix: str

@app.post("/api/v1/ingest")
def trigger_ingest():
    logger.info("Ingest requested.")
    success = ingest_pdfs()
    if not success:
        logger.error("Ingestion failed.")
        raise HTTPException(status_code=500, detail="Ingestion failed.")
    logger.info("Ingestion completed successfully.")
    return {"status": "success"}

@app.post("/api/v1/analyze")
def analyze_incident(req: IncidentRequest):
    logger.info(f"Agentic Analysis requested. Incident length: {len(req.incident_text)}")
    
    # Use requested mode, fallback to default
    mode = req.mode or ("langgraph" if USE_LANGGRAPH_DEFAULT else "standard")
    
    if mode == "langgraph":
        orchestrator = LangGraphOrchestrator(req.incident_text, evidence_observation=req.evidence_observation, demo_mode=req.demo_mode)
    else:
        orchestrator = AgentOrchestrator(req.incident_text, demo_mode=req.demo_mode)
    
    def stream_wrapper():
        initial_chunks = retrieve(req.incident_text)
        sources_list = [c if isinstance(c, dict) else c.__dict__ for c in initial_chunks]
        yield json.dumps({"type": "sources", "data": sources_list}) + "\n"
        
        for chunk in orchestrator.run():
            yield chunk
            
    return StreamingResponse(stream_wrapper(), media_type="text/event-stream")

@app.post("/api/v1/analyze_multimodal")
def analyze_multimodal_evidence(
    incident_text: str = Form(...),
    file: UploadFile = File(...),
    demo_mode: bool = Form(False)
):
    """Processes physical evidence images and provides a legal observation."""
    logger.info(f"Multimodal Evidence Analysis requested. File: {file.filename}")
    
    try:
        content = file.file.read()
        logger.info(f"File read successful. Size: {len(content)} bytes")
        
        prompt = f"""
Analyze this physical evidence image in the context of the following military incident:
"{incident_text}"

Extract key details, identify any procedural irregularities in documents, or describe relevant physical evidence shown. 
Format your response as a clear, professional legal observation.
"""
        observation = generate_multimodal_response(prompt, content, demo_mode=demo_mode)
        return {"status": "success", "observation": observation}
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        logger.error(f"Multimodal analysis CRITICAL failure:\n{error_detail}")
        raise HTTPException(status_code=500, detail=f"Vision Agent Error: {str(e)}")

@app.post("/api/v1/chat")
def chat_with_assistant(req: ChatRequest):
    # Detect demo mode from current app state or request (adding demo_mode to ChatRequest)
    # For now, we'll try to use a global or pass it from frontend
    context_chunks = retrieve(req.query + " " + req.incident_text, top_k=5)
    ctx = get_context_string(context_chunks)
    
    prompt = f"""
You are a Military Law Expert answering a follow up query about a case.
Incident context: "{req.incident_text}"
Legal Reference Context from Manuals: "{ctx}"

User Query: "{req.query}"
Answer clearly, concisely, and professionally referring to the legal context if applicable.
Do not use markdown tables.
"""
    return StreamingResponse(chat_response_stream(prompt, demo_mode=req.demo_mode), media_type="text/event-stream")

import base64

@app.post("/api/v1/save_pdf")
def save_pdf_blob(req: PdfSaveRequest):
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = EXPORT_DIR / f"{req.filename_prefix}_{stamp}.pdf"
    
    try:
        logger.info(f"Save PDF requested for: {filepath}")
        # Strip data URL prefix if present
        b64_data = req.pdf_base64
        if "base64," in b64_data:
            b64_data = b64_data.split("base64,")[1]
            
        pdf_bytes = base64.b64decode(b64_data)
        with open(filepath, "wb") as f:
            f.write(pdf_bytes)
        return {"status": "success", "filepath": str(filepath.resolve())}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/v1/document_snapshot")
def get_document_snapshot(filename: str, page: int):
    filepath = PDF_DIR / filename
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="File not found")
        
    try:
        doc = fitz.open(filepath)
        target_page = page - 1
        if target_page < 0 or target_page >= len(doc):
             raise HTTPException(status_code=404, detail="Page out of bounds")
             
        page_obj = doc.load_page(target_page)
        pix = page_obj.get_pixmap(matrix=fitz.Matrix(2, 2))
        img_bytes = pix.tobytes("png")
        
        return Response(content=img_bytes, media_type="image/png")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/save_md")
def save_md_file(req: MdSaveRequest):
    filepath = EXPORT_DIR / f"{req.filename_prefix}.md"
    try:
        logger.info(f"Saving markdown report to: {filepath}")
        filepath.write_text(req.content, encoding='utf-8')
        return {"status": "success", "filepath": str(filepath.resolve())}
    except Exception as e:
        logger.error(f"Markdown save failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/generate_report_pdf")
def generate_report_pdf(req: ReportRequest):
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = EXPORT_DIR / f"MilLaw_Report_{stamp}.pdf"
    logger.info(f"ReportLab PDF report generation requested: {filepath}")

    a = req.analysis
    logger.info(f"Report payload keys: {list(a.keys())}")
    
    def safe(text):
        """Escape HTML entities, convert markdown, handle newlines, and strip non-latin."""
        if not text:
            return ''
        text = str(text)
        text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        
        # Newlines (\n) to <br/>
        text = text.replace('\n', '<br/>')
        
        # Convert Markdown **bold** to <b>bold</b> (DOTALL for multi-line)
        text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text, flags=re.DOTALL)
        # Convert Markdown *italic* to <i>italic</i> (DOTALL for multi-line)
        text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', text, flags=re.DOTALL)
        
        # Simple Header catch-all (convert ### to <b>)
        text = re.sub(r'#+\s*(.*?)(<br/>|$)', r'<b>\1</b>\2', text)
        
        # Remove characters Helvetica cannot render (emoji, etc.)
        text = text.encode('latin-1', errors='ignore').decode('latin-1')
        return text

    a = req.analysis
    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle('Title', parent=styles['Title'], fontSize=18, spaceAfter=6, textColor=colors.HexColor('#1e3a5f'))
    h1_style = ParagraphStyle('H1', parent=styles['Heading1'], fontSize=13, spaceAfter=4, textColor=colors.HexColor('#1e3a5f'), borderPad=2)
    h2_style = ParagraphStyle('H2', parent=styles['Heading2'], fontSize=11, spaceAfter=4, textColor=colors.HexColor('#333366'))
    normal = ParagraphStyle('Normal', parent=styles['Normal'], fontSize=9, spaceAfter=3, leading=13)
    bold_label = ParagraphStyle('BoldLabel', parent=styles['Normal'], fontSize=9, fontName='Helvetica-Bold', spaceAfter=2)
    small_italic = ParagraphStyle('SmallItalic', parent=styles['Normal'], fontSize=8, fontName='Helvetica-Oblique', textColor=colors.HexColor('#555555'), spaceAfter=2)

    story = []
    HR = HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cccccc'), spaceAfter=6, spaceBefore=6)

    story.append(Paragraph("Military Law AI Assistant - Analysis Report", title_style))
    system_name = "Gemma 4:31B (Cloud/Demo)" if req.analysis.get('demo_mode') else "Gemma 4:31B (Local/Ollama)"
    story.append(Paragraph(f"Generated: {datetime.datetime.now().strftime('%d %b %Y  %H:%M:%S')}  |  System: {system_name}", small_italic))
    story.append(HR)

    story.append(Paragraph("Incident Description", h1_style))
    story.append(Paragraph(safe(req.incident_text), normal))
    story.append(HR)

    story.append(Paragraph("Analysis Decision", h1_style))
    story.append(Paragraph(f"<b>Decision:</b> {safe(a.get('decision', 'N/A'))}", normal))
    story.append(Paragraph(f"<b>Aggregated Coverage:</b> {int(a.get('overall_coverage', 0) * 100)}%", normal))
    
    if a.get('legal_deduction'):
        story.append(Spacer(1, 6))
        story.append(Paragraph("<b>Legal Reasoning Deep Dive:</b>", bold_label))
        story.append(Paragraph(safe(a['legal_deduction']), normal))
    story.append(HR)

    missing = a.get('missing_evidence_requirements') or a.get('missing_evidence') or a.get('guidelines') or []
    if isinstance(missing, str):
        missing = [missing]
    if missing:
        story.append(Paragraph("Missing Evidence and Procedure Guidelines", h1_style))
        items = [ListItem(Paragraph(safe(m), normal), bulletColor=colors.red) for m in missing]
        story.append(ListFlowable(items, bulletType='bullet'))
        story.append(HR)

    story.append(Paragraph("Charges List", h1_style))
    for i, charge in enumerate(a.get('charges', []), 1):
        story.append(Paragraph(f"{i}. Section {safe(charge.get('section_number', ''))} - {safe(charge.get('section_name', ''))}  (Confidence: {charge.get('confidence', 0):.2f})", h2_style))
        story.append(Paragraph(safe(charge.get('description', '')), normal))
        story.append(Paragraph("<b>Legal Elements:</b>", bold_label))
        for el in charge.get('elements', []):
            story.append(Paragraph(f"Matched Fact: <b>{safe(el.get('matched_fact', ''))}</b>", normal))
            story.append(Paragraph(f"Verbatim: {safe(el.get('verbatim_act_text', ''))}", small_italic))
            story.append(Paragraph(f"Provenance: {safe(el.get('provenance', ''))}", small_italic))
        story.append(Spacer(1, 4))
    story.append(HR)

    board = a.get('board', {})
    story.append(Paragraph("Recommended Board", h1_style))
    story.append(Paragraph(f"<b>Presiding Officer:</b> {safe(board.get('presiding_officer', ''))}", normal))
    story.append(Paragraph(f"<b>Members:</b> {safe(board.get('members', ''))}", normal))
    story.append(HR)

    punishment = a.get('punishment', {})
    story.append(Paragraph("Punishment Parameters", h1_style))
    for o in punishment.get('offence_breakdown', []):
        story.append(Paragraph(f"- {safe(o)}", normal))
    if punishment.get('overall_recommendation'):
        story.append(Paragraph(f"<b>Recommendation:</b> {safe(punishment['overall_recommendation'])}", normal))
    story.append(HR)

    story.append(Paragraph("Witnesses and Questioning Strategy", h1_style))
    for i, w in enumerate(a.get('witnesses', []), 1):
        story.append(Paragraph(f"Witness {i}: {safe(w.get('role', ''))}", h2_style))
        story.append(Paragraph(safe(w.get('description', '')), normal))
        for q in w.get('questions', []):
            story.append(Paragraph(f"- {safe(q)}", normal))
        story.append(Spacer(1, 4))
    story.append(HR)

    story.append(Paragraph("Recommended Sequence of Actions (SOP)", h1_style))
    for i, s in enumerate(a.get('sop', []), 1):
        step = s.get('step', s) if isinstance(s, dict) else s
        story.append(Paragraph(f"{i}. {safe(step)}", normal))
        if isinstance(s, dict) and s.get('provenance'):
            story.append(Paragraph(f"Source: {safe(s['provenance'])}", small_italic))
    story.append(HR)

    if req.chat_log:
        story.append(Paragraph("Follow-Up Chat Session", h1_style))
        for msg in req.chat_log:
            label = "Q" if msg.get('role') == 'user' else "A"
            style = bold_label if label == 'Q' else normal
            story.append(Paragraph(f"<b>{label}:</b> {safe(msg.get('text', ''))}", style))
        story.append(HR)

    story.append(Paragraph("Report generated by Military Law AI Assistant V3. For official use only.", small_italic))

    try:
        doc = SimpleDocTemplate(str(filepath), pagesize=legal,
                                title="Military Law Analysis Report",
                                rightMargin=0.6*inch, leftMargin=0.6*inch,
                                topMargin=0.6*inch, bottomMargin=0.6*inch)
        doc.build(story)
        return {"status": "success", "filepath": str(filepath.resolve())}
    except Exception as e:
        logger.error(f"ReportLab PDF generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
