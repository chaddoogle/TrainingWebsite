# Powerlifting plugin (`powerlifting` branch)

Squat, bench and deadlift alongside running, with meets as events. The rules for shared code vs this folder are in the root `CLAUDE.md` ("Two branches, one shared core").

## Files
- `__init__.py`: constants (`NAV` /powerlifting, `EVENT_TYPES` = Meet, `EVENTS_TITLE`, `RUNS_PER_WEEK` 3, `LOAD_LABEL`), the `sport` Blueprint (`/powerlifting`, `POST /powerlifting/sex` → setting `pl_sex` for the DOTS formula) and the `classify_event` hook (`MEET_RE`: Outlook titles that are meets).
- `lifts.py`: `overview()` = best e1RM per competition lift over `WINDOW_DAYS` (120) from shared `strength.get_sets` (lift keys `squat` / `bench` / `deadlift`), the total, DOTS (`dots(total, bw, sex)`, bodyweight from `strength.bodyweight()`), the next Meet event and attempts (`ATTEMPTS` 91 / 96 / 100 % of e1RM, 2.5 kg steps). Asserts a known DOTS value on import.
- `strength.py`: `STRENGTH_SLOTS` / `STRENGTH_LIBRARY` / `STRENGTH_SESSIONS` for shared `strength_plan.py`: A = squat + bench, B = deadlift + bench volume, competition doses at RPE 8. Each competition slot lists one exercise, so the 4-week rotation keeps it.
- `templates/panels/powerlifting.html`: the page (server-rendered, no JS).

## Not done yet
Meets aren't target races for the running plan (no `RACE_TYPES`), so there's no peaking/taper towards a meet beyond strength_plan's own event taper. `strength_plan` plans at most two sessions a week (A / B).
