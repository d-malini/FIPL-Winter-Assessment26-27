---
candidate_name: "d_malini"
github_repo: "https://github.com/d-malini/FIPL-Winter-Assessment26-27"
llm_models: [gemini-3.5-flash-lite]                
embedding_model: "none"           
retrieval: "BM25 (rank-bm25) + exact error-code boost, top 5 + module note"                
storage: ["SQLite", "JSON BM25 index (index/bm25_index.json)"]                   
extensions_built: []          
avg_cost_usd_per_ticket: 0.0015  
p95_latency_seconds: 6.15     
---

# Report

## 1. Summary

This project aims in developing a Ticket Support Portal where user can raise a ticket regarding ERP issues and AI assistant suggests solutions . 

Initially,user raises a ticket, AI analyses it based on historical tickets and modules , if there are relevant evidences, it gives a solution .Otherwise it is handled by support team or escalated to a developer. 

The project uses HTML5 ,CSS ,Bootstrap for frontend and Python + Django RESTful framework for backend ,and Gemini AI for ticket analysis . 
                                                                                                                                                 

## 2. Architecture
     The system uses HTML, CSS, and Bootstrap for frontend interface, with Python and Django REST Framework for backend APIs and logic. Gemini and BM25 provide AI-based ticket analysis and information retrieval. SQLite stores ticket records, while a JSON-based BM25 knowledge base maintains historical tickets and module-related information.

     The system follows a Django REST API-based architecture, where the tickets are received and stored in the backend. BM25 retrieves relevant historical tickets from knowledge base, while Gemini analyzes the ticket and generates suitable solutions. 
     
     A decision engine evaluates the analysis and routes each ticket to the appropriate destination, such as direct client response, support team review, or further developer escalation. If the submitted ticket lacks sufficient information,system requests additional details from client. In support review cases, the API may also return a safe solution field to assist the support team in reviewing and resolving the ticket.

                          
```mermaid
flowchart LR

    A[Client Raises Ticket] --> B[Django REST API Receives and Stores Ticket]
    B --> C[BM25 Retrieves Relevant Historical Tickets]
    C --> D[Gemini Analyzes Ticket]
    D --> E[Decision Engine Evaluates Result]
    E --> F{Safe Solution Available?}
    F -->|Yes| G[Suggest Solution to Client]
    F -->|No| H[Send Ticket for Support Review]
    H --> I[Support Team Reviews Ticket]
    I --> J{Developer Assistance Required?}
    J -->|Yes| K[Assign Ticket to Developer]
    J -->|No| L[Support Team Resolves Ticket]
    G --> M[Ticket Resolution]
    K --> M
    L --> M
```

## 3. How it decides


R1: Can AI Handle the Ticket?
1. solvable_by_ai determines whether AI can resolve a ticket using available knowledge. If not, it is forwarded to human support.
2. BM25 retrieves relevant historical tickets and module notes, which Gemini uses to analyze tickets and suggest solutions.
3. Support Review: If confidence is below 0.45 or no reliable solution is found, the ticket moves to in_support_review for human review and possible developer escalation.

R2: Is the Ticket Clear?
1. Gemini uses is_clear to check whether the ticket description contains enough information to understand the problem.
2. missing_information stores the list of details the client needs to provide.
3. If the ticket is unclear, its status becomes awaiting_client_info until the client provides additional details.

R4: Does it need a developer?
1. Gemini uses requires_technical_team field to identify whether a ticket requires technical intervention.
2. Technical issues like Code bugs or backend-level problems may require a developer.
3. Tickets first go to support review. Support decides whether developer escalation is necessary.
4. If required ,The ticket is assigned to exactly one developer for technical investigation.

R5: Who sees what?
1. Client can see only safe, client-facing solution.
2. Support/Functional team can see safe solution and escalation details, but not the private technical fix.
3. Unassigned developer cannot access technical fix.
4. Only the developer assigned to that ticket can view its technical_solution.
5. For Backend security ,Django API checks user's role and ticket assignment before returning private information. 

## 4. Finding the right sources


How Are Relevant Past Tickets and Module Notes Retrieved?
- The new ticket's subject and description are used as search queries.
- BM25 searches for matching keywords in historical tickets and ERP module notes.
- Relevant records are ranked based on their relevance scores.
- The system retrieves the top 5 relevant records and a related module note.
- This information is provided to Gemini to generate evidence-based solutions.


2. Why Was BM25 Chosen?
- BM25 is a lightweight and fast retrieval algorithm.
- It does not require embeddings or a vector database.
- It is simple and practical for a dataset of 60 historical tickets.
- Unlike basic keyword matching, BM25 considers term frequency and word importance.

## 5. Techniques and why

| Technique | Simpler option | Why I chose it | Evidence |
|---|---|---|---|

                    

| BM25 Retrieval| Basic keyword search  | Better relevance and exact error matching.| Citation hit rate: 1.0|

| Gemini AI | Rule-based responses  | Ticket analysis and solution generation.| 20 predictions generated |

| Pydantic + JSON Schema| Basic JSON validation | Ensures valid responses and reliable citations. | 0 errors in 20 predictions |

| Confidence-based routing| Fixed decision rules | Combines retrieval and model confidence for better decisions. | evidence + model confidence(0.45 threshold) |

| Django REST Framework |Normal Django views| API-first backend aur future mobile compatibility | /api/v1/ endpoints  |

## 6. Results

| Metric                   |   Value on practice_tickets |
|---                       |   ---                       |
| solvability_accuracy     |   0.95                      |
| clarity_f1               |   0.5                       |
| technical_routing_f1     |   1.0                       |
| citation_hit_rate        |   1.0                       |
| avg_cost_usd_per_ticket  |   0.0015                    |

Error Analysis and Improvements
The system was evaluated using 20 test tickets, including challenging cases where AI predictions differed from expected results. The main observations were:

1. Ticket Clarity: In T-20001 and T-20008, AI identified relevant historical information but incorrectly marked tickets as clear despite missing details.

2. AI Solvability: In T-20015 and T-20020, AI confused missing information or unavailable knowledge-base solutions with issues that could not be handled by AI.

3. Module Classification: In T-20003 and T-20012, the system selected an incorrect ERP module despite retrieving relevant historical tickets.

4. Future Improvements: Clarity detection, module classification, and solvability evaluation can be improved through better validation rules, additional training examples, and more accurate decision logic.

Additional Testing: The project includes 23 automated pytest tests covering solution-engine functionality, API behaviour, and privacy restrictions.


## 7. Limitations and next steps

1. Where Does the System Fail?
- Clarity detection sometimes marks incomplete tickets as clear (clarity_f1 = 0.5).
- AI solvability decisions may be incorrect when information or exact solutions are missing.
- Module classification may follow an incorrect client-selected module.
- BM25 relies on keyword matching, while Gemini API failures may increase response time.
2. What Would Be Improved in One More Week?
- Introduce RAG.
- Add stricter ticket clarity checks.
- Expand the testing dataset and implement response caching.
- Migrate to PostgreSQL for production use.
3. Assumptions Made
- A confidence score of 0.45 or above allows safe AI suggestions for clients.
- Token pricing uses configurable fallback rates.
- Only the assigned developer can access technical_solution.
- Unclear tickets can still display safe suggestions alongside clarification requests.