# Flow diagram

```mermaid
flowchart TD
    S[scenario + fixtures] --> N[normalize hard vs soft]
    N --> C[destination catalog + lower-bound certificate]
    C --> F{checked feasible skeleton?}
    F -->|no and proven infeasible| ALT[search relaxations]
    ALT --> ESC[infeasible + question to Noa]
    F -->|no and not proven| INC[unsuccessful bounded search]
    F -->|yes| D[travel_agent chooses destination]
    D --> T[transport proposes]
    T --> B[budget proposes lodging]
    B --> I[itinerary proposes slate]
    I --> RANK[rank legal slates by coverage, variety, participation, days, cost]
    RANK --> P[assemble + deterministic schedule]
    P --> V[accessibility LLM + independent checker]
    V -->|hard fail and round < 3| R[revise targeted specialist]
    R --> T
    V -->|checker pass but quiet wish unmet and quiet option fits| R
    V -->|LLM revise| R
    V -->|checker pass and LLM accept| OK[approve feasible]
    V -->|round = 3 and no pass| ESC
```
