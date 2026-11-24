"""
Strength A / B in the style of Nico Carrillo (ONE Muay Thai world champion).

His own programme (UNBREAKABLE, unbreakable.fitness) isn't public. This follows what he
says it is built on: "heavy compound lifts that turn into harder strikes and a stronger
clinch", "explosive movement", "stronger hips and core", hill sprints and energy-system
work so you "last every round", resistance bands and mobility so the body "doesn't break
down in camp". It is a template inspired by that, not his programme.

  A · Power (Carrillo-style)      jump, rotational power, heavy hinge, squat, press
                                  (bench first), pull, neck, then a short all-out sprint finisher.
  B · Running injury-proofing     the running injuries that stop training: single-leg knee
                                  control (patellofemoral), calves/soleus and Achilles, glute
                                  med (ITB, knee), hamstrings, adductors, feet/ankles (jump
                                  rope), trunk, shoulders. Neck work is in A.

Every exercise is one in Hevy's database, named exactly as Hevy names it (shins and
balance work have no Hevy exercise, so they're left out).

Shared strength_plan.py does the rest (your logged lifts first in the main slots, 4-week
rotation, injuries, gym equipment, targets). Exercises not listed here come from
strength_plan.LIBRARY; tuple shape is the same:
(dose, equipment, areas loaded, lift key, (Hevy id, Hevy type) or None, rehab-only?)
"""

STRENGTH_LIBRARY = {      # Hevy titles and template ids only
    "Air Bike": ("6 × 10 s all-out, 50 s easy", ["air_bike"], [], None, ("43573BB8", "duration"), False),
    "Sled Push": ("6 × 15 m, hard", ["sled"], ["knee", "achilles", "calf"], None, ("AC0A1BF3", "short_distance_weight"), False),
    "Rowing Machine": ("6 × 150 m hard, 60 s easy", ["rower"], ["lower back"], None, ("0222DB42", "distance_duration"), False),
    "Battle Ropes": ("6 × 20 s all-out, 40 s easy", ["battle_ropes"], ["shoulder"], None, ("084A67CA", "duration"), False),
    "Burpee": ("6 × 8, fast, 30 s rest", [], ["shoulder", "wrist", "knee"], None, ("BB792A36", "reps_only"), False),
    "Hanging Leg Raise": ("3 × 10, no swing", ["pullup_bar"], ["shoulder"], "leg_raise", ("F8356514", "reps_only"), False),
    "Band Pullaparts": ("2 × 20", ["band"], [], None, ("E8D86EE8", "reps_only"), False),
    "Face Pull": ("2 × 15", ["cable"], [], "face_pull", ("BE640BA0", "weight_reps"), False),
    # B: running injury prevention
    "Step Up": ("3 × 10 each leg, 3 s lowering", ["box|bench"], ["knee"], None, ("128A2381", "reps_only"), False),
    "Dumbbell Step Up": ("3 × 8 each leg", ["box|bench", "dumbbells"], ["knee"], None, ("BF6ECE89", "weight_reps"), False),
    "Assisted Pistol Squats": ("3 × 6 each leg, slow", [], ["knee"], None, ("5BFF35BA", "reps_only"), False),
    "Wall Sit": ("4 × 45 s (isometric)", [], [], None, ("C8706C80", "duration"), True),
}

STRENGTH_SLOTS = {
    "A": [("jump", ["Box Jump", "Jump Squat", "Lateral Box Jump"], False),
          ("rotation", ["Ball Slams", "Landmine 180", "Cable Twist (Down to up)", "Russian Twist (Weighted)"], False),
          ("hinge", ["Deadlift (Trap bar)", "Deadlift (Barbell)", "Romanian Deadlift (Barbell)", "Romanian Deadlift (Dumbbell)"], True),
          ("squat", ["Squat (Barbell)", "Front Squat", "Bulgarian Split Squat (Barbell)", "Leg Press Horizontal (Machine)", "Leg Press (Machine)", "Goblet Squat"], True),
          ("press", ["Bench Press (Barbell)", "Push Press", "Single Arm Landmine Press (Barbell)", "Triceps Dip (Weighted)", "Bench Press (Dumbbell)", "Push Up"], True),
          ("pull", ["Pull Up (Weighted)", "Bent Over Row (Barbell)", "Chin Up", "Lat Pulldown (Cable)", "Dumbbell Row"], True),
          ("neck", ["Lying Neck Curls (Weighted)", "Lying Neck Extension (Weighted)", "Lying Neck Curls", "Lying Neck Extension"], False),
          ("finisher", ["Air Bike", "Sled Push", "Rowing Machine", "Battle Ropes", "Burpee"], False)],
    "B": [("single-leg", ["Step Up", "Dumbbell Step Up", "Assisted Pistol Squats", "Wall Sit"], False),
          ("calf", ["Seated Calf Raise", "Single Leg Standing Calf Raise", "Standing Calf Raise (Dumbbell)", "Standing Calf Raise"], False),
          ("glute med", ["Hip Abduction (Machine)", "Lateral Band Walks", "Hip Abduction (Cable)", "Clamshell"], False),
          ("hamstring", ["Nordic Hamstrings Curls", "Single Leg Romanian Deadlift (Dumbbell)", "Lying Leg Curl (Machine)", "Glute Bridge"], False),
          ("adductor", ["Hip Adduction (Machine)", "Hip Adduction (Cable)", "Lateral Lunge"], False),
          ("feet", ["Jump Rope"], False),
          ("core", ["Cable Core Pallof Press", "Dead Bug", "Side Plank", "Hanging Leg Raise", "Bird Dog"], False),
          ("structure", ["Band Pullaparts", "Face Pull"], False)],
}

STRENGTH_SESSIONS = {
    "A": {"title": "Strength A · Power (Carrillo-style)", "minutes": 50,
          "description": "Nico Carrillo-style: explosive and rotational work first while you're fresh, then heavy compound "
                         "lifts for harder strikes and a stronger clinch (1–2 reps in reserve), then a short all-out "
                         "finisher so you last every round."},
    "B": {"title": "Strength B · Running injury-proofing", "minutes": 40,
          "description": "The injuries that stop runners: slow single-leg work for the knees, calves and Achilles, glute med "
                         "for the hips and IT band, hamstrings, adductors, feet and ankles. Controlled tempo, no grinding — "
                         "it should leave your legs fresh for running."},
}
