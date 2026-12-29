# תרשים זרימה

```mermaid
flowchart TD
    S[scenario + fixtures] --> N[normalize hard vs soft]
    N --> C[destination catalog]
    C --> F{checked feasible skeleton?}
    F -->|no| ALT[search relaxations]
    ALT --> ESC[infeasible + question to Noa]
    F -->|yes| D[travel_agent chooses destination]
    D --> T[transport proposes]
    T --> B[budget proposes lodging]
    B --> I[itinerary proposes slate]
    I --> P[assemble + deterministic schedule]
    P --> V[accessibility + independent checker]
    V -->|hard veto and round < 3| R[revise targeted specialist]
    R --> T
    V -->|checker pass but quiet wish unmet and quiet option fits| R
    V -->|checker pass| OK[approve feasible]
    V -->|round = 3 and no pass| ESC
```
