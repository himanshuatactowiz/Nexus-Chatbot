# Nexus Chatbot – Local AI Dashboard Assistant

## 1. Project Overview

Nexus Chatbot is a self-hosted AI-powered chatbot designed to integrate with an existing business analytics dashboard backed by MongoDB.

The objective is to allow dashboard users to interact with their business data, generate reports, understand analytics, retrieve application documentation, and receive intelligent responses through natural-language conversations.

The application will use locally hosted Large Language Models (LLMs), eliminating dependency on paid AI APIs, external AI service providers, or API-based model subscriptions.

The AI inference engine will run on an Apple Silicon Mac M4 with 64 GB RAM, while application development will primarily take place on a Windows machine.

The chatbot application itself will be developed in Python, with each component implemented and understood incrementally.

### Primary Objectives

- Provide natural-language access to existing MongoDB dashboard data.
- Answer questions using actual database records.
- Generate analytical summaries and reports.
- Generate structured data suitable for charts and tables.
- Understand application documentation and provide contextual answers.
- Maintain conversation history and contextual memory.
- Support multiple authenticated dashboard users.
- Run AI inference locally without paid API dependencies.
- Maintain secure and controlled access to existing business data.

---

## 2. System Architecture

The application follows a distributed architecture where the Windows development machine, Mac inference machine, and existing MongoDB server have separate responsibilities.

### 2.1 High-Level Architecture

```text
                   DASHBOARD USERS
                          |
                          v
              EXISTING REACT DASHBOARD
                          |
                          v
                  PYTHON BACKEND
                      FASTAPI
                          |
                          v
                AI ORCHESTRATION LAYER
                          |
          +---------------+---------------+
          |               |               |
          v               v               v
      LLM ENGINE     DATABASE ENGINE    RAG ENGINE
          |               |               |
          |               v               v
          |          EXISTING MONGO     DOCUMENT
          |             DB SERVER       KNOWLEDGE
          |                               |
          v                               |
      HTTP REQUEST                         |
          |                                |
          v                                |
   +-------------------------------------------+
   |                                           |
   |        MAC M4 – 64 GB RAM                 |
   |                                           |
   |              OLLAMA                       |
   |                |                          |
   |                v                          |
   |          LOCAL LLM MODEL                  |
   |             QWEN3                         |
   |                                           |
   +-------------------------------------------+
          |
          v
     AI RESPONSE
          |
          v
    PYTHON BACKEND
          |
          v
   REACT DASHBOARD
```

### 2.2 Development and Runtime Environments

**Windows – Primary Development Environment**

The Windows machine will be used for developing and maintaining the complete Python application.

Responsibilities:

- Python application development.
- FastAPI backend development.
- MongoDB integration.
- AI orchestration and business logic.
- Natural-language query processing.
- RAG implementation.
- Conversation management.
- Testing and debugging.
- Frontend integration.

**Mac M4 – AI Inference Environment**

The Mac will act as the local AI inference server.

Hardware:

- Apple Silicon M4.
- 64 GB unified memory.

Responsibilities:

- Running Ollama.
- Hosting locally downloaded LLM models.
- Processing AI inference requests.
- Generating natural-language responses.
- Supporting model experimentation and performance testing.

The Windows application will communicate with Ollama on the Mac through its HTTP API over a private network.

**Existing MongoDB Server – Data Environment**

The existing MongoDB server will remain the primary source of business data.

Responsibilities:

- Providing existing dashboard collections.
- Supplying records for analytics and reporting.
- Supporting controlled aggregation queries.
- Maintaining existing business data.
- Enforcing access through the application's authorized database layer.

No migration of the existing dashboard data is planned.

---

## 3. Technology Stack

| Component | Technology | Purpose |
|---|---|---|
| Programming language | Python 3.12 | Core application development |
| AI runtime | Ollama | Local model execution |
| Initial LLM | Qwen3 14B | Natural-language understanding |
| Backend framework | FastAPI | Application API |
| Database | Existing MongoDB | Business data |
| MongoDB integration | PyMongo | Database communication |
| Document embeddings | Local embedding model | Semantic document retrieval |
| Vector database | ChromaDB | Document vector storage |
| Frontend | Existing React dashboard | Chat interface |
| Communication | HTTP / REST | Frontend and model communication |

All AI models and embeddings will run locally. External paid inference APIs will not be used.

Model selection and quantization will be evaluated through actual performance testing on the Mac.

---

## 4. Core Application Components

The application will be developed using modular architecture. Each component will have a clearly defined responsibility.

### 4.1 LLM Engine

Responsible for communicating with the locally hosted language model.

Responsibilities:

- Sending prompts to the model.
- Receiving generated responses.
- Managing system instructions.
- Handling model configuration.
- Supporting structured output.
- Supporting tool calling where appropriate.
- Managing inference errors and timeouts.

Ollama will expose the local model through an HTTP interface.

Initial model: Qwen3 14B.

### 4.2 AI Orchestration Engine

Acts as the central decision-making layer of the chatbot application.

Responsibilities:

- Understanding incoming questions.
- Identifying the type of request.
- Determining which application component should handle the request.
- Calling the LLM when required.
- Coordinating MongoDB queries.
- Calling the RAG engine.
- Combining retrieved information into a response.
- Returning structured results.

Example:

User: "Show me the top 10 products by revenue."

The orchestration engine identifies this as a database analytics request and routes it through the MongoDB query workflow.

### 4.3 MongoDB Query Engine

Provides controlled access to existing MongoDB data.

The chatbot will eventually support natural-language-to-MongoDB query generation.

Example:

User question:

"How many orders were placed last month?"

Processing workflow:

1. Identify the relevant database collection.
2. Understand the collection schema.
3. Identify the date field.
4. Generate an appropriate aggregation pipeline.
5. Validate the generated pipeline.
6. Execute the permitted query.
7. Return the results.
8. Pass the results to the LLM for explanation.

Important security requirements:

- Read-only database credentials for chatbot analytics.
- Collection allowlists.
- Field-level access controls.
- Query validation.
- Aggregation stage restrictions.
- Execution timeouts.
- Result-size limits.
- User-level authorization.

The LLM must never receive unrestricted access to MongoDB.

### 4.4 RAG Engine

RAG stands for Retrieval-Augmented Generation.

It will allow the chatbot to answer questions using application-specific documentation rather than relying exclusively on the model's pretrained knowledge.

Potential knowledge sources:

- Application documentation.
- Module descriptions.
- Business rules.
- FAQs.
- Technical documentation.
- User guides.
- Data dictionary and collection descriptions.

Processing workflow:

1. Read the available documents.
2. Divide documents into smaller chunks.
3. Generate embeddings using a local embedding model.
4. Store embeddings in ChromaDB.
5. Convert user questions into embeddings.
6. Retrieve relevant document chunks.
7. Provide retrieved information to the LLM.
8. Generate a contextual answer.

### 4.5 Conversation Memory Engine

Responsible for maintaining conversation context.

Example:

User: "Show me the top five products by revenue."

User: "Now show me the bottom five."

The chatbot should understand that the second question refers to the same product and revenue context.

Responsibilities:

- Maintain conversation history.
- Associate conversations with authenticated users.
- Preserve relevant context.
- Manage conversation summaries.
- Control context-window usage.
- Support multiple independent conversations.

Conversation memory will be separated from document retrieval and database records.

### 4.6 Analytics and Report Engine

Responsible for converting retrieved database results into structured analytical responses.

Expected capabilities:

- Aggregated metrics.
- Comparative reports.
- Grouped statistics.
- Trends over time.
- Top and bottom rankings.
- Tabular results.
- Chart-ready JSON responses.
- Natural-language explanations.

The backend will return structured chart data so the existing React frontend can render visualizations using its chosen charting library.

---

## 5. Request Processing Workflow

A typical chatbot request will follow this sequence:

```text
User enters a question
          |
          v
FastAPI receives request
          |
          v
Authenticate user
          |
          v
AI Orchestration Engine
          |
          v
Determine request category
          |
     +----+----+
     |         |
     v         v
Database    Documentation
Question      Question
     |         |
     v         v
MongoDB       RAG
Query Engine  Engine
     |         |
     +----+----+
          |
          v
     Retrieve Context
          |
          v
       Local LLM
          |
          v
    Generate Response
          |
          v
  Structured API Response
          |
          v
   Existing React Dashboard
```

The orchestration engine will determine which workflow is appropriate. Not every question requires a database query or document retrieval.

---

## 6. Proposed Project Directory Structure

The following is the target structure. Directories and modules will be introduced gradually as their functionality is implemented.

```text
nexus_chatbot/
│
├── venv/
│
├── app/
│   │
│   ├── main.py
│   │
│   ├── api/
│   │   ├── routes/
│   │   │   ├── chat.py
│   │   │   ├── conversations.py
│   │   │   └── health.py
│   │   │
│   │   └── dependencies.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   └── logging.py
│   │
│   ├── llm/
│   │   ├── client.py
│   │   ├── prompts.py
│   │   └── model_manager.py
│   │
│   ├── orchestration/
│   │   ├── router.py
│   │   └── agent.py
│   │
│   ├── database/
│   │   ├── connection.py
│   │   ├── schema_manager.py
│   │   ├── query_generator.py
│   │   └── query_validator.py
│   │
│   ├── rag/
│   │   ├── document_loader.py
│   │   ├── chunker.py
│   │   ├── embeddings.py
│   │   └── retriever.py
│   │
│   ├── memory/
│   │   ├── conversation.py
│   │   └── summarizer.py
│   │
│   ├── analytics/
│   │   ├── reports.py
│   │   └── chart_generator.py
│   │
│   ├── models/
│   │   ├── request.py
│   │   └── response.py
│   │
│   └── services/
│       └── chat_service.py
│
├── tests/
│
├── data/
│   └── documents/
│
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

This is the planned structure, not a requirement to create all files immediately.

---

## 7. Implementation Roadmap

Development will be divided into incremental stages.

### Phase 1 – Development Environment

- Configure Python 3.12 on Windows.
- Create the project directory.
- Configure a Python virtual environment.
- Understand Python modules, functions, classes and imports.
- Establish project structure.
- Configure Git and environment variables.

### Phase 2 – Local AI Infrastructure

- Install Ollama on the Mac.
- Download Qwen3 14B.
- Understand local model inference.
- Explore model parameters and context windows.
- Understand prompts and tokens.
- Test Ollama's HTTP API.
- Connect Windows to Ollama running on the Mac.

### Phase 3 – First Python Chatbot

- Create the Ollama Python client.
- Send messages to the local model.
- Receive and process responses.
- Build a basic terminal-based chatbot.
- Understand system prompts.
- Implement conversation history.
- Add error handling.

### Phase 4 – MongoDB Integration

- Connect Python to the existing MongoDB server.
- Inspect available collections.
- Understand collection schemas.
- Build a schema retrieval mechanism.
- Implement natural-language query generation.
- Validate generated MongoDB aggregation pipelines.
- Execute safe read-only queries.
- Return database results to the LLM.

### Phase 5 – Documentation Intelligence

- Implement document loading.
- Implement text chunking.
- Generate local embeddings.
- Configure ChromaDB.
- Implement semantic retrieval.
- Connect retrieved context to the LLM.
- Test documentation-based questions.

### Phase 6 – Conversation Management

- Implement conversation identifiers.
- Store conversation history.
- Associate conversations with authenticated users.
- Implement contextual follow-up questions.
- Introduce conversation summarization.
- Manage context-window limitations.

### Phase 7 – Analytics and Reporting

- Generate analytical summaries.
- Implement structured report responses.
- Generate chart-ready datasets.
- Support comparative analytics.
- Handle missing and inconsistent data.
- Provide explanations alongside numerical results.

### Phase 8 – API Development

- Build FastAPI application.
- Create chatbot endpoints.
- Implement request and response schemas.
- Add authentication integration.
- Implement streaming responses.
- Handle exceptions and request validation.

### Phase 9 – Dashboard Integration

- Integrate the chatbot into the existing React dashboard.
- Implement the chat interface.
- Add conversation history.
- Display tables and charts.
- Implement loading indicators.
- Support streaming responses.
- Apply dashboard user permissions.

### Phase 10 – Testing and Deployment

- Test response accuracy.
- Test database query correctness.
- Test access restrictions.
- Test concurrent users.
- Measure inference performance.
- Optimize model selection and context size.
- Configure Mac inference server startup.
- Secure communication between Windows/backend and Mac.
- Prepare production deployment.

---

## 8. Security Architecture

Security is a core requirement because the chatbot will interact with real business data.

The following controls will be implemented:

1. MongoDB access will use restricted credentials.
2. The chatbot will have read-only access for analytical operations.
3. The LLM will not execute database queries directly.
4. All generated queries will pass backend validation.
5. User permissions will be enforced before database access.
6. Sensitive fields will be excluded from model context.
7. Query execution will have time and result limits.
8. Ollama will not be exposed directly to the public internet.
9. Environment variables and credentials will not be committed to Git.
10. Conversation data will be isolated by authenticated user and appropriate access permissions.

---

## 9. Development Principles

The project will follow these principles throughout development.

**Learning-first development**

Every component will be implemented incrementally. The purpose is to understand the code, architecture, and underlying concepts instead of blindly copying generated implementations.

**Modular architecture**

Each major responsibility will have its own module to keep the application maintainable and extensible.

**No paid AI APIs**

All language-model inference and embedding generation will use locally hosted models.

**Existing database preservation**

The existing MongoDB database remains the source of truth. The chatbot must not modify or disrupt existing dashboard functionality.

**Separation of concerns**

The frontend, Python backend, AI inference engine, and MongoDB database will have clearly defined responsibilities.

**Incremental testing**

Every stage must be tested before introducing the next major component.

**Scalability**

The architecture should support multiple dashboard users, larger datasets, and concurrent requests without requiring a complete redesign.

---

## 10. Initial Development Configuration

| Configuration | Planned Value |
|---|---|
| Project name | nexus_chatbot |
| Development OS | Windows |
| AI inference OS | macOS |
| AI hardware | Apple M4, 64 GB RAM |
| Python version | 3.12 |
| AI runtime | Ollama |
| Initial model | Qwen3 14B |
| Backend | FastAPI |
| Database | Existing MongoDB server |
| Database driver | PyMongo |
| Embedding execution | Local |
| Vector database | ChromaDB |
| AI API dependency | None |
| Primary communication | HTTP |

The Ollama URL, model name, MongoDB connection string, and application settings will be configurable through environment variables.

---

## 11. Expected Final Outcome

At the end of development, Nexus Chatbot should provide an integrated AI assistant inside the existing dashboard.

Users should be able to:

- Ask questions about live business data.
- Retrieve analytical insights.
- Generate reports and comparisons.
- Request tables and visualizations.
- Ask questions about dashboard functionality.
- Retrieve information from application documentation.
- Ask contextual follow-up questions.
- Maintain independent conversation histories.

The entire AI inference workflow will run on locally hosted models, with the Python backend coordinating access to MongoDB and the knowledge base.

**The final objective is to build an independent, self-hosted AI assistant that can intelligently interact with the existing dashboard without relying on paid external AI services.**