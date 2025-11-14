from typing import TypedDict, List, Dict, Any

class AgentState(TypedDict):
    """
    La mémoire partagée que tous les nœuds liront et écriront.
    """
    user_query: str                 # La requête originale de l'utilisateur
    plan: List[Dict[str, Any]]      # Le plan JSON généré par le planificateur
    step_results: Dict[int, Any]    # Un dictionnaire pour stocker les sorties {1: "PLUIE", 2: "Congé créé"}
    current_step_index: int         # L'index (0, 1, 2...) de l'étape du plan que nous exécutons
    final_response: str             # La réponse finale en langage naturel