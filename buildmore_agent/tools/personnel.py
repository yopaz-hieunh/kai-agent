import requests
from typing import Optional
from langchain_core.tools import tool

import os

API_BASE_URL = os.getenv("MOCK_SERVER_URL", "http://127.0.0.1:8001")

@tool
def get_personnel_availability(name: str) -> str:
    """Get the personnel availability and status for a given person's name by querying the allocations and free resources database."""
    # 1. Try allocations
    try:
        resp = requests.get(f"{API_BASE_URL}/api/personnel/allocations", params={"personnel_name": name}, timeout=5)
        if resp.status_code == 200:
            allocations = resp.json().get("data", [])
            if allocations:
                lines = []
                for item in allocations:
                    status_str = "Available" if item["is_available"] else "Allocated/Busy"
                    lines.append(
                        f"{item['personnel_name']} (ID: {item['personnel_id']}) is currently {status_str} on site '{item['site_name']}' "
                        f"from {item['assignment_date_from']} to {item['assignment_date_to']}."
                    )
                return "\n".join(lines)
    except Exception as e:
        pass

    # 2. Try free resources
    try:
        resp = requests.get(f"{API_BASE_URL}/api/personnel/free-resources", timeout=5)
        if resp.status_code == 200:
            free_res = resp.json().get("data", [])
            # Fuzzy match name
            matched = [r for r in free_res if name.lower() in r["personnel_name"].lower()]
            if matched:
                lines = []
                for item in matched:
                    lines.append(
                        f"{item['personnel_name']} (ID: {item['personnel_id']}) is a FREE resource (Available). "
                        f"Department: {item['department']}, Available from {item['available_from']} to {item['available_to']}."
                    )
                return "\n".join(lines)
    except Exception as e:
        pass

    return f"No personnel found matching name '{name}'."

@tool
def get_personnel_schedule(name: str) -> str:
    """Get the work schedule and assignment notes for a given person's name."""
    try:
        resp = requests.get(f"{API_BASE_URL}/api/personnel/allocations", params={"personnel_name": name}, timeout=5)
        if resp.status_code == 200:
            allocations = resp.json().get("data", [])
            if allocations:
                lines = []
                for item in allocations:
                    note_str = f" Note: {item['note']}" if item["note"] else ""
                    lines.append(
                        f"Schedule for {item['personnel_name']}: Assigned to site '{item['site_name']}' "
                        f"from {item['assignment_date_from']} to {item['assignment_date_to']}.{note_str}"
                    )
                return "\n".join(lines)
    except Exception as e:
        pass

    # Try free resources
    try:
        resp = requests.get(f"{API_BASE_URL}/api/personnel/free-resources", timeout=5)
        if resp.status_code == 200:
            free_res = resp.json().get("data", [])
            matched = [r for r in free_res if name.lower() in r["personnel_name"].lower()]
            if matched:
                lines = []
                for item in matched:
                    lines.append(
                        f"Schedule for free resource {item['personnel_name']}: Available for dispatch "
                        f"from {item['available_from']} to {item['available_to']}."
                    )
                return "\n".join(lines)
    except Exception as e:
        pass

    return f"No schedule found for personnel matching '{name}'."

@tool
def get_personnel_site_allocation(name: str) -> str:
    """Get the assigned construction site allocation for a given person's name."""
    try:
        resp = requests.get(f"{API_BASE_URL}/api/personnel/allocations", params={"personnel_name": name}, timeout=5)
        if resp.status_code == 200:
            allocations = resp.json().get("data", [])
            if allocations:
                lines = []
                for item in allocations:
                    lines.append(
                        f"{item['personnel_name']} is currently allocated to site '{item['site_name']}' (Site ID: {item['site_id']}) "
                        f"from {item['assignment_date_from']} to {item['assignment_date_to']}."
                    )
                return "\n".join(lines)
    except Exception as e:
        pass

    # Try free resources
    try:
        resp = requests.get(f"{API_BASE_URL}/api/personnel/free-resources", timeout=5)
        if resp.status_code == 200:
            free_res = resp.json().get("data", [])
            matched = [r for r in free_res if name.lower() in r["personnel_name"].lower()]
            if matched:
                return f"{matched[0]['personnel_name']} is currently UNALLOCATED (Free Resource)."
    except Exception as e:
        pass

    return f"No site allocation found for personnel matching '{name}'."

@tool
def get_free_resources(skill: Optional[str] = None, time_from: Optional[str] = None, time_to: Optional[str] = None) -> str:
    """Lookup available (free) personnel resources. You can filter by required skill/role (e.g. Electrician, HSE Supervisor, Plumber, QA/QC) or date range."""
    params = {}
    if skill:
        params["skill"] = skill
    if time_from:
        params["time_from"] = time_from
    if time_to:
        params["time_to"] = time_to

    try:
        resp = requests.get(f"{API_BASE_URL}/api/personnel/free-resources", params=params, timeout=5)
        if resp.status_code == 200:
            data = resp.json().get("data", [])
            if not data:
                return "No free resources found matching the specified criteria."
            lines = []
            for item in data:
                lines.append(
                    f"- ID: {item['personnel_id']}, Name: {item['personnel_name']}, "
                    f"Department: {item['department']}, Skills: {', '.join(item['skills'])}, "
                    f"Available: {item['available_from']} to {item['available_to']}"
                )
            return "Free/Available Personnel Resources:\n" + "\n".join(lines)
    except Exception as e:
        return f"Error connecting to personnel API: {str(e)}"

@tool
def get_personnel_allocations(
    site_name: Optional[str] = None,
    personnel_name: Optional[str] = None,
    date: Optional[str] = None
) -> str:
    """Get the current personnel allocations. You can filter by site name, personnel name, or date (YYYY-MM-DD) to see who is assigned where."""
    params = {}
    if site_name:
        params["site_name"] = site_name
    if personnel_name:
        params["personnel_name"] = personnel_name
    if date:
        params["date"] = date

    try:
        resp = requests.get(f"{API_BASE_URL}/api/personnel/allocations", params=params, timeout=5)
        if resp.status_code == 200:
            data = resp.json().get("data", [])
            if not data:
                return "No allocations found matching the specified criteria."
            lines = []
            for item in data:
                status_str = "Available" if item.get("is_available") else "Allocated/Busy"
                note_str = f" (Note: {item['note']})" if item.get("note") else ""
                lines.append(
                    f"- Name: {item['personnel_name']} (ID: {item['personnel_id']}), "
                    f"Skills: {', '.join(item['skills'])}, Site: {item['site_name']} (ID: {item['site_id']}), "
                    f"Assigned: {item['assignment_date_from']} to {item['assignment_date_to']}, "
                    f"Status: {status_str}{note_str}"
                )
            return "Personnel Allocations:\n" + "\n".join(lines)
    except Exception as e:
        return f"Error connecting to personnel API: {str(e)}"

personnel_tools = [
    get_personnel_availability,
    get_personnel_schedule,
    get_personnel_site_allocation,
    get_free_resources,
    get_personnel_allocations
]
