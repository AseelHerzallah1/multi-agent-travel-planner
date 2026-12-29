# שלב 1: הסוכן היחיד

## באיזה כלי ומודל בניתם
Ollama מקומי, מודל `qwen2.5:7b`, temperature 0.1, `num_ctx=16384`. הסוכן היחיד מקבל את התרחיש ואת קבצי העולם במלואם, בלי כלים ובלי סוכנים נוספים.

## הפרומפט המלא של הסוכן

System:
```
You are a single travel-planning agent. You receive one scenario and the full synthetic travel world.
Use ONLY facts and IDs from the supplied JSON. Do not invent hotels, flights, activities, prices, accessibility, or documents.
Return one JSON object that matches the trip_plan format.
Hard rules you must obey:
- 5-day trip, outbound on start_date, return on end_date, services must operate that weekday.
- No Israeli flights/buses on Saturday.
- Every traveler needs exactly one outbound ticket, one return ticket, and one bed every night.
- Room prices are per room per night, not per person. Activity prices are per participant.
- Breakfast is included in the hotel. Other meals count only if scheduled as food activities.
- Add local_transport_pp_per_day * 5 days * travelers, and required document fees.
- Respect max_steps, vegetarian diet, passport rules, ETA for London, group budget, and personal budget caps.
- wishes are soft: if unmet, record tradeoffs.
- If no legal plan exists, return status infeasible with Hebrew violated_constraints, question_for_human, and at least two complete alternatives with relaxes.
Do not wrap the JSON in markdown.
```

User: JSON object with `task`, `scenario`, and `world` (`rules`, `transport`, `hotels`, `activities`).

## על אילו תרחישים הרצתם
s2 ("סוף שבוע עמוס") ו-s3 ("האותיות הקטנות"). הפלטים הגולמיים נשמרים תחת `runs/s2/` ו-`runs/s3/`.
