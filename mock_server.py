from fastapi import FastAPI, Query
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel
from datetime import datetime
import unicodedata

app = FastAPI(title="BuildMore Mock API", description="Mock server for AI Agent Tools")

def remove_accents(input_str: str) -> str:
    nfkd_form = unicodedata.normalize('NFKD', input_str)
    return "".join([c for c in nfkd_form if not unicodedata.combining(c)]).lower()

# ==========================================
# 1. Enums & Schemas
# ==========================================
class DocQueryCategory(str, Enum):
    ALL = "ALL"
    MISSING = "MISSING"
    EXPIRING = "EXPIRING"

# ==========================================
# 2. Mock Database
# ==========================================
MOCK_ALLOCATIONS = [
    {
        "personnel_id": "P001",
        "personnel_name": "Michael Smith",
        "skills": ["Electrician", "Maintenance"],
        "site_id": "S001",
        "site_name": "Landmark 81",
        "assignment_date_from": "2026-05-20",
        "assignment_date_to": "2026-05-25",
        "is_available": False,
        "note": "Gather early at gate 2 for orientation."
    },
    {
        "personnel_id": "P002",
        "personnel_name": "Robert Johnson",
        "skills": ["Mason", "Formwork"],
        "site_id": "S002",
        "site_name": "Metro Ben Thanh",
        "assignment_date_from": "2026-05-21",
        "assignment_date_to": "2026-05-21",
        "is_available": False,
        "note": ""
    },
    {
        "personnel_id": "P005",
        "personnel_name": "David Chen",
        "skills": ["Crane Operator", "Heavy Machinery"],
        "site_id": "S003",
        "site_name": "Long Thanh Airport",
        "assignment_date_from": "2026-05-15",
        "assignment_date_to": "2026-06-15",
        "is_available": False,
        "note": "Night shift only (22:00 - 06:00)."
    },
    {
        "personnel_id": "P006",
        "personnel_name": "Emily Nguyen",
        "skills": ["Site Engineer", "AutoCAD", "Surveying"],
        "site_id": "S004",
        "site_name": "Thu Thiem Bridge",
        "assignment_date_from": "2026-05-22",
        "assignment_date_to": "2026-05-28",
        "is_available": False,
        "note": "Bring the updated blueprint v2.4."
    },
    {
        "personnel_id": "P007",
        "personnel_name": "James Wilson",
        "skills": ["Scaffolding", "Working at Height"],
        "site_id": "S001",
        "site_name": "Landmark 81",
        "assignment_date_from": "2026-05-22",
        "assignment_date_to": "2026-05-22",
        "is_available": False,
        "note": "Assist block B zone 3."
    }
]

MOCK_FREE_RESOURCES = [
    {
        "personnel_id": "P003",
        "personnel_name": "William Davis",
        "department": "Construction",
        "skills": ["3G Welder", "Mechanic"],
        "available_from": "2026-05-22",
        "available_to": "2026-05-30"
    },
    {
        "personnel_id": "P004",
        "personnel_name": "Sarah Wilson",
        "department": "Safety",
        "skills": ["HSE Supervisor", "First Aid"],
        "available_from": "2026-05-21",
        "available_to": "2026-06-01"
    },
    {
        "personnel_id": "P008",
        "personnel_name": "Thomas Anderson",
        "department": "MEP",
        "skills": ["Plumber", "Pipe Fitter"],
        "available_from": "2026-05-23",
        "available_to": "2026-05-25"
    },
    {
        "personnel_id": "P009",
        "personnel_name": "Linda Martinez",
        "department": "QA/QC",
        "skills": ["Quality Inspector", "Concrete Testing"],
        "available_from": "2026-05-24",
        "available_to": "2026-06-10"
    }
]

MOCK_SAFETY_DOCS = [
    {
        "document_id": "D101",
        "site_name": "Landmark 81",
        "contractor_name": "Hoa Binh Construction Company",
        "document_type": "Working at Height Permit",
        "status": "MISSING",
        "due_date": "2026-05-25",
        "required_flag": True
    },
    {
        "document_id": "D102",
        "site_name": "Metro Ben Thanh",
        "contractor_name": "Hung Thinh MEP Subcontractor",
        "document_type": "Crane Inspection Certificate",
        "status": "EXPIRING",
        "expire_date": "2026-05-23",
        "days_remaining": 2
    },
    {
        "document_id": "D103",
        "site_name": "Long Thanh Airport",
        "contractor_name": "Coteccons",
        "document_type": "Environmental Impact Report",
        "status": "MISSING",
        "due_date": "2026-05-20",  # Overdue
        "required_flag": True
    },
    {
        "document_id": "D104",
        "site_name": "Thu Thiem Bridge",
        "contractor_name": "Delta Group",
        "document_type": "Electrical Safety Training Log",
        "status": "EXPIRING",
        "expire_date": "2026-05-25",
        "days_remaining": 4
    },
    {
        "document_id": "D105",
        "site_name": "Landmark 81",
        "contractor_name": "An Phong Construction",
        "document_type": "Worker Insurance Policy",
        "status": "MISSING",
        "due_date": "2026-05-28",
        "required_flag": False
    }
]

MOCK_DOC_DETAILS = {
    "Working at Height Permit": {
        "document_id": "D101",
        "document_name": "Working at Height Permit - Hoa Binh",
        "site_name": "Landmark 81",
        "contractor_name": "Hoa Binh Construction Company",
        "submission_status": "REJECTED",
        "approval_status": "NEED_REVISION",
        "ai_summary_hint": "Document rejected twice. Main error: Missing Project Manager's signature and worker's medical certificate expired.",
        "latest_reviews": [
            {"action_by": "HSE Supervisor", "action_at": "2026-05-20", "comment": "Request to add PM's signature."},
            {"action_by": "Site Manager", "action_at": "2026-05-18", "comment": "Worker's medical certificate is 6 months overdue."}
        ]
    },
    "Crane Inspection Certificate": {
        "document_id": "D102",
        "document_name": "Crane Inspection Certificate - Tower Crane 03",
        "site_name": "Metro Ben Thanh",
        "contractor_name": "Hung Thinh MEP Subcontractor",
        "submission_status": "SUBMITTED",
        "approval_status": "APPROVED",
        "ai_summary_hint": "Currently approved but expiring in 2 days. Needs immediate renewal from a third-party inspector.",
        "latest_reviews": [
            {"action_by": "Equipment Manager", "action_at": "2025-11-23", "comment": "Approved for 6 months."}
        ]
    },
    "Environmental Impact Report": {
        "document_id": "D103",
        "document_name": "Q2 Environmental Impact Report - Coteccons",
        "site_name": "Long Thanh Airport",
        "contractor_name": "Coteccons",
        "submission_status": "NOT_SUBMITTED",
        "approval_status": "PENDING",
        "ai_summary_hint": "This document is overdue by a few days. The contractor has not uploaded any files yet.",
        "latest_reviews": []
    },
    "Electrical Safety Training Log": {
        "document_id": "D104",
        "document_name": "Monthly Electrical Safety Training Log",
        "site_name": "Thu Thiem Bridge",
        "contractor_name": "Delta Group",
        "submission_status": "REJECTED",
        "approval_status": "NEED_REVISION",
        "ai_summary_hint": "Rejected because 3 electricians are missing from the attendance sheet.",
        "latest_reviews": [
            {"action_by": "Safety Auditor", "action_at": "2026-05-19", "comment": "Attendance sheet incomplete. Missing signatures for workers: Tuan, Hai, and Minh."}
        ]
    }
}
# ==========================================
# 3. Endpoints for Problem 1: Personnel
# ==========================================
@app.get("/api/personnel/allocations")
async def get_allocations(
    site_name: Optional[str] = Query(None, description="Site name"),
    personnel_name: Optional[str] = Query(None, description="Personnel name"),
    date: Optional[str] = Query(None, description="Date to query (YYYY-MM-DD)")
):
    """Get the allocation list or current location of personnel"""
    results = MOCK_ALLOCATIONS
    
    if site_name:
        results = [r for r in results if remove_accents(site_name) in remove_accents(r["site_name"])]
    if personnel_name:
        results = [r for r in results if remove_accents(personnel_name) in remove_accents(r["personnel_name"])]
        
    return {"status": "success", "data": results}

@app.get("/api/personnel/free-resources")
async def get_free_resources(
    skill: Optional[str] = Query(None, description="Required skill/role (e.g., Electrician)"),
    time_from: Optional[str] = Query(None, description="From date"),
    time_to: Optional[str] = Query(None, description="To date")
):
    """Lookup available (free) personnel"""
    results = MOCK_FREE_RESOURCES
    
    if skill:
        # Check if the keyword exists in the skills array
        results = [r for r in results if any(remove_accents(skill) in remove_accents(s) for s in r["skills"])]
        
    return {"status": "success", "data": results}

# ==========================================
# 4. Endpoints for Problem 2: Site & Project Docs
# ==========================================
@app.get("/api/docs")
async def search_site_docs(
    query_category: DocQueryCategory = Query(..., description="Query category: ALL, MISSING, EXPIRING"),
    site_name: Optional[str] = Query(None, description="Site name"),
    contractor_name: Optional[str] = Query(None, description="Contractor name")
):
    """Search site documents based on status"""
    results = MOCK_SAFETY_DOCS
    
    if site_name:
        results = [r for r in results if remove_accents(site_name) in remove_accents(r["site_name"])]
    if contractor_name:
        results = [r for r in results if remove_accents(contractor_name) in remove_accents(r["contractor_name"])]
        
    if query_category != DocQueryCategory.ALL:
        results = [r for r in results if r["status"] == query_category.value]
        
    return {"status": "success", "data": results}

@app.get("/api/docs/details")
async def get_doc_details(
    document_name: str = Query(..., description="Document name or ID"),
    site_name: Optional[str] = Query(None, description="Site name")
):
    """Get details and review history of a document (includes AI hint)"""
    # Handle fuzzy search in the mock dictionary
    for doc_key, details in MOCK_DOC_DETAILS.items():
        if remove_accents(document_name) in remove_accents(doc_key):
            if site_name and remove_accents(site_name) not in remove_accents(details["site_name"]):
                continue
            return {"status": "success", "data": details}
            
    return {"status": "error", "message": "Document not found"}
