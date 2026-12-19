---
candidate_name: "d_malini"
github_repo: ""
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

Initially, when user raises a ticket, AI analyses it and checks the historical tickets,their solution and modules  using BM25 retrieval algorithm , if there are relevant evidences in historical data, it gives a solution based on them .

If not , it is handled by support team or escalated to a developer if needed. 

The project uses HTML5 ,CSS ,Bootstrap for frontend and Python + Django RESTful framework for backend , Gemini AI for ticket analysis and resolving it . The enitre code is written in API-first architecture.
                                                                                                                                                 

## 2. Architecture
     The system uses HTML, CSS, and Bootstrap for frontend interface, with Python and Django REST Framework powering backend APIs and business logic. Gemini and BM25 provide AI-based ticket analysis and information retrieval. SQLite stores ticket records, while a JSON-based BM25 knowledge base maintains historical tickets and module-related information.

     The system follows a Django REST API-based architecture, where incoming tickets are received and stored in the backend. BM25 retrieves relevant historical tickets from knowledge base, while Gemini analyzes the ticket and generates suitable solutions. 
     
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
1. solvable_by_ai: Determines whether AI can resolve a ticket using available knowledge. If not, it is forwarded to human support.
2. BM25 Retrieval: BM25 retrieves relevant historical tickets and module notes, which Gemini uses to analyze tickets and suggest solutions.
3. Support Review: If confidence is below 0.45 or no reliable solution is found, the ticket moves to in_support_review for human review and possible developer escalation.

R2: Is the Ticket Clear?
1. is_clear: Gemini checks whether the ticket description contains enough information to understand the problem.
2. missing_information: Stores the list of details the client needs to provide.
3. Status: If the ticket is unclear, its status becomes awaiting_client_info until the client provides additional details.

R4: Does it need a developer?
1. requires_technical_team: Gemini uses this field to identify whether a ticket requires technical intervention.
2. Technical issues: Code bugs or backend-level problems may require a developer.
3. Escalation: Tickets first go to support review. Support decides whether developer escalation is necessary.
4. Assignment: The ticket is assigned to exactly one developer for technical investigation.

R5: Who sees what?
1. Client: Can see only the safe, client-facing solution.
2. Support/Functional: Can see the safe solution and escalation details, but not the private technical fix.
3. Unassigned developer: Cannot access the technical fix.
4. Assigned developer: Only the developer assigned to that ticket can view its technical_solution.
5. Backend security: Django API checks the user's role and ticket assignment before returning private information. 

## 4. Finding the right sources
<!-- [max 150 words] How do you find the right past tickets and module notes for a new ticket?
     Why this approach and not a simpler one? -->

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
<!-- At most 5 rows. One row per important technique or optional extra. Short phrases are fine.
     "Evidence" = a number from testing, or a real ticket ID where the technique made a difference. -->
| Technique | Simpler option | Why I chose it | Evidence |
|---|---|---|---|

                    

| BM25 + Error-Code Boost| Basic keyword search  | Better relevance and exact error matching.| Citation hit rate: 1.0|

| Privacy Filtering | Frontend-only hiding  | Ensures backend-level data protection.| Pytest verified |

| Pydantic + JSON Schema| Basic JSON validation | Ensures valid responses and reliable citations. | 0 errors in 20 predictions |

| Calibrated Confidence| Raw AI confidence | Combines retrieval and model confidence for better decisions. | 60% evidence + 40% model confidence |

| Retry with Exponential Backoff | Single API request| Handles temporary failures and improves reliability. | 20/20 live predictions; p95: 6.15s  |

## 6. Results
<!-- [max 200 words, not counting the table]
     First, the table. The numbers must be EXACTLY the same as in metrics.json. -->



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

<!-- Then: 3 tickets your system got wrong (or nearly wrong). For each one: ticket ID, what happened,
     why, and how you would fix it. If you wrote extra tickets for testing, mention this in one line. -->

## 7. Limitations and next steps
<!-- [max 150 words] Where does your system fail? What would you do with one more week?
     List any assumptions you made where the instructions were unclear. -->
1. Where Does the System Fail?
- Clarity detection sometimes marks incomplete tickets as clear (clarity_f1 = 0.5).
- AI solvability decisions may be incorrect when information or exact solutions are missing.
- Module classification may follow an incorrect client-selected module.
- BM25 relies on keyword matching, while Gemini API failures may increase response time.
2. What Would Be Improved in One More Week?
- Introduce hybrid BM25 and vector search with reranking.
- Add stricter ticket clarity checks.
- Expand the testing dataset and implement response caching.
- Migrate to PostgreSQL for production use.
3. Assumptions Made
- A confidence score of 0.45 or above allows safe AI suggestions for clients.
- Token pricing uses configurable fallback rates.
- Only the assigned developer can access technical_solution.
- Unclear tickets can still display safe suggestions alongside clarification requests.