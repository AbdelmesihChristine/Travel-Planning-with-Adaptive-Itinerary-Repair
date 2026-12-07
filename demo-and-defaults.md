# Demo walkthrough and default settings

This file explains the two examples printed by `python main.py demo` and why we chose our default settings. Place names and numbers come from `city.json`.

## Default settings

- **Budget: 130.** Hotel 1 (85) + transit pass (10) + Museum, Garden and Gallery (15 + 8 + 12) is exactly 130, so the best day just fits.
- **Start time: 09:00.** Most attractions open at 09:00.
- **Time available: 243 minutes (back by 13:03).** The first plan returns at 12:56, only 7 minutes early, so one detour can push out the last stop. This is what makes closures matter.
- **Must-see places: none.** The planner chooses freely. We use must-sees in Demo 2 and in validation.
- **Travel penalty (λ): 0.07 per minute.** About 14 minutes of travel equals 1 preference point, so travel only breaks close ties.
- **Drop penalty (μ): 3.5 per dropped stop.** Used only during repair. It is larger than a 1 to 2 point preference difference, so a repair does not swap stops for a tiny gain. It is smaller than the lowest attraction preference (6), so a stop that no longer fits still gets replaced.

We balanced the two penalties on purpose. A typical day has about 50 minutes of travel, and 0.07 × 50 ≈ 3.5, so a full day of travel costs about the same as dropping one planned stop. Preferences still matter most.

## Demo 1: the repair succeeds

**Setup:** budget 130, 09:00 to 13:03, no must-sees. The Museum–Garden road (`A1-A2`) is closed, but the traveller does not know it yet.

**Initial plan:** Hotel 1 → Museum → Botanical Garden → Art Gallery → Hotel 1. It costs 130 and returns at 12:56. Utility is 27.43: preferences 5 + 9 + 8 + 9 = 31, minus 0.07 × 51 minutes of travel.

**09:10 at the Museum:** the closure is discovered. The Garden is now only reachable through the Historic Site, which adds 9 minutes, and the plan only had 7 to spare.

- **Fixed:** takes the detour to the Garden (10:36 to 11:26). The Gallery would then bring it home at 13:05, 2 minutes late, so it skips the Gallery.
  Result: Museum and Garden. Score 17, spent 118, home at 11:48.
- **Adaptive:** re-plans at 09:10. It keeps the Gallery, drops the Garden (paying the 3.5 drop penalty) and adds the Historic Site, which is on the detour.
  Result: Museum, Gallery and Historic Site. Score 25, spent 128, home at 13:01.

**Takeaway:** repair turns a 2-stop day into a 3-stop day without breaking any rule.

## Demo 2: the repair fails

**Setup:** budget 130, 09:00 to 13:45 (285 minutes), must-see Museum and Theatre. The Historic Site–Theatre road (`A4-A7`) is closed, but the traveller does not know it yet.

**Initial plan:** Hotel 1 → Museum → City Park → Theatre → Hotel 1. It costs 130 and returns at exactly 13:45.

**10:29 at the Historic Site:** the closure is discovered. The Theatre opens at 12:00 and takes 80 minutes, so the earliest it can end is 13:20. Without `A4-A7`, the trip home takes 29 minutes, arriving at 13:49, 4 minutes late. The Theatre no longer fits.

- **Fixed:** visits the City Park, skips the Theatre and goes home. It misses a must-see without reporting it.
  Result: Museum and City Park. Score 15, home at 11:45.
- **Adaptive:** every plan without the Theatre breaks the must-see rule, and every plan with it returns late. It reports that the repair failed and goes back to the hotel.
  Result: Museum only. Score 9, home at 10:44.

**Takeaway:** when no valid plan exists, our planner says so instead of quietly breaking a rule. The fixed traveller scores higher here only because it dropped a place the user required.
