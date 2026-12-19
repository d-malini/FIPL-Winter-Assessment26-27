---
candidate_name: "d_malini"
github_repo: ""
llm_models: [gemini-3.5-flash-lite]                # provider, model and purpose, e.g. ["OpenAI gpt-x (solutions)"]. Use ["none"] if no LLM is used.
embedding_model: "none"           # e.g. "bge-small-en". Use "none" if none is used.
retrieval: "BM25 (rank-bm25) + exact error-code boost, top 5 + module note"                 # one line, e.g. "BM25 + vector search, top 5"
storage: ["SQLite", "JSON BM25 index (index/bm25_index.json)"]                   # e.g. ["LanceDB"] or ["JSON files"]
extensions_built: []          # optional extras built, from: mcp, graphrag, smarter_retrieval, better_testing, safety, cost_speed
avg_cost_usd_per_ticket: 0.0015  # must equal the value in metrics.json
p95_latency_seconds: 6.15     # 95% of tickets complete within this many seconds
---

<!-- WRITE THIS REPORT YOURSELF. Do not use ChatGPT, Claude or any other AI tool to write, rewrite or edit it.
     A spell-checker is fine. Short bullet points and plain English are fine.
     We are assessing your own reasoning, not polished text.

     Rules:
     - Keep the 7 "## N." headings exactly as written, in this order. Do not add ### headings.
     - Stay within each section's word limit (shown in brackets). Code blocks and tables are not counted.
     - About 1,000 words in total is sufficient.
     - Be specific: name real ticket IDs, real numbers and real files from your repository.
     - Delete all comments such as this one before you submit. -->

# Report

## 1. Summary
<!-- [max 80 words] What did you build, and what is the strongest aspect of your solution? -->
This project aims in developing a Ticket Support Portal where user can raise a ticket regarding ERP issues and AI assistant suggests solutions . 

Initially, when user raises a ticket, AI analyses the ticket and checks the historical tickets(along with their solution) and modules  using BM25 retrieval algorithm , if there are relevant evidences in historical data(keyword match), it gives a solution based on them .

If not , it is handled by support team or escalated to a developer if needed. The assigned developer only can see the fix . 

The project uses HTML5 ,CSS ,Bootstrap for frontend and Python + Django RESTful framework for backend , it uses Gemini AI for ticket analysis and resolving it . The enitre code is written in API-first architecture.
                                                                                                                                                 

## 2. Architecture
<!-- [max 150 words + one diagram]
     The steps and flow of the assistant are your own design. Show them in ONE Mermaid diagram.
     Then, in numbered steps, follow ONE ticket from practice_tickets.json (name its ID) through your system.
     State in one line why you chose this flow over a simpler one. -->

     The system uses HTML, CSS, and Bootstrap for the frontend interface, with Python and Django REST Framework powering backend APIs and business logic. Gemini and BM25 provide AI-based ticket analysis and information retrieval. SQLite stores ticket records, while a JSON-based BM25 knowledge base maintains historical tickets and module-related information.

     The system follows a Django REST API-based architecture, where incoming tickets are received and stored in the backend. BM25 retrieves relevant historical tickets from the knowledge base, while Gemini analyzes the ticket and generates suitable solutions. 
     
     A decision engine evaluates the analysis and routes each ticket to the appropriate destination, such as direct client response, support team review, or further developer escalation. If the submitted ticket lacks sufficient information, the system requests additional details from the client. In support review cases, the API may also return a safe solution field to assist the support team in reviewing and resolving the ticket.

                          Client raises ticket
                                  |
                            Django REST API
                                  |
                           BM25 + Gemini AI
               Retrieve historical evidence and analyze ticket
                                  |
      Decision based on confidence, clarity and technical requirement
       
*Safe suggestion*                 |           *Needs review*
Client                            |           Support team
Confidence ≥ 0.45, clear and      |           Low confidence,technical AI-solvable                       |           or out-of-scope


                                  |

                       *Developer (if escalated)*
          Only assigned developer can see private technical fix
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
<!-- [max 250 words] Bullet points are fine. In a few lines each:
     - R1: can AI handle the ticket? How does your system decide?
     - R2: is the ticket clear? How does your system decide?
     - R4: does it need a developer? How does your system decide?
     - R5: who sees what? How does your CODE prevent anyone except the assigned developer from seeing the fix,
       even if the ticket text asks for it? -->

R1: Can AI Handle the Ticket?
1. solvable_by_ai: Determines whether AI can resolve a ticket using available knowledge. If not, it is forwarded to human support.
2. Functional vs Out-of-Scope Issues: Functional issues relate to existing ERP features, while out-of-scope requests include new development, training, and hardware repairs.
3. BM25 Retrieval: BM25 retrieves relevant historical tickets and module notes, which Gemini uses to analyze tickets and suggest solutions.
4. Support Review: If confidence is below 0.45 or no reliable solution is found, the ticket moves to in_support_review for human review and possible developer escalation.

R2: Is the Ticket Clear?
1. is_clear: Gemini checks whether the ticket description contains enough information to understand the problem.
2. Missing information: If important details like error message, affected module, or steps to reproduce are missing, AI identifies them.
3. missing_information: Stores the list of details the client needs to provide.
4. Suggested rewrite: AI suggests an improved ticket description to help the client explain the issue clearly.
5. Status: If the ticket is unclear, its status becomes awaiting_client_info until the client provides additional details.

R4: Does it need a developer?
1. requires_technical_team: Gemini uses this field to identify whether a ticket requires technical intervention.
2. Functional issues: Problems related to ERP configuration, permissions, or normal functionality can usually be handled by the support team.
3. Technical issues: Code bugs or backend-level problems may require a developer.
4. Escalation: Tickets first go to support review. Support decides whether developer escalation is necessary.
5. Assignment: The ticket is assigned to exactly one developer for technical investigation.

R5: Who sees what?
1. Client: Can see only the safe, client-facing solution.
2. Support/Functional: Can see the safe solution and escalation details, but not the private technical fix.
3. Unassigned developer: Cannot access the technical fix.
4. Assigned developer: Only the developer assigned to that ticket can view its technical_solution.
5. Backend security: Django API checks the user's role and ticket assignment before returning private information. Unauthorized users do not receive the technical_solution field at all.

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