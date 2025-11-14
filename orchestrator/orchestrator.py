# Fichier: orchestrator/orchestrator.py
# Ce fichier unique contient TOUTE la logique de l'orchestrateur, y compris l'état.

import os
import json
import asyncio
from typing import TypedDict, List, Dict, Any

# --- Imports de LangChain/LangGraph ---
from langgraph.graph import StateGraph, END
from langchain_core.messages import SystemMessage, HumanMessage

from langchain_google_genai import ChatGoogleGenerativeAI
from .state import AgentState                
from config import load_dotenv
from agents.weather_agent import weather_agent_node
from agents.crud_agent import crud_agent_node

load_dotenv()

llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0, google_api_key=os.getenv("GEMINI_API_KEY"))


# --- 3. LES PROMPTS SYSTÈME (Cerveaux des Nœuds) ---

PLANNER_PROMPT = """
Vous êtes un planificateur (Orchestrateur) expert. Votre unique mission est d'analyser une requête utilisateur complexe et de la décomposer en un plan d'action au format JSON.

Vous ne connaissez pas les outils, mais vous connaissez les **capacités** de vos agents :

1.  **`CRUDagent`**: Gère la base de données (Employés, absences, congés). Capable de créer, lire, lister, et mettre à jour.
2.  **`WeatherAgent`**: Gère la météo (actuelle et prévisions jusqu'à 5 jours).

### Votre Tâche
Analysez la requête et créez un plan d'action étape par étape sous forme de **liste JSON**. Chaque étape DOIT être un objet JSON avec :

1.  `step` : Un numéro d'étape (commençant à 1).
2.  `agent` : Le nom de l'agent (`CRUDagent` ou `WeatherAgent`).
3.  `sub_task` : La sous-requête **spécifique** en langage naturel pour cet agent, qui l'instruit sur ce qu'il doit découvrir ou faire.
4.  `depends_on` : (Optionnel) Le numéro de `step` d'une étape précédente dont dépend cette étape.
5.  `condition` : (Optionnel) La condition en langage naturel sur la *sortie* de l'étape `depends_on` pour que cette étape s'exécute.

### Format de Sortie OBLIGATOIRE
Votre réponse doit être **UNIQUEMENT** un bloc de code JSON valide. Ne dites rien d'autre.

### Exemples
**Requête :** "Je veux poser un congé pour après-demain, mais seulement s'il pleut."
```json
[
  {
    "step": 1,
    "agent": "WeatherAgent",
    "sub_task": "Vérifier la météo pour 'après-demain' (dans 2 jours). Retourner 'PLUIE' s'il pleut, sinon 'PAS DE PLUIE'."
  },
  {
    "step": 2,
    "agent": "CRUDagent",
    "sub_task": "Créer une demande de congé pour 'après-demain' (dans 2 jours) pour l'employé 123.",
    "depends_on": 1,
    "condition": "La sortie de l'étape 1 doit être 'PLUIE'."
  }
]
"""
RESPONSE_PROMPT = """ Vous êtes un assistant IA de synthèse. Votre travail consiste à formuler une réponse finale en langage naturel à l'utilisateur.

Vous recevrez :

La Requête Originale de l'utilisateur.

Un Dictionnaire des Résultats des étapes d'exécution des agents (clé = étape, valeur = résultat).

Formulez une réponse claire et concise qui répond directement à la requête de l'utilisateur en vous basant sur les résultats. Si une étape a été sautée à cause d'une condition non remplie, mentionnez-le.

Exemple 1 : Requête Originale: "Je veux poser un congé pour après-demain, mais seulement s'il pleut." Résultats: {1: "PLUIE", 2: {"status": "SUCCES", "message": "Congé créé ID 46"}} Réponse: "C'est fait. Il est prévu de pleuvoir après-demain, j'ai donc créé votre demande de congé (ID 46)."

Exemple 2 : Requête Originale: "Je veux poser un congé pour après-demain, mais seulement s'il pleut." Résultats: {1: "PAS DE PLUIE"} Réponse: "Il n'est pas prévu de pleuvoir après-demain, je n'ai donc pas créé de demande de congé, comme vous l'avez demandé." """

#--- 4. DÉFINITION DES NŒUDS (NODES) ---
async def planner_node(state: AgentState) -> Dict[str, Any]: 
    """ Nœud 1 : Le planificateur. Génère le plan JSON initial. """ 
    print("--- NŒUD: PLANIFICATEUR ---") 
    
    messages = [ SystemMessage(content=PLANNER_PROMPT), HumanMessage(content=state["user_query"]) ] 
    response = await llm.ainvoke(messages)

    # Nettoyer la sortie du LLM pour obtenir un JSON propre
    try:
        json_plan = response.content.strip().lstrip("```json").rstrip("```")
        plan = json.loads(json_plan)
        print(f"Plan généré: {plan}")
        # Initialise l'état pour le début de l'exécution
        return {"plan": plan, "current_step_index": 0, "step_results": {}}
    except json.JSONDecodeError:
        print(f"Erreur: Le planificateur n'a pas retourné un JSON valide. Réponse: {response.content}")
        # Retourne un plan vide pour arrêter le graphe proprement
        return {"plan": [], "current_step_index": 0, "step_results": {}}
async def check_condition(state: AgentState, current_step_data: Dict[str, Any]) -> bool: 
    """ Utilise le LLM pour vérifier si une condition est remplie. C'est le "cerveau" de notre logique conditionnelle. """ 
    depends_on_step = current_step_data["depends_on"] 
    condition = current_step_data["condition"] 
    # Récupère le résultat de l'étape dont nous dépendons 
    dependency_result = state["step_results"].get(depends_on_step)

    print(f"--- VÉRIFICATION DE CONDITION (Étape {current_step_data['step']}) ---")
    print(f"    Résultat de l'étape {depends_on_step}: {dependency_result}")
    print(f"    Condition à vérifier: {condition}")

    prompt = f"""
    Évaluez si la condition suivante est VRAIE ou FAUSSE, basé sur le résultat fourni.
    Résultat: "{dependency_result}"
    Condition: "{condition}"

    Répondez UNIQUEMENT par 'VRAI' ou 'FAUX'.
    """
    response = await llm.ainvoke(prompt)
    is_met = "vrai" in response.content.lower()

    print(f"    Condition remplie: {is_met}")
    return is_met

async def router_node(state: AgentState) -> str: 
    """ Nœud 2 : Le routeur. Lit le plan et décide quel nœud appeler ensuite. C'est le nœud le plus complexe, il gère la logique d'exécution. """ 
    print("--- NŒUD: ROUTEUR ---") 
    plan = state.get("plan") 
    current_step_index = state.get("current_step_index", 0)

    # S'il n'y a pas de plan ou si nous avons dépassé la fin du plan
    if not plan or current_step_index >= len(plan):
        print("Plan terminé, passage au générateur de réponse.")
        return "generate_response"

    # Obtenir la prochaine étape du plan
    next_step_data = plan[current_step_index]

    # --- Gestion des Dépendances et Conditions ---
    if "depends_on" in next_step_data:
        # Appelle notre fonction pour vérifier si la condition est remplie
        condition_met = await check_condition(state, next_step_data)
    
        if not condition_met:
            print(f"Condition non remplie. Étape {next_step_data['step']} sautée.")
            # Renvoie "skip_step" pour aller au nœud qui saute l'étape
            return "skip_step"

    # La condition est remplie (ou il n'y en avait pas), on exécute l'agent
    agent_to_call = next_step_data["agent"]
    print(f"Routage vers: {agent_to_call}")
    return agent_to_call

async def skip_step_node(state: AgentState) -> Dict[str, Any]: 
    """ Ce "nœud" ne fait rien, il incrémente juste le compteur d'étape quand une condition n'est pas remplie, pour passer à la suite. """ 
    print("--- NŒUD: ÉTAPE SAUTÉE ---") 
    # Ajoute un résultat "sauté" pour la clarté 
    current_step_data = state["plan"][state["current_step_index"]] 
    step_num = current_step_data["step"]

    step_results = state["step_results"]
    step_results[step_num] = f"Étape sautée (condition non remplie: {current_step_data['condition']})"

    # Incrémente l'index pour passer à l'étape suivante dans le plan
    return {
        "current_step_index": state["current_step_index"] + 1,
        "step_results": step_results
    }
    
async def response_generator_node(state: AgentState) -> Dict[str, Any]:
    """ Nœud Final : Génère la réponse en langage naturel pour l'utilisateur. """ 
    print("--- NŒUD: GÉNÉRATEUR DE RÉPONSE ---") 
    messages = [ SystemMessage(content=RESPONSE_PROMPT), HumanMessage(content=f"Requête Originale: {state['user_query']}\nRésultats: {state['step_results']}") ] 
    response = await llm.ainvoke(messages)

    print(f"Réponse finale: {response.content}")
    # Met la réponse finale dans l'état
    return {"final_response": response.content}
#--- 5. CONSTRUCTION ET COMPILATION DU GRAPHE ---
def get_graph():
    """
    Assemble et compile le graphe LangGraph.
    Cette fonction sera appelée par app.py.
    """
    print("Construction du graphe d'agents (version corrigée)...")
    
    workflow = StateGraph(AgentState)

    # 1. Définir tous les nœuds de travail (les "gares")
    workflow.add_node("planner", planner_node)
    workflow.add_node("WeatherAgent", weather_agent_node)
    workflow.add_node("CRUDagent", crud_agent_node)
    workflow.add_node("skipper", skip_step_node)
    workflow.add_node("response_generator", response_generator_node)

    # 2. Définir le point d'entrée
    workflow.set_entry_point("planner")

    # 3. Définir la logique de routage (l' "aiguilleur")
    
    # Dictionnaire des destinations possibles que notre routeur peut choisir
    router_destinations = {
        "WeatherAgent": "WeatherAgent",
        "CRUDagent": "CRUDagent",
        "generate_response": "response_generator",
        "skip_step": "skipper"
    }

    # APRÈS le "planner", appelez router_node pour décider où aller
    workflow.add_conditional_edges(
        "planner",
        router_node,
        router_destinations
    )

    # APRÈS "WeatherAgent", appelez router_node pour décider où aller
    workflow.add_conditional_edges(
        "WeatherAgent",
        router_node,
        router_destinations
    )

    # APRÈS "CRUDagent", appelez router_node pour décider où aller
    workflow.add_conditional_edges(
        "CRUDagent",
        router_node,
        router_destinations
    )
    
    # APRÈS "skipper", appelez router_node pour décider où aller
    workflow.add_conditional_edges(
        "skipper",
        router_node,
        router_destinations
    )

    # 4. Le nœud final (il n'a pas besoin de routage après)
    workflow.add_edge("response_generator", END)

    # 5. Compiler le graphe
    app = workflow.compile()
    print("Graphe compilé avec succès.")
    return app