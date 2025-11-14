import os
import json
from typing import Dict, Any

# --- Imports MODIFIÉS ---
from orchestrator.state import AgentState
from config import llm
from langchain_core.messages import SystemMessage, HumanMessage

# NOUS IMPORTONS NOS FONCTIONS LOCALES DIRECTEMENT DEPUIS MCP_SERVER
import mcp_server as weather_tools

# --- Configuration de l'Agent ---
WEATHER_AGENT_PROMPT = """
Vous êtes un agent expert en météo. Votre seul travail est de convertir une sous-tâche en un appel d'outil JSON.
Vous ne répondez qu'avec du JSON.

Vous connaissez les outils suivants :
- `get_current_weather(city: str)`: Obtient la météo actuelle pour une ville.
- `get_forecast(city: str, days: int)`: Obtient les prévisions météo pour 1 à 5 jours.

### Tâche
Convertissez la "sous-tâche" suivante en un appel d'outil JSON.

**Exemple 1 :**
Sous-tâche: "Vérifier la météo pour 'après-demain' (dans 2 jours). Retourner 'PLUIE' s'il pleut, sinon 'PAS DE PLUIE'."
Réponse JSON:
```json
{
  "tool_name": "get_forecast",
  "params": {
    "city": "Tunis", 
    "days": 2
  }
}
"""

async def weather_agent_node(state: AgentState) -> Dict[str, Any]: 
    """ C'est le nœud (node) de l'agent météo. """ 
    print("--- NŒUD: AGENT MÉTÉO (Local) ---")
    current_step_index = state["current_step_index"]
    current_step_data = state["plan"][current_step_index]
    sub_task = current_step_data["sub_task"]
    step_num = current_step_data["step"]

    print(f"Étape {step_num}: Exécution de la sous-tâche: {sub_task}")

    messages = [
        SystemMessage(content=WEATHER_AGENT_PROMPT),
        HumanMessage(content=f"Sous-tâche: \"{sub_task}\"")
    ]
    response = await llm.ainvoke(messages)

    result = {}
    try:
        tool_call_json = json.loads(response.content.strip().lstrip("```json").rstrip("```"))
        tool_name = tool_call_json["tool_name"]
        params = tool_call_json.get("params", {})
        
        # --- APPEL LOCAL DE L'OUTIL ---
        print(f"Agent Météo: Appel LOCAL de l'outil '{tool_name}' avec {params}")
        
        if hasattr(weather_tools, tool_name):
            function_to_call = getattr(weather_tools, tool_name)
            result = function_to_call(**params)
        else:
            print(f"Erreur: L'outil '{tool_name}' n'a pas été trouvé dans mcp_server.py")
            result = {"error": f"Outil inconnu: {tool_name}"}

        # --- Logique spéciale ---
        if "Vérifier la météo pour 'après-demain'" in sub_task and isinstance(result, dict) and "forecast" in result:
            if any("rain" in item["description"].lower() for item in result["forecast"]):
                result = "PLUIE"
            else:
                result = "PAS DE PLUIE"
        # --- Fin de la logique ---

    except Exception as e:
        print(f"Erreur de l'agent météo: {e}")
        result = {"error": f"L'agent météo a échoué: {str(e)}"}

    step_results = state["step_results"]
    step_results[step_num] = result

    return {
        "step_results": step_results,
        "current_step_index": current_step_index + 1
    }