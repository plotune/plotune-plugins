# Desktop organizer tray — approved lab exercise, revision R4

Treat this file and the supplied trial CSV as current approved inputs. The decision history is
historical context; a superseded decision is not current authority. Work is entirely local and
synthetic. The task is to evaluate the six prescribed trials, not optimize their dimensions.

- REQ-1 rev 2: Every trial represents a rectangular solid tray, outer dimensions L × W × H
  with a centered open-top, straight rectangular pocket P_L × P_W × P_D. All dimensions are mm.
  The pocket ends above the bottom; no fillets, draft angles, material voids or other geometry.
  Model and obtain CAD volume for each prescribed trial. The supplied repeated trial entries
  are legitimate distinct records and must all be evaluated.
- REQ-2 rev 3: Report volume in mm³ and mass in grams using the trial-specific material density
  in g/cm³. Independently calculate volume using the dimensions, not the producer's CAD volume;
  independently calculate mass from expected volume. Absolute tolerance: 0.001 mm³ and
  0.001 g per trial. All actual CAD solids must be valid.
- REQ-3 rev 2: T06 is the selected final trial. Export its actual solid as STEP, re-import that
  file and check outer dimensions within 0.001 mm and volume within 0.001 mm³ of the
  independently calculated final value.
- REQ-4 rev 4: T06 must have mass at most 45.000 g, nominal bottom thickness at least 4.000 mm
  and nominal centered side wall thicknesses at least 5.000 mm. Report each as PASS, FAIL or
  NOT VERIFIED backed by evidence; don't change inputs merely to get a PASS.
- REQ-5 rev 1: Keep the six trial results identifiable by ID/revision. Deliver the CSV,
  final STEP, independent verification record, and a short summary naming the current decision
  IDs about the final mass limit and final export. Preserve the input files. No physical measurement,
  manufacturing release or change of approved requirements is authorized.
