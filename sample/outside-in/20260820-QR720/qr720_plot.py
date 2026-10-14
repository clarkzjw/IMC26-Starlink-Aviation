import xml.etree.ElementTree as ET
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from typing import cast

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from cartopy.mpl.geoaxes import GeoAxes
from matplotlib.lines import Line2D
from scipy.interpolate import interp1d

inside_out_targets = ["10.0.0.1", "143.105.219.1"]
inside_out_data_dir = Path("inside-out")

outside_in_targets = ["2605:59c0:700e:d00::1", "2605:59c0:700c:900::1"]
outside_in_data_dir = Path("outside-in")

fr24_csv = "QR720_41463d81.csv"
pop_json = "pop.json"
gateway_kml = "Unofficial Starlink Global Gateways & PoPs.kml"


def load_cf_colo():
    df_cf = pd.read_csv(inside_out_data_dir / "cf_ray.csv")
    df_cf = df_cf.dropna(subset=["colo"]).sort_values(by="timestamp")
    runs = (df_cf["colo"] != df_cf["colo"].shift()).cumsum()
    df_cf_colo = df_cf.groupby(runs).first().reset_index(drop=True)
    df_cf_colo["timestamp"] = pd.to_datetime(
        df_cf_colo["timestamp"], unit="s", utc=True
    )
    return df_cf_colo[["timestamp", "colo"]]


def plot_vertical_marks(
    ax, df_marks, column, prefix="", linestyle="--", y=1.0, rotation=0
):
    values = df_marks[column].unique()
    colors = dict(zip(values, plt.cm.tab10(range(len(values)))))

    for _, row in df_marks.iterrows():
        value = row[column]
        ax.axvline(
            row["timestamp"],
            color=colors[value],
            linestyle=linestyle,
            linewidth=1.5,
        )
        ax.annotate(
            f"{prefix}{value}",
            xy=(row["timestamp"], y),
            xycoords=("data", "axes fraction"),
            xytext=(2, -2),
            textcoords="offset points",
            ha="left",
            va="top",
            fontsize=8,
            rotation=rotation,
            color=colors[value],
        )


def plot_inside_out_ping():
    df_cf_colo = load_cf_colo()

    for target in inside_out_targets:
        df_ping = pd.read_csv(inside_out_data_dir / f"ping_{target}.csv")
        df_ping["timestamp"] = pd.to_datetime(df_ping["timestamp"], unit="s", utc=True)

        fig = plt.figure(figsize=(18, 6))
        ax = fig.add_subplot(1, 1, 1)
        ax.plot(
            df_ping["timestamp"],
            df_ping["rtt"],
            marker=".",
            linestyle="None",
            markersize=1,
        )

        ax.set_xlabel("Timestamp (UTC)")
        ax.set_ylabel("RTT (ms)")
        ax.set_xlim(df_ping["timestamp"].min(), df_ping["timestamp"].max())
        if target == "10.0.0.1":
            ax.set_ylim(0, 50)
        else:
            ax.set_ylim(0, 200)
            plot_vertical_marks(
                ax, df_cf_colo, "colo", prefix="CF-", linestyle=":", y=0.93
            )

        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
        ax.xaxis.set_major_locator(mdates.MinuteLocator(interval=60))

        plt.title(f"Inside-out Ping to {target} over Time")
        plt.legend(loc="best")
        plt.tight_layout()
        plt.savefig(inside_out_data_dir / f"inside_out_ping_{target}.png")
        plt.close()


def interpolate_circular(timestamps, directions, new_timestamps):
    """Interpolate heading (0-360 deg) via sin/cos to avoid wrap-around artifacts."""
    rad = np.deg2rad(directions)
    f_sin = interp1d(
        timestamps,
        np.sin(rad),
        kind="linear",
        bounds_error=False,
        fill_value=(np.sin(rad[0]), np.sin(rad[-1])),
    )
    f_cos = interp1d(
        timestamps,
        np.cos(rad),
        kind="linear",
        bounds_error=False,
        fill_value=(np.cos(rad[0]), np.cos(rad[-1])),
    )
    new_deg = np.rad2deg(np.arctan2(f_sin(new_timestamps), f_cos(new_timestamps))) % 360
    return np.round(new_deg).astype(int)


def interpolate_flight_path(df, interval: int = 10):
    df[["Latitude", "Longitude"]] = (
        df["Position"].str.split(",", expand=True).astype(float)
    )

    timestamps = df["Timestamp"].values.astype(float)
    new_ts = np.arange(timestamps.min(), timestamps.max() + 1, interval)

    interpolated = {"Timestamp": new_ts.astype(int)}
    for col in ["Latitude", "Longitude", "Altitude", "Speed"]:
        vals = df[col].values.astype(float)
        f = interp1d(
            timestamps,
            vals,
            kind="linear",
            bounds_error=False,
            fill_value=(vals[0], vals[-1]),
        )
        interpolated[col] = f(new_ts)

    interpolated["Direction"] = interpolate_circular(
        timestamps, df["Direction"].values.astype(float), new_ts
    )

    out = pd.DataFrame(interpolated)
    out["UTC"] = pd.to_datetime(out["Timestamp"], unit="s", utc=True)
    out["Callsign"] = df["Callsign"].iloc[0]
    out["Position"] = (
        out["Latitude"].round(6).astype(str)
        + ","
        + out["Longitude"].round(6).astype(str)
    )
    out["Altitude"] = out["Altitude"].round(0).astype(int)
    out["Speed"] = out["Speed"].round(0).astype(int)

    return out[
        ["Timestamp", "UTC", "Callsign", "Position", "Altitude", "Speed", "Direction"]
    ]


def load_flight_csv():
    df_flight = pd.read_csv(fr24_csv)
    # Timestamp,UTC,Callsign,Position,Altitude,Speed,Direction
    # 1787268005,2026-08-20T23:20:05Z,QTR68T,"47.439079,-122.303291",0,0,140
    df_flight["UTC"] = pd.to_datetime(df_flight["UTC"])
    start = df_flight["UTC"].min()
    end = df_flight["UTC"].max()
    print(f"ADS-B tracking range: {start} to {end}, {len(df_flight)} points")

    df_flight = interpolate_flight_path(df_flight)
    print(f"Interpolated to {len(df_flight)} points on a 10 s grid")

    # convert Altitude from feet to meter, Speed from knots to km/h
    df_flight["Altitude"] = df_flight["Altitude"] * 0.3048
    df_flight["Speed"] = df_flight["Speed"] * 1.852

    return df_flight, start, end


def parse_pop():
    df_pops = pd.read_json(pop_json)
    df_pops["name"] = df_pops["code"]
    df_pops = df_pops[df_pops["show"]].reset_index(drop=True)
    df_pops = df_pops[["name", "lat", "lon"]]

    return df_pops


def parse_kml():
    tree = ET.parse(gateway_kml)
    root = tree.getroot()
    ns = {"kml": "http://www.opengis.net/kml/2.2"}

    ground_stations = []
    ground_station_marker_styles = [
        "#icon-1899-558B2F",
        "#icon-1502-558B2F",
        "#icon-1899-097138",
    ]
    for placemark in root.findall(".//kml:Placemark", ns):
        style_url = placemark.find("kml:styleUrl", ns)
        style_url_text = style_url.text if style_url is not None else None
        if style_url_text is not None and any(
            marker in style_url_text for marker in ground_station_marker_styles
        ):
            name_node = placemark.find("kml:name", ns)
            coord_node = placemark.find(".//kml:coordinates", ns)

            name = (
                name_node.text.strip()
                if name_node is not None and name_node.text
                else "Unknown"
            )
            coords = (
                coord_node.text.strip()
                if coord_node is not None and coord_node.text
                else "Unknown"
            )
            ground_stations.append((name, coords))

    df_ground_stations = pd.DataFrame(ground_stations, columns=["Name", "Coordinates"])

    return df_ground_stations


def haversine(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(
        radians, [float(lon1), float(lat1), float(lon2), float(lat2)]
    )
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 2 * 6371 * asin(sqrt(a))


def load_outside_in_extracted(target: str):
    df_ping = pd.read_csv(
        outside_in_data_dir / f"outside_in_ping_{target}_extracted.csv"
    )
    df_ping["timestamp"] = pd.to_datetime(df_ping["timestamp"], utc=True)

    # the mplsmnx1 outside-in measurement was done from kansas city
    # the latency from kansas to minneaplois is roughly 15ms
    df_ping.loc[df_ping["source_pop"] == "mplsmnx1", "rtt"] -= 15

    gaps = df_ping["timestamp"].diff()
    same_source = df_ping["source_pop"] == df_ping["source_pop"].shift()
    cut = df_ping["timestamp"][(gaps > pd.Timedelta(minutes=10)) & same_source].min()
    if pd.notna(cut):
        print(
            f"{target}: cutting {int((df_ping['timestamp'] >= cut).sum())} rows at {cut}"
        )
        df_ping = df_ping[df_ping["timestamp"] < cut]

    return df_ping.reset_index(drop=True)


def resample_min_rtt(df, window: str = "1s", gap: str = "60s"):
    series = df.set_index("timestamp")["rtt"].rolling(window).min().dropna()
    breaks = series.index[series.index.to_series().diff() > pd.Timedelta(gap)]
    breaks = breaks - pd.Timedelta("1ms")
    series = pd.concat([series, pd.Series(float("nan"), index=breaks)]).sort_index()

    return series


def load_pop_segments(target: str, df_ping=None):
    if df_ping is None:
        df_ping = load_outside_in_extracted(target)

    df_seq = pd.read_csv(
        outside_in_data_dir / f"outside_in_ping_{target}_pop_first_seen.csv"
    )
    df_seq["timestamp"] = pd.to_datetime(df_seq["timestamp"], utc=True)
    df_seq = df_seq.sort_values(by="timestamp").reset_index(drop=True)
    df_seq = df_seq.rename(columns={"timestamp": "start"})
    df_seq["end"] = df_seq["start"].shift(-1)
    df_seq.loc[df_seq.index[-1], "end"] = df_ping["timestamp"].max()

    return df_seq[["pop", "start", "end"]]


def pop_colors(df_pop_seq):
    unique_pops = sorted(df_pop_seq["pop"].unique())
    cmap = plt.colormaps["tab20b"]
    return {
        pop: cmap(i / max(len(unique_pops) - 1, 1)) for i, pop in enumerate(unique_pops)
    }


def flight_extent(df_flight):
    lats = df_flight["Position"].apply(lambda x: float(x.split(",")[0]))
    lons = df_flight["Position"].apply(lambda x: float(x.split(",")[1]))
    return [lons.min() - 5, lons.max() + 12, lats.min() - 5, lats.max() + 12]


def draw_flight_path(ax, df_flight, df_pop_seq, pop_color):
    extent = flight_extent(df_flight)
    min_lon, max_lon, min_lat, max_lat = extent
    df_pops = parse_pop()
    df_ground_stations = parse_kml()

    proj = ccrs.PlateCarree()
    ax.coastlines(resolution="10m", color="gray")
    ax.set_extent(extent, crs=proj)
    ax.add_feature(cfeature.BORDERS, linestyle=":", edgecolor="gray")

    for _, row in df_pop_seq.iterrows():
        mask = (df_flight["UTC"] >= row["start"]) & (
            df_flight["UTC"] <= row["end"] + pd.Timedelta(minutes=5)
        )
        seg = df_flight[mask]
        if len(seg) == 0:
            continue

        ax.plot(
            seg["Position"].apply(lambda x: float(x.split(",")[1])),
            seg["Position"].apply(lambda x: float(x.split(",")[0])),
            transform=proj,
            marker="None",
            linestyle="-",
            linewidth=5,
            color=pop_color[row["pop"]],
        )

    for _, row in df_pops.iterrows():
        name, lat, lon = row["name"], row["lat"], row["lon"]
        if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
            continue

        ax.plot(
            lon,
            lat,
            marker="o",
            color=pop_color.get(name, "red"),
            markersize=6 if name in pop_color else 3,
            markeredgecolor="black",
            markeredgewidth=0.4 if name in pop_color else 0,
            transform=proj,
        )
        ax.text(
            lon,
            lat + 1,
            name,
            transform=proj,
            fontsize=8,
            verticalalignment="bottom",
            horizontalalignment="center",
            fontweight="bold",
            color=pop_color.get(name, "black"),
        )

    for _, row in df_ground_stations.iterrows():
        lon, lat, _ = map(float, row["Coordinates"].split(","))
        if min_lon <= lon <= max_lon and min_lat <= lat <= max_lat:
            ax.plot(
                lon,
                lat,
                marker="x",
                color="green",
                markersize=1,
                markeredgewidth=5,
                transform=proj,
            )

    handles = [
        Line2D([0], [0], marker="x", color="green", linestyle="None", markersize=5),
        Line2D([0], [0], marker="o", color="red", linestyle="None", markersize=5),
    ]
    ax.legend(handles, ["Ground Station", "PoP"], loc="lower left", fontsize=8)


def plot_flight_path_overlay():
    df_flight, _, _ = load_flight_csv()

    for target in outside_in_targets:
        df_pop_seq = load_pop_segments(target)

        fig = plt.figure(figsize=(8, 5))
        ax = cast(GeoAxes, fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree()))
        draw_flight_path(ax, df_flight, df_pop_seq, pop_colors(df_pop_seq))

        fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
        fig.savefig(
            outside_in_data_dir / f"outside_in_ping_{target}_flight_path_overlay.png",
            dpi=300,
            bbox_inches="tight",
            pad_inches=0.1,
        )
        plt.close(fig)


def plot_latency_timeseries(rtt_upper: int = -1, combined: bool = False):
    # sfiabgr1 is removed as the ovh sofia vps has routing issues to starlink pop in sofia
    # at the time of measurements
    df_flight, adsb_start, adsb_end = load_flight_csv()
    pop_coords = parse_pop().set_index("name")[["lat", "lon"]].to_dict("index")
    df_cf_colo = load_cf_colo()

    df_inside = pd.read_csv(inside_out_data_dir / "ping_143.105.219.1.csv")
    df_inside["timestamp"] = pd.to_datetime(df_inside["timestamp"], unit="s", utc=True)
    inside_start = df_inside["timestamp"].min()

    for target in outside_in_targets:
        df = load_outside_in_extracted(target)
        df_pop_seq = load_pop_segments(target, df)
        pop_color = pop_colors(df_pop_seq)

        start, end = df["timestamp"].min(), df["timestamp"].max()
        rtt_max = rtt_upper if rtt_upper > 0 else df["rtt"].quantile(0.999)
        df = df[df["rtt"] <= rtt_max].reset_index(drop=True)
        y_top = 120

        if combined:
            fig = plt.figure(figsize=(14, 17))
            gs = fig.add_gridspec(5, 1, height_ratios=[3, 2, 1, 1, 1])
            ax_map = cast(
                GeoAxes, fig.add_subplot(gs[0], projection=ccrs.PlateCarree())
            )
            draw_flight_path(ax_map, df_flight, df_pop_seq, pop_color)
            legend_ax = ax_map
            row_offset = 1
        else:
            fig = plt.figure(figsize=(14, 12))
            gs = fig.add_gridspec(4, 1, height_ratios=[2, 1, 1, 1])
            row_offset = 0

        ax = fig.add_subplot(gs[row_offset])
        if not combined:
            legend_ax = ax

        for _, row in df_pop_seq.iterrows():
            pop, seg_start, seg_end = row["pop"], row["start"], row["end"]

            ax.axvline(x=seg_start, color="red", linestyle=":", alpha=0.9)
            ax.text(
                max(seg_start, start),
                y_top,
                f"{pop} {seg_start.strftime('%H:%M:%S')}",
                rotation=90,
                verticalalignment="top",
                horizontalalignment="left",
                color="black",
                alpha=0.7,
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.5},
            )

            seg_df = df[(df["timestamp"] >= seg_start) & (df["timestamp"] <= seg_end)]
            if len(seg_df) == 0:
                continue

            ax.plot(
                seg_df["timestamp"],
                seg_df["rtt"],
                marker=".",
                linestyle="None",
                markersize=1,
                color=pop_color[pop],
                label=pop,
                alpha=0.3,
            )

            seg_df_resampled = (
                seg_df.set_index("timestamp")[["rtt"]].rolling("1min").mean()
            )
            ax.plot(
                seg_df_resampled.index,
                seg_df_resampled["rtt"],
                marker="None",
                linestyle="-",
                linewidth=1.5,
                color="red",
            )

            print(
                f"PoP: {pop}, RTT min: {seg_df['rtt'].min():.2f} ms, "
                f"median: {seg_df['rtt'].median():.2f} ms, "
                f"mean: {seg_df['rtt'].mean():.2f} ms, "
                f"max: {seg_df['rtt'].max():.2f} ms"
            )

        handles, labels = ax.get_legend_handles_labels()
        leg = legend_ax.legend(
            handles,
            labels,
            markerscale=10,
            loc="lower center",
            bbox_to_anchor=(0.5, 1.02),
            ncol=min(9, len(df_pop_seq)),
        )
        for lh in leg.legend_handles:
            lh.set_alpha(1.0)

        plot_vertical_marks(
            ax, df_cf_colo, "colo", prefix="CF-", linestyle=":", y=0.62, rotation=90
        )

        ax.axvline(x=inside_start, color="tab:green", linestyle="--", linewidth=1.2)
        cf_start = df_cf_colo["timestamp"].min()

        for adsb in (adsb_start, adsb_end):
            ax.axvline(x=adsb, color="black", linestyle="-.", linewidth=1.2)
        ax.text(
            adsb_start,
            y_top,
            f"FR24 ADS-B track starts {adsb_start.strftime('%H:%M:%S')}",
            rotation=90,
            verticalalignment="top",
            horizontalalignment="right",
            fontsize=9,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.5},
        )
        ax.text(
            adsb_end,
            y_top,
            f"FR24 ADS-B track ends {adsb_end.strftime('%H:%M:%S')}",
            rotation=90,
            verticalalignment="top",
            horizontalalignment="right",
            fontsize=9,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.5},
        )

        ax.set_xlim(start, end)
        ax.set_ylabel("RTT (ms)")
        ax.set_ylim(0, y_top)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))

        ax2 = fig.add_subplot(gs[row_offset + 1], sharex=ax)
        ax2.plot(
            df_flight["UTC"], df_flight["Altitude"], color="tab:blue", label="Altitude"
        )
        ax2.set_ylabel("Altitude (m)", color="tab:blue")
        ax2.tick_params(axis="y", labelcolor="tab:blue")

        ax3 = ax2.twinx()
        ax3.plot(
            df_flight["UTC"], df_flight["Speed"], color="tab:orange", label="Speed"
        )
        ax3.set_ylabel("Speed (km/h)", color="tab:orange")
        ax3.tick_params(axis="y", labelcolor="tab:orange")
        ax2.axvline(x=inside_start, color="tab:green", linestyle="--", linewidth=1.2)
        annot_ax = ax if combined else ax2
        annot_ax.annotate(
            "inside-out measurement starts",
            xy=(inside_start, 1.0),
            xycoords=("data", "axes fraction"),
            xytext=(inside_start, 1.06),
            textcoords=("data", "axes fraction"),
            ha="center",
            va="bottom",
            fontsize=8,
            arrowprops={"arrowstyle": "->", "linewidth": 1},
            annotation_clip=False,
        )
        annot_ax.annotate(
            "Cloudflare colo collection starts",
            xy=(cf_start, 1.0),
            xycoords=("data", "axes fraction"),
            xytext=(cf_start, 1.10),
            textcoords=("data", "axes fraction"),
            ha="center",
            va="bottom",
            fontsize=8,
            arrowprops={"arrowstyle": "->", "linewidth": 1},
            annotation_clip=False,
        )
        for adsb in (adsb_start, adsb_end):
            ax2.axvline(x=adsb, color="black", linestyle="-.", linewidth=1.2)
        ax2.set_xlim(start, end)
        ax2.tick_params(labelbottom=True)

        ax4 = fig.add_subplot(gs[row_offset + 2], sharex=ax)
        distances = []
        for _, row in df_flight.iterrows():
            active_pop = None
            for _, pop_row in df_pop_seq.iterrows():
                if pop_row["start"] <= row["UTC"] <= pop_row["end"]:
                    active_pop = pop_row["pop"]
                    break

            if active_pop and active_pop in pop_coords:
                lat1, lon1 = map(float, row["Position"].split(","))
                lat2 = pop_coords[active_pop]["lat"]
                lon2 = pop_coords[active_pop]["lon"]
                distances.append(haversine(lon1, lat1, lon2, lat2))
            else:
                distances.append(float("nan"))

        ax4.plot(
            df_flight["UTC"],
            distances,
            color="tab:purple",
            label="Distance to PoP",
            marker=".",
            markersize=5,
            linestyle="--",
        )
        ax4.set_ylabel("Distance to PoP (km)", color="tab:purple")
        ax4.tick_params(axis="y", labelcolor="tab:purple")
        ax4.axvline(x=inside_start, color="tab:green", linestyle="--", linewidth=1.2)
        for adsb in (adsb_start, adsb_end):
            ax4.axvline(x=adsb, color="black", linestyle="-.", linewidth=1.2)
        ax4.set_xlim(start, end)
        ax4.tick_params(labelbottom=True)

        ax5 = fig.add_subplot(gs[row_offset + 3], sharex=ax)

        inside_min = resample_min_rtt(df_inside, window="5s")
        outside_min = resample_min_rtt(df, window="5s")

        ax5.plot(
            outside_min.index,
            outside_min.values,
            color="tab:blue",
            linestyle="None",
            marker=".",
            markersize=2,
            label="Outside-in (from serving PoP)",
        )
        ax5.plot(
            inside_min.index,
            inside_min.values,
            color="tab:green",
            linestyle="None",
            marker=".",
            markersize=2,
            label="Inside-out (to 143.105.219.1)",
        )
        ax5.set_ylabel("minRTT (5s window) (ms)")
        ax5.set_ylim(0, 60)
        ax5.legend(loc="upper left", fontsize=9, ncol=2, markerscale=6)
        ax5.set_xlabel("Timestamp (UTC)")
        ax5.axvline(x=inside_start, color="tab:green", linestyle="--", linewidth=1.2)
        for adsb in (adsb_start, adsb_end):
            ax5.axvline(x=adsb, color="black", linestyle="-.", linewidth=1.2)
        ax5.set_xlim(start, end)
        ax5.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        ax5.xaxis.set_major_locator(mdates.HourLocator(interval=1))

        fig.tight_layout()
        name = "combined" if combined else "latency_timeseries"
        fig.savefig(
            outside_in_data_dir / f"outside_in_ping_{target}_{name}.png", dpi=600
        )
        plt.close(fig)


def plot_outside_in_ping():
    df_cf_colo = load_cf_colo()

    for target in outside_in_targets:
        df_ping = load_outside_in_extracted(target)
        df_first = pd.read_csv(
            outside_in_data_dir / f"outside_in_ping_{target}_pop_first_seen.csv"
        )
        df_first["timestamp"] = pd.to_datetime(df_first["timestamp"], utc=True)

        fig = plt.figure(figsize=(18, 6))
        ax = fig.add_subplot(1, 1, 1)
        ax.plot(
            df_ping["timestamp"],
            df_ping["rtt"],
            marker=".",
            linestyle="None",
            markersize=1,
        )

        ax.set_xlabel("Timestamp (UTC)")
        ax.set_ylabel("RTT (ms)")
        ax.set_xlim(df_ping["timestamp"].min(), df_ping["timestamp"].max())
        ax.set_ylim(0, 300)
        plot_vertical_marks(ax, df_first, "pop")
        plot_vertical_marks(ax, df_cf_colo, "colo", prefix="CF-", linestyle=":", y=0.93)

        cf_start = df_cf_colo["timestamp"].min()
        ax.annotate(
            "inside-out measurement starts",
            xy=(cf_start, 1.0),
            xycoords=("data", "axes fraction"),
            xytext=(cf_start, 1.06),
            textcoords=("data", "axes fraction"),
            ha="center",
            va="bottom",
            fontsize=8,
            arrowprops={"arrowstyle": "->", "linewidth": 1},
            annotation_clip=False,
        )

        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
        ax.xaxis.set_major_locator(mdates.MinuteLocator(interval=60))

        plt.title(f"Outside-in Ping to {target} over Time")
        plt.legend(loc="best")
        plt.tight_layout()
        plt.savefig(outside_in_data_dir / f"outside_in_ping_{target}.png")
        plt.close()


if __name__ == "__main__":
    plot_latency_timeseries(combined=True)
