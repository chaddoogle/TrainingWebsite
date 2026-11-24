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
                                  med (ITB, knee), hamstrings, adductors, shins, feet and
                                  balance, trunk. Neck work moves to A.

Shared strength_plan.py does the rest (your logged lifts first in the main slots, 4-week
rotation, injuries, gym equipment, targets). Exercises not listed here come from
strength_plan.LIBRARY; tuple shape is the same:
(dose, equipment, areas loaded, lift key, (Hevy id, Hevy type) or None, rehab-only?)
"""

STRENGTH_LIBRARY = {
    "Landmine rotations": ("3 × 6 each side, fast", ["landmine|barbell"], ["lower back", "shoulder"], None, ("923874CA", "weight_reps"), False),
    "Band rotational punches": ("3 × 8 each side, snap", ["band|cable"], ["shoulder"], None, None, False),
    "Air bike sprints": ("6 × 10 s all-out, 50 s easy", ["air_bike"], [], None, ("43573BB8", "duration"), False),
    "Sled push": ("6 × 15 m, hard", ["sled"], ["knee", "achilles", "calf"], None, ("AC0A1BF3", "short_distance_weight"), False),
    "Kettlebell swing intervals": ("6 × 15 s hard, 45 s easy", ["kettlebell"], ["lower back"], None, None, False),
    "Shadow boxing sprints": ("6 × 15 s all-out, 45 s easy", [], [], None, None, False),
    "Hanging leg raise": ("3 × 10, no swing", ["pullup_bar"], ["shoulder"], "leg_raise", ("F8356514", "reps_only"), False),
    "Band pull-aparts": ("2 × 20", ["band"], [], None, ("E8D86EE8", "reps_only"), False),
    "Face pulls": ("2 × 15", ["cable|band"], [], "face_pull", ("BE640BA0", "weight_reps"), False),
    "Hip mobility flow": ("5 min: 90/90, couch stretch, deep squat hold", [], [], None, None, False),
    # B: running injury prevention
    "Lateral step-downs": ("3 × 10 each leg, 3 s down", ["box|bench"], ["knee"], None, None, False),
    "Dumbbell step-ups": ("3 × 8 each leg", ["box|bench", "dumbbells|kettlebell"], ["knee"], None, ("BF6ECE89", "weight_reps"), False),
    "Assisted pistol squat": ("3 × 6 each leg, slow", [], ["knee"], None, ("5BFF35BA", "reps_only"), False),
    "Spanish squat hold": ("4 × 30 s", ["band"], [], None, None, True),
    "Eccentric heel drops": ("3 × 15 each leg, 3 s down, straight and bent knee", [], ["achilles", "calf"], None, None, False),
    "Hip abduction": ("3 × 12–15", ["adductor|cable"], ["hip"], "hip_abductor", ("F4B4C6EE", "weight_reps"), False),
    "Lateral band walks": ("3 × 12 steps each way", ["band"], ["hip"], None, ("EC02979E", "reps_only"), False),
    "Side-lying hip abduction": ("3 × 15 each side, slow", [], [], None, None, False),
    "Single-leg balance reaches": ("3 × 5 each direction, each leg", [], ["ankle"], None, None, False),
    "Short foot & toe yoga": ("2 × 10 each foot", [], [], None, None, False),
}

STRENGTH_SLOTS = {
    "A": [("jump", ["Box jumps", "Broad jumps", "Squat jumps"], False),
          ("rotation", ["Rotational med-ball throws", "Landmine rotations", "Band rotational punches", "Med-ball slam"], False),
          ("hinge", ["Trap-bar deadlift", "Deadlift", "Romanian deadlift", "Dumbbell RDL"], True),
          ("squat", ["Back squat", "Front squat", "Rear-foot-elevated split squat", "Leg press", "Goblet squat"], True),
          ("press", ["Bench press", "Push press", "Landmine press", "Weighted dips", "Dumbbell bench press", "Push-ups"], True),
          ("pull", ["Weighted pull-ups", "Barbell row", "Chin-ups", "Lat pulldown", "Dumbbell row"], True),
          ("neck", ["Neck harness", "Band neck work", "Lying neck curls & extensions"], False),
          ("finisher", ["Air bike sprints", "Sled push", "Kettlebell swing intervals", "Shadow boxing sprints"], False)],
    "B": [("single-leg", ["Lateral step-downs", "Dumbbell step-ups", "Assisted pistol squat", "Spanish squat hold"], False),
          ("calf", ["Bent-knee calf raise (soleus)", "Eccentric heel drops", "Single-leg calf raise", "Isometric calf hold"], False),
          ("glute med", ["Hip abduction", "Lateral band walks", "Side-lying hip abduction"], False),
          ("hamstring", ["Nordic hamstring curl", "Single-leg RDL", "Lying leg curl", "Isometric hamstring bridge"], False),
          ("adductor", ["Copenhagen plank", "Adductor machine", "Adductor squeeze (ball)"], False),
          ("shin", ["Tibialis raises"], False),
          ("foot", ["Single-leg balance reaches", "Short foot & toe yoga"], False),
          ("core", ["Pallof press", "Dead bug", "Side plank", "Hanging leg raise"], False)],
}

STRENGTH_SESSIONS = {
    "A": {"title": "Strength A · Power (Carrillo-style)", "minutes": 50,
          "description": "Nico Carrillo-style: explosive and rotational work first while you're fresh, then heavy compound "
                         "lifts for harder strikes and a stronger clinch (1–2 reps in reserve), then a short all-out "
                         "finisher so you last every round."},
    "B": {"title": "Strength B · Running injury-proofing", "minutes": 40,
          "description": "The injuries that stop runners: slow single-leg work for the knees, calves and Achilles, glute med "
                         "for the hips and IT band, hamstrings, adductors, shins and feet. Controlled tempo, no grinding — "
                         "it should leave your legs fresh for running."},
}
