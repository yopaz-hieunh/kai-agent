import requests
from typing import Optional
from langchain_core.tools import tool

import os

API_BASE_URL = os.getenv("MOCK_SERVER_URL", "http://127.0.0.1:8001")

@tool
def get_document_permit_status(site_name: str) -> str:
    """Get the overall document and permit compliance status for a specific site name."""
    try:
        # Search site docs for this site
        resp = requests.get(f"{API_BASE_URL}/api/docs", params={"query_category": "ALL", "site_name": site_name}, timeout=5)
        if resp.status_code == 200:
            docs = resp.json().get("data", [])
            if not docs:
                return f"No document permit status found for site matching '{site_name}'."
            
            # Count statuses
            missing = [d for d in docs if d["status"] == "MISSING"]
            expiring = [d for d in docs if d["status"] == "EXPIRING"]
            
            # Extract actual site name
            actual_site = docs[0]["site_name"]
            
            summary = f"Document status summary for site '{actual_site}':\n"
            summary += f"- Total active documents/permits: {len(docs)}\n"
            summary += f"- Missing documents: {len(missing)}\n"
            summary += f"- Expiring documents: {len(expiring)}\n"
            
            if missing or expiring:
                summary += "Status: NEED ATTENTION. Some files or permits are missing or expiring."
            else:
                summary += "Status: OK. All checked documents are active."
            return summary
    except Exception as e:
        return f"Error connecting to document API: {str(e)}"

    return f"No documents found for site matching '{site_name}'."

@tool
def get_site_documents(
    query_category: str = "ALL",
    site_name: Optional[str] = None,
    contractor_name: Optional[str] = None
) -> str:
    """Get the list of site documents, files, and permits. You can filter by category ('ALL', 'MISSING', 'EXPIRING'), site name, or contractor name."""
    params = {"query_category": query_category}
    if site_name:
        params["site_name"] = site_name
    if contractor_name:
        params["contractor_name"] = contractor_name

    try:
        resp = requests.get(f"{API_BASE_URL}/api/docs", params=params, timeout=5)
        if resp.status_code == 200:
            docs = resp.json().get("data", [])
            if not docs:
                filters = []
                if site_name: filters.append(f"site '{site_name}'")
                if contractor_name: filters.append(f"contractor '{contractor_name}'")
                filters_str = f" for {' and '.join(filters)}" if filters else ""
                return f"No {query_category.lower()} documents found{filters_str}."
            
            lines = [f"Site Documents ({query_category} status):"]
            for d in docs:
                extra = ""
                if "days_remaining" in d:
                    extra = f" (Expiring in {d['days_remaining']} days on {d['expire_date']})"
                elif "due_date" in d:
                    extra = f" (Due on {d['due_date']})"
                
                lines.append(
                    f"- ID: {d['document_id']}, Type: {d['document_type']}, "
                    f"Site: {d['site_name']}, Contractor: {d['contractor_name']}, "
                    f"Status: {d['status']}{extra}"
                )
            return "\n".join(lines)
    except Exception as e:
        return f"Error connecting to document API: {str(e)}"

@tool
def get_document_rejection_reason(document_name: str, site_name: Optional[str] = None) -> str:
    """Get details, review comments, signatures, and reasons why a specific document or permit was rejected or requires revision."""
    try:
        params = {"document_name": document_name}
        if site_name:
            params["site_name"] = site_name
            
        resp = requests.get(f"{API_BASE_URL}/api/docs/details", params=params, timeout=5)
        if resp.status_code == 200:
            res_data = resp.json()
            if res_data.get("status") == "error":
                return f"No document details found matching '{document_name}'."
            
            data = res_data.get("data", {})
            reviews = data.get("latest_reviews", [])
            reviews_str = ""
            if reviews:
                reviews_lines = [f"  * {rev['action_by']} at {rev['action_at']}: {rev['comment']}" for rev in reviews]
                reviews_str = "\n" + "\n".join(reviews_lines)
            else:
                reviews_str = " None"
                
            return (
                f"Document details for '{data['document_name']}':\n"
                f"- Document ID: {data['document_id']}\n"
                f"- Site: {data['site_name']}\n"
                f"- Contractor: {data['contractor_name']}\n"
                f"- Submission: {data['submission_status']}\n"
                f"- Approval: {data['approval_status']}\n"
                f"- Review Comment / Summary: {data['ai_summary_hint']}\n"
                f"- Latest Reviews:{reviews_str}"
            )
    except Exception as e:
        return f"Error connecting to document API: {str(e)}"

    return f"No document found matching '{document_name}'."

doc_tools = [
    get_document_permit_status,
    get_site_documents,
    get_document_rejection_reason
]
