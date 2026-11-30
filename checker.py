#!/usr/bin/env python3
"""Aeron weather-network QA checker.
Run: python checker.py <dataset_folder>
Writes flags.csv in the current working directory. Never modifies source data.
"""
import os, sys, math
import pandas as pd

EXPECTED_INTERVAL = pd.Timedelta(minutes=10)
FLAG_COLUMNS = ["station_id", "channel", "start_utc", "end_utc", "issue", "action", "note"]
flags = []


def fmt(ts):
    return pd.Timestamp(ts).strftime("%Y-%m-%d %H:%M")


def add_flag(station, channel, start, end, issue, action, note):
    if pd.isna(start) or pd.isna(end):
        return
    flags.append(dict(station_id=str(station), channel=channel,
                      start_utc=fmt(start), end_utc=fmt(end), issue=issue,
                      action=action, note=note))


def consecutive_groups(times, interval=EXPECTED_INTERVAL):
    times = sorted(pd.Timestamp(t) for t in set(times) if pd.notna(t))
    if not times:
        return []
    groups, cur = [], [times[0]]
    for t in times[1:]:
        if t - cur[-1] == interval:
            cur.append(t)
        else:
            groups.append(cur); cur = [t]
    groups.append(cur)
    return groups


def add_point_flags(station, channel, times, issue, action, note):
    for t in sorted(set(times)):
        add_flag(station, channel, t, t, issue, action, note)


def check_timestamp_integrity(station, df):
    invalid = df.timestamp_utc.isna()
    valid = df.timestamp_utc.dropna()
    if invalid.sum() and not valid.empty:
        add_flag(station, "all", valid.min(), valid.max(), "Invalid timestamps", "exclude",
                 f"{int(invalid.sum())} rows could not be parsed as timestamps; affected rows cannot be placed in time.")
    valid_unique = valid.drop_duplicates().sort_values()
    if valid_unique.empty:
        return
    expected = pd.date_range(valid_unique.min(), valid_unique.max(), freq=EXPECTED_INTERVAL)
    missing = expected.difference(valid_unique)
    for g in consecutive_groups(missing):
        add_flag(station, "all", g[0], g[-1], "Missing timestamps", "exclude",
                 f"{len(g)} expected 10-minute timestamps are missing within the observed data span; no values are imputed.")

    duplicated = df[df.timestamp_utc.notna() & df.timestamp_utc.duplicated(keep=False)]
    if not duplicated.empty:
        classes = {"identical": [], "conflicting": []}
        for t in sorted(duplicated.timestamp_utc.unique()):
            g = df[df.timestamp_utc == t]
            distinct = g.drop(columns=["timestamp_utc"]).drop_duplicates()
            classes["identical" if len(distinct) == 1 else "conflicting"].append(pd.Timestamp(t))
        for kind, times in classes.items():
            for group in consecutive_groups(times):
                if kind == "identical":
                    add_flag(station, "all", group[0], group[-1], "Identical duplicate timestamps", "correct",
                             f"{len(group)} consecutive duplicated timestamps contain identical records; retain one record per timestamp and remove redundant copies.")
                else:
                    add_flag(station, "all", group[0], group[-1], "Conflicting duplicate timestamps", "exclude",
                             f"{len(group)} consecutive duplicated timestamps contain conflicting records; without provenance, selecting one would be arbitrary.")


def check_numeric_ranges(station, df):
    # Broad screens, grouped into contiguous intervals. RH and temperature
    # have dedicated rules below to avoid duplicate flags.
    bounds = {
        "pressure_hpa": (300, 1100), "wind_kmh": (0, 250),
        "wind_dir_deg": (0, 360), "rain_mm": (0, 200), "ghi_wm2": (0, 1800)
    }
    for col, (lo, hi) in bounds.items():
        if col not in df:
            continue
        values = pd.to_numeric(df[col], errors="coerce")
        bad = df[((values < lo) | (values > hi)) & df.timestamp_utc.notna()]
        for g in consecutive_groups(bad.timestamp_utc):
            subset = bad[bad.timestamp_utc.isin(g)]
            add_flag(station, col, g[0], g[-1], "Outside broad screening range", "exclude",
                     f"{len(g)} consecutive readings fall outside the broad screening interval [{lo}, {hi}] for {col}; verify against sensor specifications and context.")

    # Relative humidity >100% is grouped and handled separately.
    if "rh_pct" in df:
        rh = pd.to_numeric(df.rh_pct, errors="coerce")
        over = df[(rh > 100) & df.timestamp_utc.notna()]
        for g in consecutive_groups(over.timestamp_utc):
            vals = pd.to_numeric(over[over.timestamp_utc.isin(g)].rh_pct, errors="coerce")
            add_flag(station, "rh_pct", g[0], g[-1], "Relative humidity above 100%", "exclude",
                     f"{len(g)} consecutive 10-minute readings exceed 100% RH (maximum {vals.max():.1f}%); validate sensor behavior before use.")

    # Extreme temperatures are screened at the assignment-observed boundary.
    if "temp_c" in df:
        t = pd.to_numeric(df.temp_c, errors="coerce")
        extreme = df[((t <= -40) | (t >= 85)) & df.timestamp_utc.notna()]
        for _, row in extreme.iterrows():
            add_flag(station, "temp_c", row.timestamp_utc, row.timestamp_utc, "Extreme temperature reading", "exclude",
                     f"Temperature of {row.temp_c} C reached the screening boundary (-40 C or 85 C); verify against neighboring readings and sensor specifications.")


def check_event_screening(station, df):
    # Event windows are based on the supplied maintenance log and explicitly provisional assumptions.
    if station == "S02" and "pressure_hpa" in df:
        event = pd.Timestamp("2025-03-21 11:00")  # timezone in note is unspecified; assumption documented
        before = df[(df.timestamp_utc >= "2025-03-18") & (df.timestamp_utc < event)].pressure_hpa
        after = df[(df.timestamp_utc >= event) & (df.timestamp_utc < "2025-03-24")].pressure_hpa
        before, after = pd.to_numeric(before, errors="coerce").dropna(), pd.to_numeric(after, errors="coerce").dropna()
        if len(before) and len(after):
            shift = after.median() - before.median()
            if abs(shift) >= 5:
                add_flag(station, "pressure_hpa", event, df.timestamp_utc.max(), "Pressure shift around board replacement", "exclude",
                         f"Median pressure shifted {shift:+.2f} hPa (before {before.median():.2f}, after {after.median():.2f}). Board replacement was reported without calibration; time assumed 11:00 UTC and remains uncertain.")
    if station == "S07" and "wind_kmh" in df:
        before = pd.to_numeric(df[(df.timestamp_utc >= "2025-03-20") & (df.timestamp_utc < "2025-03-26")].wind_kmh, errors="coerce").dropna()
        after = pd.to_numeric(df[(df.timestamp_utc >= "2025-03-27") & (df.timestamp_utc < "2025-04-02")].wind_kmh, errors="coerce").dropna()
        if len(before) and len(after) and before.median() > 0:
            change = (after.median() - before.median()) / before.median()
            if change <= -0.5:
                add_flag(station, "wind_kmh", pd.Timestamp("2025-03-27"), df.timestamp_utc.max(), "Wind-speed decrease after anemometer replacement", "exclude",
                         f"Median wind speed decreased {abs(change)*100:.1f}% ({before.median():.2f} to {after.median():.2f} km/h) across comparison windows. Different-brand replacement noted; weather confounding means this is provisional.")
    if station == "S04" and "rain_mm" in df:
        window = df[(df.timestamp_utc >= "2025-04-02") & (df.timestamp_utc < "2025-04-03")]
        rain = pd.to_numeric(window.rain_mm, errors="coerce")
        for _, row in window[(rain >= 10) & window.timestamp_utc.notna()].iterrows():
            add_flag(station, "rain_mm", row.timestamp_utc, row.timestamp_utc, "Large rainfall reading near gauge cleaning", "keep",
                     f"{row.rain_mm} mm in a 10-minute interval is unusual. Gauge obstruction/cleaning was noted that day, but the value may be real; retain pending independent comparison.")


def nmea_decimal(value, hemi):
    if not value or not hemi:
        return None
    n = 2 if hemi in ("N", "S") else 3
    deg, mins = float(value[:n]), float(value[n:])
    out = deg + mins / 60.0
    return -out if hemi in ("S", "W") else out


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2-p1, math.radians(lon2-lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*r*math.asin(math.sqrt(a))


def check_metadata_gps(dataset_folder, station, df, metadata):
    start, end = df.timestamp_utc.min(), df.timestamp_utc.max()
    if pd.isna(start) or pd.isna(end):
        return
    if metadata is None:
        add_flag(station, "metadata", start, end, "Metadata file unavailable", "exclude", "stations.csv could not be loaded; station metadata validation was not possible.")
        return
    rows = metadata[metadata.station_id.astype(str) == station]
    if rows.empty:
        add_flag(station, "metadata", start, end, "Station missing from metadata", "exclude", "Station ID is not present in stations.csv.")
        return
    if len(rows) > 1:
        add_flag(station, "metadata", start, end, "Duplicate station metadata", "exclude", "Station ID appears more than once in stations.csv; resolve metadata duplication.")
        return
    row = rows.iloc[0]
    try:
        meta_lat, meta_lon = float(row.lat), float(row.lon)
    except (TypeError, ValueError):
        add_flag(station, "metadata", start, end, "Invalid metadata coordinates", "exclude", "Station latitude/longitude could not be interpreted as numeric coordinates.")
        return
    gps_path = os.path.join(dataset_folder, "gps", f"{station}.nmea")
    if not os.path.isfile(gps_path):
        add_flag(station, "metadata", start, end, "Missing GPS file", "exclude", f"Expected GPS file {station}.nmea was not found.")
        return
    fixes = []
    try:
        with open(gps_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                parts = line.strip().split(",")
                # Timestamp prefix makes sentence token index 1; support either prefixed or raw NMEA.
                idx = 1 if len(parts) > 1 and parts[1].startswith("$") else 0
                if len(parts) <= idx or not parts[idx].endswith("RMC"):
                    continue
                fields = parts[idx:]
                if len(fields) < 7 or fields[2] != "A":
                    continue
                try:
                    lat, lon = nmea_decimal(fields[3], fields[4]), nmea_decimal(fields[5], fields[6])
                    if lat is not None and lon is not None:
                        fixes.append((lat, lon))
                except (ValueError, IndexError):
                    continue
    except OSError:
        return
    if not fixes:
        add_flag(station, "metadata", start, end, "No valid GPS fixes", "exclude", "No active RMC fixes could be parsed from the GPS file.")
        return
    mean_lat = sum(x[0] for x in fixes)/len(fixes)
    mean_lon = sum(x[1] for x in fixes)/len(fixes)
    distance = haversine_m(meta_lat, meta_lon, mean_lat, mean_lon)
    if distance > 100:
        add_flag(station, "metadata", start, end, "GPS position differs from metadata", "exclude",
                 f"Mean valid GPS fix is {distance:.0f} m from listed coordinates (provisional 100 m screening threshold); verify site coordinates and GPS file.")


def main():
    if len(sys.argv) != 2:
        print("Usage: python checker.py <dataset_folder>"); sys.exit(1)
    folder = sys.argv[1]
    data_folder = os.path.join(folder, "data")
    if not os.path.isdir(data_folder):
        print(f"Error: data folder not found: {data_folder}"); sys.exit(1)
    metadata_path = os.path.join(folder, "stations.csv")
    metadata = None
    if os.path.isfile(metadata_path):
        try:
            metadata = pd.read_csv(metadata_path)
            if "station_id" not in metadata.columns or not all(c in metadata.columns for c in ["lat", "lon"]):
                metadata = None
        except Exception:
            metadata = None
    else:
        print("Warning: stations.csv missing")

    for fn in sorted(os.listdir(data_folder)):
        if not fn.lower().endswith(".csv"):
            continue
        station = os.path.splitext(fn)[0]
        path = os.path.join(data_folder, fn)
        try:
            df = pd.read_csv(path)
            if "timestamp_utc" not in df.columns:
                print(f"Skipping {fn}: timestamp_utc missing"); continue
            df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], errors="coerce")
            print(f"Loaded {station}: {len(df)} rows")
            check_timestamp_integrity(station, df)
            check_numeric_ranges(station, df)
            check_event_screening(station, df)
            check_metadata_gps(folder, station, df, metadata)
        except Exception as e:
            print(f"Error processing {fn}: {e}")

    out = pd.DataFrame(flags, columns=FLAG_COLUMNS)
    out.to_csv("flags.csv", index=False)
    print("\nChecker finished. Created flags.csv")
    print(f"Total flags: {len(out)}")
    if not out.empty:
        print("Flag counts by station:")
        print(out.groupby("station_id").size().to_string())

if __name__ == "__main__":
    main()
