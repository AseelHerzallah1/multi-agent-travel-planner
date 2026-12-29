# Team diagram

The agents do not talk to each other. Every proposal, veto, and revision goes through the Travel Agent and is recorded in the trace.

```mermaid
flowchart TD
    TA[travel_agent]
    TR[transport]
    BU[budget]
    IT[itinerary]
    AC[accessibility]
    CHK[independent_checker]
    NOA[Noa / human decision]

    TR -->|propose/revise| TA
    BU -->|propose/revise| TA
    IT -->|propose/revise| TA
    AC -->|approve/veto| TA
    TA -->|requests| TR
    TA -->|requests| BU
    TA -->|requests| IT
    TA -->|candidate| AC
    TA --> CHK
    CHK -->|hard fail| TA
    TA -->|feasible approve| PLAN[trip_plan]
    TA -->|infeasible escalate| NOA
```
