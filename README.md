# Multi-Agent Enterprise Information System (EIS) - POC

A Proof of Concept (POC) for an Enterprise Information System built on a multi-agent architecture. This system demonstrates how multiple specialized AI agents can collaborate through an orchestrator to handle complex, multi-step tasks in an HR management context.

## 🎯 Overview

This EIS leverages a multi-agent system where specialized agents (CRUD Agent, Weather Agent) work together under the coordination of an intelligent orchestrator. Users can interact with the system through natural language queries, and the system automatically decomposes complex requests into executable plans, coordinates agent execution, and synthesizes results into human-readable responses.



## 🚀 Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd multiagent_eis
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Create environment file**
   Create a `.env` file in the project root:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   OPENWEATHER_API_KEY=your_openweather_api_key_here
   DATABASE_PATH=sqlite:///employee.db
   ```

4. **Initialize the database**
   The database will be automatically created when you first run the application.

## 💻 Usage

### Starting the Application

```bash
streamlit run app.py
```

The application will open in your default web browser at `http://localhost:8501`.

### Using the Interface

1. **Chat Page**: Interact with the system using natural language queries
2. **History Page**: Review past conversations and interactions

### Example Queries

- "List all employees"
- "Create a new employee named John Doe with email john@example.com in the IT department"
- "What's the weather like in Paris?"
- "I want to take a leave day after tomorrow, but only if it rains"
- "Show me all pending leave requests"
- "Record an absence for employee ID 1 on 15-11-2025 due to illness"


## 🔧 Configuration

### Environment Variables

- `GEMINI_API_KEY`: Required - Your Google Gemini API key
- `OPENWEATHER_API_KEY`: Optional - OpenWeatherMap API key for weather features
- `DATABASE_PATH`: Optional - Database connection string (default: `sqlite:///employee.db`)


## 🎨 Features

### Multi-Agent Coordination
- Automatic task decomposition
- Parallel and sequential agent execution
- Conditional execution based on dependencies

### Real-Time Progress Tracking
- Live updates during execution
- Visual progress indicators
- Step-by-step execution visibility

### Natural Language Interface
- Chat-based interaction
- Natural language query processing
- Context-aware responses

### HR Management Capabilities
- Employee CRUD operations
- Absence tracking
- Leave request management
- Status tracking and updates

### Weather Integration
- Current weather queries
- Multi-day forecasts (up to 5 days)
- Weather-based decision support

## 🧪 Testing

The system can be tested through the Streamlit interface. Example test scenarios:

1. Simple CRUD operations
2. Multi-step conditional queries
3. Weather-based decision making
4. Error handling (invalid dates, missing employees, etc.)


