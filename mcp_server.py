# Fichier: mcp_server.py
# (Maintenant une bibliothèque d'outils LOCALE)

import os
import requests
from datetime import datetime
from typing import List, Dict, Any

# Pas besoin de mcp.server, mais nous avons besoin des fonctions de db
from db import session, Employee, Absence, LeaveRequest

# Nous supprimons :
# from mcp.server.fastmcp import FastMCP
# mcp = FastMCP(APP_NAME)
# Et nous supprimons tous les décorateurs @mcp.tool()

# ===== CRUD TOOLS (Fonctions Python normales) =====

def create_employee(
    first_name: str,
    last_name: str,
    email: str,
    department: str = None,
    role: str = None
) -> Dict[str, Any]:
    if session.query(Employee).filter(Employee.email == email).first():
        return {"error": "Employee with this email already exists"}
    else:
        emp = Employee(
            first_name=first_name,
            last_name=last_name,
            email=email,
            department=department,
            role=role
        )
        session.add(emp)
        session.commit()
        session.refresh(emp)
        return {
            "id": emp.id,
            "first_name": emp.first_name,
            "last_name": emp.last_name,
            "email": emp.email,
            "department": emp.department,
            "role": emp.role
        }

def list_employees() -> List[Dict[str, Any]]:
    return [
        {
            "id": e.id,
            "first_name": e.first_name,
            "last_name": e.last_name,
            "email": e.email,
            "department": e.department,
            "role": e.role
        }
        for e in session.query(Employee).all()
    ]

def get_employee(employee_id: int) -> Dict[str, Any]:
    emp = session.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        return {"error": f"Employee {employee_id} not found"}
    return {
        "id": emp.id,
        "first_name": emp.first_name,
        "last_name": emp.last_name,
        "email": emp.email,
        "department": emp.department,
        "role": emp.role
    }

def record_absence(employee_id: int, absence_date: str, reason: str = None, note: str = None) -> Dict[str, Any]:
    try:
        parsed_date = datetime.strptime(absence_date, "%d-%m-%Y").date()
    except ValueError:
        return {"error": "Invalid date format. Use DD-MM-YYYY"}
    absc = Absence(employee_id=employee_id, date=parsed_date, reason=reason, note=note)
    session.add(absc)
    session.commit()
    session.refresh(absc)
    return {
        "id": absc.id,
        "employee_id": absc.employee_id,
        "date": str(absc.date),
        "reason": absc.reason,
        "note": absc.note
    }

def list_absences(employee_id: int = None) -> List[Dict[str, Any]]:
    query = session.query(Absence)
    if employee_id:
        query = query.filter(Absence.employee_id == employee_id)
    return [
        {
            "id": a.id,
            "employee_id": a.employee_id,
            "date": str(a.date),
            "reason": a.reason,
            "note": a.note
        }
        for a in query.all()
    ]

def create_leave_request(employee_id: int, start_date: str, end_date: str, leave_type: str, note: str = None) -> Dict[str, Any]:
    try:
        parsed_start = datetime.strptime(start_date, "%d-%m-%Y").date()
        parsed_end = datetime.strptime(end_date, "%d-%m-%Y").date()
    except ValueError:
        return {"error": "Invalid date format. Use DD-MM-YYYY"}
    leave = LeaveRequest(employee_id=employee_id, start_date=parsed_start, end_date=parsed_end, type=leave_type, status="pending", note=note)
    session.add(leave)
    session.commit()
    session.refresh(leave)
    return {
        "id": leave.id,
        "employee_id": leave.employee_id,
        "start_date": str(leave.start_date),
        "end_date": str(leave.end_date),
        "type": leave.type,
        "status": leave.status,
        "note": leave.note
    }

def list_leave_requests(employee_id: int = None, status: str = None) -> List[Dict[str, Any]]:
    query = session.query(LeaveRequest)
    if employee_id:
        query = query.filter(LeaveRequest.employee_id == employee_id)
    if status:
        query = query.filter(LeaveRequest.status == status)
    return [
        {
            "id": l.id,
            "employee_id": l.employee_id,
            "start_date": str(l.start_date),
            "end_date": str(l.end_date),
            "type": l.type,
            "status": l.status,
            "note": l.note
        }
        for l in query.all()
    ]

def update_leave_request_status(request_id: int, new_status: str) -> Dict[str, Any]:
    leave = session.query(LeaveRequest).filter(LeaveRequest.id == request_id).first()
    if not leave:
        return {"error": f"Leave request {request_id} not found"}
    if new_status not in ["pending", "approved", "rejected"]:
        return {"error": "Status must be: pending, approved, or rejected"}
    leave.status = new_status
    session.commit()
    return {
        "id": leave.id,
        "employee_id": leave.employee_id,
        "status": leave.status,
        "message": f"Status updated to {new_status}"
    }

# ===== WEATHER TOOLS (Fonctions Python normales) =====

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")

def get_current_weather(city: str) -> Dict[str, Any]:
    if not OPENWEATHER_API_KEY:
        return {"error": "OPENWEATHER_API_KEY not configured"}
    url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={OPENWEATHER_API_KEY}&units=metric"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code != 200:
            return {"error": r.json()}
        data = r.json()
        return {
            "city": city,
            "temperature": data["main"]["temp"],
            "feels_like": data["main"]["feels_like"],
            "humidity": data["main"]["humidity"],
            "description": data["weather"][0]["description"],
            "wind_speed": data["wind"]["speed"]
        }
    except requests.RequestException as e:
        return {"error": f"API request failed: {str(e)}"}

def get_forecast(city: str, days: int = 3) -> Dict[str, Any]:
    if not OPENWEATHER_API_KEY:
        return {"error": "OPENWEATHER_API_KEY not configured"}
    if days < 1 or days > 5:
        return {"error": "Days must be between 1 and 5"}
    url = f"http://api.openweathermap.org/data/2.5/forecast?q={city}&appid={OPENWEATHER_API_KEY}&units=metric"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code != 200:
            return {"error": r.json()}
        data = r.json()
        forecast = []
        num_entries = days * 8
        for item in data["list"][:num_entries]:
            forecast.append({
                "datetime": item["dt_txt"],
                "temp": item["main"]["temp"],
                "feels_like": item["main"]["feels_like"],
                "humidity": item["main"]["humidity"],
                "description": item["weather"][0]["description"]
            })
        return {
            "city": city,
            "forecast": forecast
        }
    except requests.RequestException as e:
        return {"error": f"API request failed: {str(e)}"}

