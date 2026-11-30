# Decisions

## 1. Technician visit

I would send the technician to **S05 (Eastside Rec Centre)** first. Its humidity readings are persistently above 100% (451 readings, from March 7 to March 11), and the station's reported GPS position is about 20 km from its metadata location. These are two separate concerns, and neither alone proves the equipment is faulty. At the site, I would first verify the station's physical location and GPS/logger configuration against the station record, then inspect the humidity sensor and its wiring/shield for moisture or damage and compare it with a trusted handheld instrument.

My second choice is **S06**. Its logger has conflicting records at duplicate timestamps over a period on March 24, so those observations cannot safely be resolved from the data alone. I would inspect logger clock/storage behavior and preserve the original records. S05 is my first choice because it has multiple independent concerns that warrant checking in person.

## 2. Least-certain flags

- **S02 pressure shift:** The pressure level appears to shift around the logged pressure-board replacement on March 21. The maintenance time zone is unclear and the board was not calibrated, so I treat this as provisional rather than proof of a faulty sensor. A calibrated reference pressure measurement and confirmation of the actual replacement time would help settle it.
- **S07 wind shift:** Wind readings appear lower after the anemometer replacement, but the before/after comparison is also affected by weather and the replacement instrument's make/model. I would compare it with a nearby trusted station or a temporary reference anemometer and verify the replacement specification and installation.

## 3. AI-assisted work and an error I caught

AI helped me draft and iterate on the checker. During development, an earlier version used the wrong humidity column name (`humidity_pct`) instead of the dataset's actual `rh_pct`. I caught this by checking the CSV headers and the code's output, and corrected the column reference. This reinforced that I needed to validate AI-generated code against the actual data and not assume it was correct.

## 4. If this were scaled to 500 stations next year

I would automate repeatable checks such as timestamp parsing, missing intervals, duplicate timestamps, physical-range screening, GPS-vs-metadata comparison, and candidate change-point detection. I would keep maintenance-aware checks and flag explanations, but make thresholds and station-specific event rules configurable instead of hard-coded. I would avoid automatically declaring a sensor faulty when the evidence is ambiguous; those cases should be marked provisional and sent for review. I would also retain raw data and make corrections traceable.

## 5. Solar noon at S04 on March 20, 2025 (rough calculation)

S04 longitude is approximately **−105.146°**. Every 15° of longitude corresponds to about one hour, so the longitude gives an offset of:

105.146 ÷ 15 ≈ 7.01 hours (west of Greenwich).

Ignoring the equation-of-time adjustment, solar noon is approximately 12:00 local mean solar time, which gives:

12:00 UTC + 7.01 hours ≈ **19:00 UTC**.

The equation of time shifts apparent solar noon by several minutes; a rough estimate for this date is around **19:07 UTC**. This is useful for checking whether the daily peak in solar irradiance (GHI) occurs near the expected midday solar window, rather than assuming it should peak at 12:00 UTC.
