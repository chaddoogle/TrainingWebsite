"""
Strength A / B for a powerlifter who also runs: each session starts with competition
lifts at the sets/reps below, then accessories for the weak points.

  A · Squat & bench      heavy squat, heavy bench, a row, hamstrings, core
  B · Deadlift & bench   heavy deadlift, volume bench, a pull, glutes / back, triceps

The competition-lift slots list one exercise, so the 4-week rotation never swaps them out.
Shared strength_plan.py does the rest (targets from your log, injuries, gym equipment,
tapering before events). Same tuple shape as strength_plan.LIBRARY:
(dose, equipment, areas loaded, lift key, (Hevy id, Hevy type) or None, rehab-only?)
"""

STRENGTH_LIBRARY = {      # competition-lift doses (same Hevy templates as strength_plan.LIBRARY)
    "Squat (Barbell)": ("5 × 3 @ RPE 8, 3–4 min rest", ["barbell"], ["knee", "lower back", "back"], "squat", ("D04AC939", "weight_reps"), False),
    "Bench Press (Barbell)": ("5 × 3 @ RPE 8, paused, 3 min rest", ["barbell", "bench"], ["shoulder", "wrist"], "bench", ("79D0BB3A", "weight_reps"), False),
    "Deadlift (Barbell)": ("4 × 2–3 @ RPE 8, 3–4 min rest", ["barbell"], ["lower back", "back", "hamstring"], "deadlift", ("C6272009", "weight_reps"), False),
}

BENCH_VOLUME = ("Bench Press (Dumbbell)", "Incline Bench Press (Dumbbell)", "Triceps Dip (Weighted)")

STRENGTH_SLOTS = {
    "A": [("squat", ["Squat (Barbell)"], True),
          ("bench", ["Bench Press (Barbell)"], True),
          ("row", ["Bent Over Row (Barbell)", "Seated Cable Row - V Grip (Cable)", "Dumbbell Row"], False),
          ("hamstring", ["Lying Leg Curl (Machine)", "Seated Leg Curl (Machine)", "Romanian Deadlift (Barbell)"], False),
          ("core", ["Ab Wheel", "Hanging Leg Raise", "Plank"], False)],
    "B": [("deadlift", ["Deadlift (Barbell)"], True),
          ("bench volume", list(BENCH_VOLUME), False),
          ("pull", ["Pull Up (Weighted)", "Lat Pulldown (Cable)", "Chin Up"], False),
          ("posterior", ["Back Extension (Hyperextension)", "Hip Thrust (Barbell)"], False),
          ("upper back", ["Face Pull", "Band Pullaparts"], False)],
}

STRENGTH_SESSIONS = {
    "A": {"title": "Strength A · Squat & bench", "minutes": 75,
          "description": "Competition squat and paused bench at RPE 8 (2 reps left), long rests, then a row, "
                         "hamstrings and core. Leave the bar if the speed goes."},
    "B": {"title": "Strength B · Deadlift & bench volume", "minutes": 70,
          "description": "Competition deadlift at RPE 8, then lighter bench volume, a pull and the posterior chain. "
                         "Keep it away from the long run: at least a day either side."},
}
