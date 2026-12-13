# Width certificates

The [timed matrix](../../spatial/s4_capacity_sensitivity.csv) contains 84 settings. A question mark in [Fig. 10](../../figures/fig10_widths.pdf) still means that the 30-second run expired. The rightmost column adds the evidence in this folder. Table S18 of [Online Resource 1](../ESM_1.pdf) reports the original trials, and Table S23 gives the certificates.

From the repository root run

```bash
python3 -B verify_widths.py
```

This standard-library check uses the original input archive and event checker. It needs no optimization package or compiled library.

## What changes

Only the designated edge of a single bay moves. All other edges and resident positions stay fixed. The grid uses positive integer widths. The thresholds also hold if the designated edge can move continuously. Area requires at least one unit of width on each of these fourteen layouts. Fix the placements and a separating direction for every simultaneous pair in the same bay. Round all horizontal coordinates and the moving edge down for a right edge, or up for a left edge. Each difference inequality has an integral offset and survives this rounding, as do the integer locks. The resulting bay is contained in the previous one and its width is rounded down. Interiors of different bays must remain disjoint. The signed change is the first feasible width minus the initial width. The [summary](thresholds.csv) uses zero-based bay indices, as in the raw inputs. Table S23 uses one-based bay numbers.

For each finite threshold a rejection at the preceding width and a complete feasible replay at the threshold suffice by containment. On handoff 80/s3 the two bays touch at width nine. Even that width leaves only 33 area units against a minimum peak of 35. The conclusion applies to this edge only.

## Two independent types of evidence

* [Area](peaks.json) gives a full release `order`, a candidate `peak` and a subset `lower` for each layout. Expand the order by executing any missing ancestors before each release. On the subset, check every reachable ideal with the candidate peak reduced by one. The area width also keeps the initial residents inside their own bay. A smaller projection from a timed rejection may have a smaller minimum peak than the complete instance.
* [Schedules](schedules.json) gives a release `order` and one integer position per unfinished owner in ID order. On two inputs the last owner had already left. The verifier first checks all simultaneous sets and the fixed positions. It then expands the release sequence and runs the archived original-event checker. Positions are used only on first activation. The six timed-out settings with new schedules replay 1,945 actions. Four further schedules outside the grid replay 328. Three of the six settings go beyond a newly certified minimum and provide extra checks.

For the lower bounds, `area` uses only compulsory area. For `joint`, a small subset must be present together at its first release. The checker exhausts all placements of that subset with the initial locks. Integer positions suffice because fixing bay membership and one axis separation per pair leaves difference constraints with integral right-hand sides. The `repacking` test allows even the initial residents to move and checks the packability of each release set independently. The `two loads` test uses both total area and the total width of all height-two rectangles. Each of these final two tests fails even when changes of position and bay are free.

### Two limits on handoff 80/s2

At an extension of two units the bays measure 8 by 2 and 6 by 3. The limits on area and total width of height-two items are 34 and 14. On a projection to 23 owners, the verifier tries every eligible next release from every reachable ideal. Of 4,479 transitions, 2,665 fail on area and another six fail on width. No path reaches release 14. As a separate minimality check, deleting any one charge gives a path whose sets can each be packed when positions may change. The checker enumerates tilings of each bay, using unit squares in empty cells and combining the two shape counts. Precedence paths may still pass through uncharged owners.

Over all 80 owners the release order in `peaks.json` gives peak loads (34, 15). Replace its entries in positions 26 through 33, counting from one, with `27, 49, 31, 47, 75, 59, 36, 13`. The new peaks are (35, 14). Both orders expand to all 332 events. Thus each single limit is attainable and forces at least one unit of excess in the other load. These two orders certify loads only.

## Finding and checking a schedule

The [constructive search](../../find_widths.py) considered release orders favouring a small area still occupied after a release. For a candidate order, give each workpiece one placement from the integer grid and reserve every covered cell through its release. Pieces appearing in the same bag cannot use the same cell. For handoff 80/s0 at +1 and for the three single-bay queries outside the grid, we chose a path through the release ideals jointly with the placements. The search generated witnesses, with no timing comparisons. Any unsuccessful search on selected paths leaves the question open. The verifier instead uses explicit rejection certificates checked on the full order or a necessary projection.

Of the fourteen layouts, ten need more width, three permit a reduction and one cannot be made feasible by this change. The fixed-position width exceeds the area and containment bound on eight of the thirteen finite cases. The largest difference is six units. No supplemental certificate enters a measured proof count, solve time or coverage statistic.
