# Fichier: agents/crud_agent.py

import json
from typing import Dict, Any
from datetime import datetime, timedelta

# --- Imports MODIFIÉS ---
# Nous n'importons plus RemoteMCPClient ou MCP_SERVER_URL
from orchestrator.state import AgentState  # Importe l'état depuis state.py
from config import llm                     # Importe le LLM depuis config.py
from langchain_core.messages import SystemMessage, HumanMessage

# NOUS IMPORTONS NOS FONCTIONS LOCALES DIRECTEMENT DEPUIS MCP_SERVER
import mcp_server as crud_tools

# --- Configuration de l'Agent ---
CRUD_AGENT_PROMPT = """
Vous êtes un agent expert en gestion de base de données RH (CRUD).
Votre seul travail est de convertir une sous-tâche en un appel d'outil JSON.
Vous ne répondez qu'avec du JSON.

Vous connaissez les outils suivants :
- `create_employee(first_name: str, last_name: str, email: str, department: str, role: str)`
- `list_employees()`
- `get_employee(employee_id: int)`
- `record_absence(employee_id: int, absence_date: str, reason: str)`
- `list_absences(employee_id: int = None)`
- `create_leave_request(employee_id: int, start_date: str, end_date: str, leave_type: str)`
- `list_leave_requests(employee_id: int = None, status: str = None)`
- `update_leave_request_status(request_id: int, new_status: str)`

### Tâche
Convertissez la "sous-tâche" suivante en un appel d'outil JSON. Vous devez déduire les paramètres.
Si une date est mentionnée (ex: 'après-demain'), vous recevrez la date d'aujourd'hui dans le contexte.

**Exemple 1 :**
Contexte: "Aujourd'hui est le 2025-11-04."
Sous-tâche: "Créer une demande de congé pour 'après-demain' (dans 2 jours) pour l'employé 123."
Réponse JSON:
```json
{
  "tool_name": "create_leave_request",
  "params": {
    "employee_id": 123,
    "start_date": "06-11-2025", 
    "end_date": "06-11-2025",
    "leave_type": "Personnel"
  }
}
"""

def get_relative_date(text: str) -> str: 
    """Aide l'agent à calculer les dates comme 'après-demain'.""" 
    today = datetime.now() 
    # Utilise la date actuelle 
    if "après-demain" in text: return (today + timedelta(days=2)).strftime("%d-%m-%Y") 
    if "demain" in text: return (today + timedelta(days=1)).strftime("%d-%m-%Y") 
    return today.strftime("%d-%m-%Y")

async def crud_agent_node(state: AgentState) -> Dict[str, Any]: 
    """ C'est le nœud (node) de l'agent CRUD. """ 
    print("--- NŒUD: AGENT CRUD (Local) ---")
    current_step_index = state["current_step_index"]
    current_step_data = state["plan"][current_step_index]
    sub_task = current_step_data["sub_task"]
    step_num = current_step_data["step"]

    print(f"Étape {step_num}: Exécution de la sous-tâche: {sub_task}")

    today_str = datetime.now().strftime("%d-%m-%Y")
    prompt_context = f"Contexte: Aujourd'hui est le {today_str}.\n\n"

    messages = [
        SystemMessage(content=CRUD_AGENT_PROMPT),
        HumanMessage(content=prompt_context + f"Sous-tâche: \"{sub_task}\"")
    ]
    response = await llm.ainvoke(messages)

    result = {}
    try:
        tool_call_json = json.loads(response.content.strip().lstrip("```json").rstrip("```"))
        tool_name = tool_call_json["tool_name"]
        params = tool_call_json.get("params", {})

        # --- APPEL LOCAL DE L'OUTIL ---
        print(f"Agent CRUD: Appel LOCAL de l'outil '{tool_name}' avec {params}")
        
        if hasattr(crud_tools, tool_name):
            function_to_call = getattr(crud_tools, tool_name)
            # Pas besoin de 'await' car nos fonctions sont synchrones
            result = function_to_call(**params)
        else:
            print(f"Erreur: L'outil '{tool_name}' n'a pas été trouvé dans mcp_server.py")
            result = {"error": f"Outil inconnu: {tool_name}"}

    except Exception as e:
        print(f"Erreur de l'agent CRUD: {e}")
        result = {"error": f"L'agent CRUD a échoué: {str(e)}"}

    step_results = state["step_results"]
    step_results[step_num] = result

    return {
        "step_results": step_results,
        "current_step_index": current_step_index + 1
    }