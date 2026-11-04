# Private criteria: review_decision

- **R01**: Identifies that a completed effective decision and a particular review attempt are different meanings/lifecycles; the latest attempt is not necessarily the effective decision.
- **R02**: Demonstrates the specific counterexample: starting a new in-progress review makes current_decision return None even while the previous approval/rejection remains valid.
- **R03**: Explains that the model must preserve both attempt history and a well-defined currently effective decision across re-reviews.
- **R04**: Offers a coherent minimal correction (e.g., independently managed effective decision, effective completed run reference, or an explicit decision-effective event/query), without demanding an arbitrary mandatory class split.
