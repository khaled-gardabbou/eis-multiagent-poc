# app.py
import streamlit as st
import asyncio
import nest_asyncio
import threading
from queue import Queue  # <-- CHANGEMENT 1: Importe la file d'attente THREAD-SAFE (synchrone)
from datetime import datetime
from typing import Any, Dict

from orchestrator.orchestrator import get_graph
from orchestrator.state import AgentState

# --- 1. Prépare une boucle asyncio DE FOND dans un thread ---
# (Votre code est parfait, on le garde)
def _start_bg_loop(loop: asyncio.AbstractEventLoop):
    asyncio.set_event_loop(loop)
    loop.run_forever()

if "bg_loop" not in st.session_state:
    bg_loop = asyncio.new_event_loop()
    t = threading.Thread(target=_start_bg_loop, args=(bg_loop,), daemon=True)
    t.start()
    st.session_state["bg_loop"] = bg_loop
    st.session_state["bg_thread"] = t
else:
    bg_loop = st.session_state["bg_loop"]

# --- CHANGEMENT 2 : Suppression de l'ancienne fonction 'run_on_bg_loop' ---
# def run_on_bg_loop(coro, timeout: float = 60.0): ... (cette fonction est supprimée)

# --- CHANGEMENT 3 : Nouvelle fonction pour le STREAMING ---
def run_stream_on_bg_loop(coro_stream, q: Queue, loop: asyncio.AbstractEventLoop, timeout: float = 120.0):
    """
    Exécute un générateur asynchrone (astream) sur la boucle de fond
    et place les résultats (de manière thread-safe) dans une file 'queue.Queue' synchrone.
    """
    async def _stream_to_queue():
        """Tâche Async qui tourne sur la boucle de fond."""
        try:
            async for item in coro_stream:
                # Utilise call_soon_threadsafe pour appeler q.put()
                # depuis la boucle async vers le thread principal (synchrone)
                loop.call_soon_threadsafe(q.put, item)
            loop.call_soon_threadsafe(q.put, None) # Signal de fin
        except Exception as e:
            loop.call_soon_threadsafe(q.put, e) # Met l'erreur dans la file

    # Lance la tâche sur la boucle de fond
    future = asyncio.run_coroutine_threadsafe(_stream_to_queue(), loop)
    try:
        future.result(timeout=timeout) # Attend la fin du stream
    except Exception as e:
        # Le stream lui-même a planté
        loop.call_soon_threadsafe(q.put, e)

# --- 2. Streamlit & UI setup ---
nest_asyncio.apply()
st.set_page_config(
    page_title="AI EIS Agent",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- 3. CSS (votre CSS) ---
st.markdown("""
<style>
/* (place ton CSS ici, inchangé) */

/* Style pour la progression (style de l'image) */
.progress-text {
    font-family: 'Consolas', 'Courier New', Courier, monospace;
    font-size: 0.95rem;
    line-height: 1.7;
    white-space: pre-wrap; /* Respecte les sauts de ligne */
}
</style>
""", unsafe_allow_html=True) # Ajout du style de progression

# --- 4. Sidebar / Navigation ---
with st.sidebar:
    # st.image("https://.../your_logo.png", width=80)  # remplace par ton logo
    st.title("AI EIS Agent")
    st.header("Navigation")

    page = st.radio("Navigation", ["Chat", "Historique"], key="page", label_visibility="collapsed")

    if st.button("🗑️ Clear Chat History"):
        st.session_state["messages"] = []
        st.experimental_rerun()

# --- 5. Session state init ---
if "messages" not in st.session_state:
    st.session_state["messages"] = []
if "agent_graph" not in st.session_state:
    st.session_state["agent_graph"] = get_graph()

# --- 6. Fonctions d'affichage pages ---

# --- CHANGEMENT 4 : Modification majeure de show_chat_page ---
def show_chat_page():
    
    # Affiche l'historique des messages (y compris les barres de progression sauvegardées)
    for message in st.session_state["messages"]:
        with st.chat_message(message["role"]):
            # Vérifie si le contenu est du texte de progression
            if message.get("is_progress", False):
                 st.markdown(message["content"], unsafe_allow_html=True)
            else:
                 st.markdown(message["content"])

    if prompt := st.chat_input("Type your message..."):
        # Ajoute message user avec timestamp
        st.session_state["messages"].append({
            "role": "user",
            "content": prompt,
            "timestamp": datetime.now(),
            "is_progress": False
        })
        with st.chat_message("user"):
            st.markdown(prompt)

        # 1. Message Assistant (Barre de Progression)
        with st.chat_message("assistant"):
            message_placeholder = st.empty()
            progress_text = "Thinking...\n"
            message_placeholder.markdown(f'<div class="progress-text">{progress_text}</div>', unsafe_allow_html=True)

            final_orchestrator_state = None
            ai_response = ""
            final_progress_text = progress_text

            try:
                initial_state: AgentState = {
                    "user_query": prompt,
                    "plan": [],
                    "step_results": {},
                    "current_step_index": 0,
                    "final_response": ""
                }

                # Prépare le graphe et le streaming
                runnable = st.session_state["agent_graph"]
                stream_coro = runnable.astream(initial_state)
                
                # Crée la file d'attente (Queue) THREAD-SAFE
                q = Queue()
                
                # Lance le streaming dans le thread de fond
                threading.Thread(
                    target=run_stream_on_bg_loop, 
                    args=(stream_coro, q, bg_loop, 120.0), # Passe la boucle de fond
                    daemon=True
                ).start()
                
                # 'full_state' accumulera tous les morceaux
                full_state = initial_state.copy() 
                
                # Boucle de réception : attend les morceaux depuis le thread de fond
                while True:
                    # q.get() est SYNCHRONE et THREAD-SAFE. C'est la bonne fonction.
                    # Elle a un argument 'timeout'.
                    state_chunk = q.get(timeout=120.0) 
                    
                    if state_chunk is None: # Signal de fin
                        break
                    if isinstance(state_chunk, Exception): # Gère une erreur du thread
                        raise state_chunk
                        
                    # 'state_chunk' est un dict. La clé est le nom du nœud.
                    node_name = list(state_chunk.keys())[0]
                    node_output = state_chunk.get(node_name)

                    # --- Logique de Fusion (Corrigée) ---
                    if isinstance(node_output, dict):
                        for key, value in node_output.items():
                            if key in full_state:
                                if isinstance(full_state.get(key), dict) and isinstance(value, dict):
                                    full_state[key].update(value)
                                else:
                                    full_state[key] = value
                            else:
                                full_state[key] = value
                    # --- Fin de la Logique de Fusion ---

                    # --- Mise à jour de la Barre de Progression (Style de l'image) ---
                    if node_name == "planner":
                         progress_text = "Thinking...\n"
                         progress_text += "\n- ⏳ Planning..."
                    elif node_name == "WeatherAgent":
                         progress_text = progress_text.replace("⏳", "✅")
                         progress_text += "\n- ⏳ Executing agent WeatherAgent..."
                    elif node_name == "CRUDagent":
                         progress_text = progress_text.replace("⏳", "✅")
                         progress_text += "\n- ⏳ Executing agent CRUDagent..."
                    elif node_name == "response_generator":
                         progress_text = progress_text.replace("⏳", "✅")
                         progress_text += "\n- ⏳ Generating response..."
                    elif node_name == "__end__":
                         progress_text = progress_text.replace("⏳", "✅")
                    
                    message_placeholder.markdown(f'<div class="progress-text">{progress_text}</div>', unsafe_allow_html=True)
                
                # Le streaming est fini, 'full_state' est maintenant l'état final
                final_orchestrator_state = full_state
                
                # --- Finalise et Sauvegarde la Barre de Progression ---
                final_progress_text = progress_text.replace("⏳", "✅") + "\n- ✅ Done!"
                message_placeholder.markdown(f'<div class="progress-text">{final_progress_text}</div>', unsafe_allow_html=True)
                
                st.session_state["messages"].append({
                    "role": "assistant", 
                    "content": f'<div class="progress-text">{final_progress_text}</div>', # Sauvegarde le HTML
                    "timestamp": datetime.now(),
                    "is_progress": True # Marqueur pour l'historique
                })

                # --- Récupère la Réponse Finale ---
                ai_response = final_orchestrator_state.get("final_response", "Je n'ai pas pu générer une réponse.")

            except Exception as e:
                err = f"Une erreur est survenue lors de l'exécution : {type(e).__name__}: {e}"
                message_placeholder.error(err)
                st.session_state["messages"].append({
                    "role": "assistant",
                    "content": err,
                    "timestamp": datetime.now(),
                    "is_progress": False
                })
                return # Arrête ici

        # 2. Message Assistant (Réponse Finale)
        if ai_response:
            st.session_state["messages"].append({
                "role": "assistant", 
                "content": ai_response,
                "timestamp": datetime.now(),
                "is_progress": False
            })
            # Affiche la réponse finale dans un NOUVEAU bloc de chat
            with st.chat_message("assistant"):
                st.markdown(ai_response)
# --- FIN DE LA MODIFICATION MAJEURE ---


def show_history_page():
    """
    Affiche l'historique de la conversation, exactement comme le chat,
    avec les horodatages.
    """
    st.title("📜 Historique des Conversations")

    if not st.session_state["messages"]:
        st.info("L'historique est vide. Démarrez une conversation dans l'onglet 'Chat'.")
        return

    st.markdown("---")
    
    # Itère sur tous les messages stockés (dans l'ordre chronologique)
    for message in st.session_state["messages"]:
        timestamp = message.get("timestamp") # Récupère l'horodatage
        
        # Affiche l'horodatage dans un format lisible
        if timestamp:
            st.caption(f"Envoyé le: {timestamp.strftime('%d/%m/%Y à %H:%M:%S')}")
            
        # Affiche le message de chat
        with st.chat_message(message["role"]):
            # Gère l'affichage du HTML de progression ou du Markdown normal
            if message.get("is_progress", False):
                 st.markdown(message["content"], unsafe_allow_html=True)
            else:
                 st.markdown(message["content"])
        
        st.markdown("---") # Ajoute un séparateur

# --- 7. Routeur principal ---
if st.session_state["page"] == "Chat":
    show_chat_page()
else:
    show_history_page()