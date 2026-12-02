"""
Agent 2 Tool: Technical Manuals RAG & SOP Retriever
Performs local document search and extraction across maintenance manuals (txt/pdf/docs)
without requiring an external knowledge base.
"""

import os
import re
import glob
from typing import Dict, List, Any, Optional

MANUALS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manuals")

def _load_all_manual_texts(manuals_dir: Optional[str] = None) -> List[Dict[str, str]]:
    dir_path = manuals_dir or MANUALS_DIR
    if not os.path.exists(dir_path):
        return []
    
    docs = []
    # Load .txt and .md files
    for file_path in glob.glob(os.path.join(dir_path, "*.*")):
        if file_path.endswith((".txt", ".md", ".log")):
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                docs.append({
                    "filename": os.path.basename(file_path),
                    "filepath": file_path,
                    "content": f.read()
                })
        elif file_path.endswith(".pdf"):
            # Optional PDF support if pypdf is installed
            try:
                import pypdf
                reader = pypdf.PdfReader(file_path)
                text = "\n".join([page.extract_text() or "" for page in reader.pages])
                docs.append({
                    "filename": os.path.basename(file_path),
                    "filepath": file_path,
                    "content": text
                })
            except Exception:
                pass
    return docs


def search_manual_by_error_code(error_code: str, manuals_dir: Optional[str] = None) -> Dict[str, Any]:
    """
    Retrieves exact repair SOP, required spare parts list, labor hours, and safety warnings for a given error code.
    
    Args:
        error_code: The diagnostic fault code (e.g., 'E-201', 'H-401', 'T-305', 'E-105').
        manuals_dir: Optional directory containing technical manual files.
        
    Returns:
        Structured dictionary containing SOP title, steps, required parts, estimated hours, and severity.
    """
    docs = _load_all_manual_texts(manuals_dir)
    clean_code = error_code.strip().upper()
    
    for doc in docs:
        content = doc["content"]
        # Look for section matching FAULT CODE: <code_name>
        pattern = rf"FAULT CODE:\s*{re.escape(clean_code)}.*?(?=(FAULT CODE:|================================================================================|\Z))"
        match = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
        
        if match:
            block = match.group(0).strip()
            
            # Extract subsystem
            subsystem_match = re.search(r"SUBSYSTEM:\s*([^\n\r]+)", block, re.IGNORECASE)
            subsystem = subsystem_match.group(1).strip() if subsystem_match else "General"
            
            # Extract symptom & root cause
            symptom_match = re.search(r"SYMPTOM:\s*([^\n\r]+)", block, re.IGNORECASE)
            symptom = symptom_match.group(1).strip() if symptom_match else "Unspecified"
            
            cause_match = re.search(r"ROOT CAUSE:\s*([^\n\r]+)", block, re.IGNORECASE)
            root_cause = cause_match.group(1).strip() if cause_match else "Unspecified"
            
            # Extract SOP
            sop_match = re.search(r"STANDARD OPERATING PROCEDURE:\s*([^\n\r]+)", block, re.IGNORECASE)
            sop_name = sop_match.group(1).strip() if sop_match else f"SOP for {clean_code}"
            
            # Extract Required Parts
            parts_found = []
            parts_section_match = re.search(r"REQUIRED SPARE PARTS:\s*(.*?)(?=(ESTIMATED LABOR TIME:|REQUIRED TOOLING:|SEVERITY LEVEL:|\Z))", block, re.DOTALL | re.IGNORECASE)
            if parts_section_match:
                parts_text = parts_section_match.group(1).strip()
                for line in parts_text.splitlines():
                    line = line.strip()
                    if not line.startswith("-"):
                        continue
                    # Match pattern like: - Primary Part: CP-90 (Coolant Pump Assembly) - Quantity: 1
                    m = re.search(r"-\s*([^:]+):\s*([A-Z0-9\-]+)\s*(?:\((.*?)\))?.*?Quantity:\s*(\d+)", line, re.IGNORECASE)
                    if m:
                        desc = m.group(3) or m.group(1)
                        parts_found.append({
                            "part_id": m.group(2).strip(),
                            "part_description": desc.strip(),
                            "quantity_required": int(m.group(4))
                        })
                    else:
                        # Fallback for simpler line format: - CP-90 (Description)
                        m_simple = re.search(r"-\s*([A-Z0-9\-]+)\s*(?:\((.*?)\))?", line)
                        if m_simple and m_simple.group(1) not in ["PRIMARY", "SEAL", "SECONDARY", "ESTIMATED"]:
                            parts_found.append({
                                "part_id": m_simple.group(1).strip(),
                                "part_description": (m_simple.group(2) or "Spare Part").strip(),
                                "quantity_required": 1
                            })
            
            # Extract Estimated Labor Time
            hours_match = re.search(r"ESTIMATED LABOR TIME:\s*([\d\.]+)\s*Hours?", block, re.IGNORECASE)
            labor_hours = float(hours_match.group(1)) if hours_match else 2.0
            
            # Extract Severity
            sev_match = re.search(r"SEVERITY LEVEL:\s*([^\n\r]+)", block, re.IGNORECASE)
            severity = sev_match.group(1).strip() if sev_match else "Medium"
            
            return {
                "found": True,
                "error_code": clean_code,
                "subsystem": subsystem,
                "symptom": symptom,
                "root_cause": root_cause,
                "sop_name": sop_name,
                "required_parts": parts_found,
                "estimated_labor_hours": labor_hours,
                "severity_level": severity,
                "source_document": doc["filename"],
                "full_sop_text": block
            }
            
    return {
        "found": False,
        "error_code": clean_code,
        "message": f"No specific Standard Operating Procedure found in manuals for error code {clean_code}."
    }


def search_manuals_by_keyword(query: str, manuals_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Performs keyword/semantic text search across all technical manual documents.
    """
    docs = _load_all_manual_texts(manuals_dir)
    results = []
    keywords = [k.lower() for k in query.split() if len(k) > 2]
    
    for doc in docs:
        paragraphs = doc["content"].split("\n\n")
        for p in paragraphs:
            score = sum(1 for kw in keywords if kw in p.lower())
            if score > 0:
                results.append({
                    "score": score,
                    "source": doc["filename"],
                    "excerpt": p.strip()
                })
                
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:3]


if __name__ == "__main__":
    print("Testing Agent 2 Tool:")
    res = search_manual_by_error_code("E-201")
    print("Found SOP:", res.get("sop_name"))
    print("Required Parts:", res.get("required_parts"))
