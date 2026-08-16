from __future__ import annotations

from pathlib import Path

import altair as alt
import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from design_rainfall import generate_design_rainfall, horner_intensity, incremental_blocks, to_csv


DATA_PATH = Path("data/station_horner_locations.csv")
DEFAULT_RETURN_PERIOD = "10"
DEFAULT_DISTRIBUTION = "對數皮爾遜三型"


st.set_page_config(page_title="💦 出流管制計算工具", layout="wide")


@st.cache_data
def load_station_data() -> pd.DataFrame:
    df = pd.read_csv(DATA_PATH, encoding="utf-8-sig", dtype=str).fillna("")
    numeric_columns = ["twd97_x", "twd97_y", "longitude", "latitude", "a", "b", "c"]
    for column in numeric_columns:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    return df


def option_values(values: pd.Series) -> list[str]:
    return sorted(value for value in values.dropna().astype(str).unique() if value)


def station_label(row: pd.Series) -> str:
    county = row.get("county_name", "")
    prefix = f"{county} / " if county else ""
    return f"{prefix}{row['basin']} / {row['station_name']} ({row['cwa_station_id']})"


def select_default(value: str, options: list[str], fallback: str) -> str:
    if value in options:
        return value
    if fallback in options:
        return fallback
    return options[0]


def nearest_station_id(stations: pd.DataFrame, lat: float, lng: float) -> str | None:
    if stations.empty:
        return None
    distances = (stations["latitude"] - lat).pow(2) + (stations["longitude"] - lng).pow(2)
    return str(stations.loc[distances.idxmin(), "cwa_station_id"])


def build_station_map(stations: pd.DataFrame, selected_station_id: str | None) -> folium.Map:
    center = [23.75, 121.0]
    if not stations.empty:
        center = [stations["latitude"].mean(), stations["longitude"].mean()]

    station_map = folium.Map(location=center, zoom_start=8, tiles="CartoDB positron")
    for _, row in stations.iterrows():
        is_selected = row["cwa_station_id"] == selected_station_id
        color = "red" if is_selected else "blue"
        radius = 8 if is_selected else 5
        folium.CircleMarker(
            location=[row["latitude"], row["longitude"]],
            radius=radius,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.8,
            tooltip=station_label(row),
            popup=folium.Popup(
                html=(
                    f"<b>{row['station_name']}</b><br>"
                    f"站號: {row['cwa_station_id']}<br>"
                    f"流域: {row['basin']}<br>"
                    f"TWD97: {row['twd97_x']:.2f}, {row['twd97_y']:.2f}"
                ),
                max_width=280,
            ),
        ).add_to(station_map)
    return station_map


# st.title("設計雨型產生器")
# st.caption("選擇雨量站與 Horner 參數後，產生交替區塊法設計雨型 CSV。")

if not DATA_PATH.exists():
    st.error("找不到 data/station_horner_locations.csv，請先執行 tools/build_station_dataset.py。")
    st.stop()

df = load_station_data()
located = df.dropna(subset=["latitude", "longitude", "twd97_x", "twd97_y"]).copy()
stations = (
    located[
        [
            "basin",
            "station_name",
            "wra_station_id",
            "cwa_station_id",
            "twd97_x",
            "twd97_y",
            "longitude",
            "latitude",
            "elevation_m",
            "county_name",
            "address",
        ]
    ]
    .drop_duplicates("cwa_station_id")
    .sort_values(["county_name", "basin", "station_name", "cwa_station_id"])
)

if "selected_station_id" not in st.session_state:
    st.session_state["selected_station_id"] = stations.iloc[0]["cwa_station_id"]

with st.sidebar:
    SYSTEM_VERSION="V1.0"
    st.title(" 💦 出流管制計算工具 "+SYSTEM_VERSION)
    st.info("作者:**林宗漢**"+", [Hank's Blog](https://hanksvba.com)")

    st.markdown("---")
    with st.expander("🔵測站"):
        county_options = ["全部"] + option_values(stations["county_name"])
        basin_options = ["全部"] + option_values(stations["basin"])
        selected_county = st.selectbox("縣市", county_options)
        selected_basin = st.selectbox("流域", basin_options)

        filtered_stations = stations.copy()
        if selected_county != "全部":
            filtered_stations = filtered_stations[filtered_stations["county_name"] == selected_county]
        if selected_basin != "全部":
            filtered_stations = filtered_stations[filtered_stations["basin"] == selected_basin]
        if filtered_stations.empty:
            st.warning("目前篩選條件沒有可定位測站。")
            st.stop()

        station_options = {
            station_label(row): row["cwa_station_id"] for _, row in filtered_stations.iterrows()
        }
        labels = list(station_options.keys())
        current_station_id = st.session_state.get("selected_station_id", "")
        current_label = next(
            (label for label, station_id in station_options.items() if station_id == current_station_id),
            labels[0],
        )
        selected_label = st.selectbox("測站", labels, index=labels.index(current_label))
        st.session_state["selected_station_id"] = station_options[selected_label]

    with st.expander("🔵Horner 參數", expanded=True):
        # st.caption("Horner 參數 a、b、c 用於計算設計雨型。")
        # st.write(
        #     "Horner 參數來源: [水利署水文氣象資料庫](https://hydro.moeacgs.gov.tw/)，"
        #     "若找不到測站或 Horner 參數，請聯絡水利署水文氣象資料庫。"
        # )
    # st.header("Horner 參數")
        return_periods = option_values(df["return_period_year"])
        distributions = option_values(df["distribution"])
        return_period = st.selectbox(
            "重現期距（年）",
            return_periods,
            index=return_periods.index(select_default(DEFAULT_RETURN_PERIOD, return_periods, return_periods[0])),
        )
        distribution = st.selectbox(
            "理論分布",
            distributions,
            index=distributions.index(select_default(DEFAULT_DISTRIBUTION, distributions, distributions[0])),
        )

        st.markdown("[:link: Horner參數來源](https://www-ws.wra.gov.tw/Download.ashx?u=LzAwMS9VcGxvYWQvNDAxL3JlbGZpbGUvOTEyMi8yMDE3NTcvOWNhMmIyZGItMDI1Yy00YjI1LWFiYzItMjQ3ZDEyZGY2MjliLnBkZg%3d%3d&n=MTEz5bm05YWo5Y%2bw6Zuo6YeP56uZ6ZmN6Zuo5by35bqm5bu25pmC5YWs5byP5o6o5bCO5oiQ5p6c5aCx5ZGKVi5wZGY%3d&icon=.pdf)")

    with st.expander("🔵輸出", expanded=True):

        # st.header("輸出")
        duration_hours = st.number_input("降雨延時（小時）", min_value=1, max_value=72, value=24, step=1)
        step_minutes = st.number_input("時間刻度（分鐘）", min_value=1, max_value=60, value=10, step=1)
        decimals = st.number_input("小數位數", min_value=0, max_value=6, value=3, step=1)

# summary_1, summary_2, summary_3 = st.columns(3)
# summary_1.metric("可定位測站", stations["cwa_station_id"].nunique())
# summary_2.metric("篩選後測站", filtered_stations["cwa_station_id"].nunique())
# summary_3.metric("未定位測站", 6)

map_col, detail_col = st.columns([1, 1])

with map_col:
    st.subheader("測站地圖")
    map_result = st_folium(
        build_station_map(filtered_stations, st.session_state["selected_station_id"]),
        height=520,
        width=900,
        returned_objects=["last_object_clicked"],
    )
    clicked = map_result.get("last_object_clicked") if map_result else None
    if clicked:
        selected_from_map = nearest_station_id(filtered_stations, clicked["lat"], clicked["lng"])
        if selected_from_map:
            st.session_state["selected_station_id"] = selected_from_map

selected_station_id = st.session_state["selected_station_id"]
selected_station = stations[stations["cwa_station_id"] == selected_station_id].iloc[0]
selected_param = df[
    (df["cwa_station_id"] == selected_station_id)
    & (df["return_period_year"] == return_period)
    & (df["distribution"] == distribution)
]

if selected_param.empty:
    st.error("找不到此測站、重現期距與理論分布的 Horner 參數。")
    st.stop()

param = selected_param.iloc[0]
a = float(param["a"])
b = float(param["b"])
c = float(param["c"])

with detail_col:
    st.subheader("選定測站")
    st.write(station_label(selected_station))
    station_info = pd.DataFrame(
        [
            ["水利署站號", selected_station["wra_station_id"] or "-"],
            ["TWD97 X", f"{selected_station['twd97_x']:.2f}"],
            ["TWD97 Y", f"{selected_station['twd97_y']:.2f}"],
            ["經度", f"{selected_station['longitude']:.6f}"],
            ["緯度", f"{selected_station['latitude']:.6f}"],
            ["海拔", f"{selected_station['elevation_m'] or '-'} m"],
            ["地址", selected_station["address"] or "未提供"],
        ],
        columns=["項目", "內容"],
    )
    st.table(station_info)

    st.subheader("Horner 參數")
    st.caption(f"{return_period} 年重現期 / {distribution}")
    st.table(pd.DataFrame([{"a": f"{a:.3f}", "b": f"{b:.3f}", "c": f"{c:.3f}"}]))

try:
    points = generate_design_rainfall(
        a=a,
        b=b,
        c=c,
        duration_hours=int(duration_hours),
        step_minutes=int(step_minutes),
        decimals=int(decimals),
    )
    csv_text = to_csv(points)
    durations = list(range(int(step_minutes), int(duration_hours) * 60 + int(step_minutes), int(step_minutes)))
    idf_table = pd.DataFrame(
        [
            {
                "Duration(min)": duration,
                "Intensity(mm/hr)": round(horner_intensity(duration, a, b, c), int(decimals)),
            }
            for duration in durations
        ]
    )
    blocks = incremental_blocks(
        a=a,
        b=b,
        c=c,
        duration_hours=int(duration_hours),
        step_minutes=int(step_minutes),
    )
    block_table = pd.DataFrame(
        [
            {
                "Time(H:M)": point.time,
                "TimeLabel": point.time,
                "ElapsedHour": index * int(step_minutes) / 60,
                "Value": round(blocks[index], int(decimals)),
            }
            for index, point in enumerate(points)
        ]
    )
    table = pd.DataFrame(
        [
            {
                "Time(H:M)": point.time,
                "TimeLabel": point.time,
                "ElapsedHour": index * int(step_minutes) / 60,
                "Value": point.value,
            }
            for index, point in enumerate(points)
        ]
    )

    total_rainfall = sum(point.value for point in points)
    peak = max(points, key=lambda point: point.value)

    st.markdown("---")

    # st.subheader("設計雨型 (重現期距: {} 年)".format(return_period))
    # metric_1, metric_2 = st.columns(2, gap="large",border=True)
    # metric_1.metric("總雨量", f"{total_rainfall:.{int(decimals)}f}")
    # metric_2.metric("最大時段雨量", f"{peak.value:.{int(decimals)}f}")
    # metric_3.metric("尖峰時間", peak.time)

    col1,col2,col3 = st.columns(3)
    with col1:

        st.markdown("#### IDF 曲線")
        idf_chart = (
            alt.Chart(idf_table)
            .mark_line(point=True)
            .encode(
                x=alt.X(
                    "Duration(min):Q",
                    title="Duration (min)",
                    axis=alt.Axis(grid=False),
                    scale=alt.Scale(domain=[0, 1440]),
                ),
                y=alt.Y("Intensity(mm/hr):Q", title="Intensity (mm/hr)"),
                tooltip=["Duration(min)", "Intensity(mm/hr)"],
            )
            .properties(height=300)
        )
        st.altair_chart(idf_chart)
    # with st.expander("查看 IDF 數值"):
    #     st.dataframe(idf_table)

    with col2:
        st.markdown("#### 降雨組體圖"+f" (總量: {total_rainfall:.{int(decimals)}f} mm)")
        block_chart = (
            alt.Chart(block_table)
            .mark_bar()
            .encode(
            x=alt.X(
                "ElapsedHour:Q",
                title="Time (hour)",
                axis=alt.Axis(grid=False),
                scale=alt.Scale(domain=[0, 24]),
            ),
            y=alt.Y("Value:Q", title="Incremental Rainfall"),
            tooltip=[alt.Tooltip("TimeLabel:N", title="Time(H:M)"), alt.Tooltip("Value:Q")],
        )
        .properties(height=300)
    )
        st.altair_chart(block_chart)

    with col3:

        st.markdown("#### 設計雨型"+f" (尖峰: {peak.value:.{int(decimals)}f} mm)")
        chart = (
            alt.Chart(table)
            .mark_bar()
            .encode(
            x=alt.X(
                "ElapsedHour:Q",
                title="Time (hour)",
                axis=alt.Axis(grid=False),
                scale=alt.Scale(domain=[0, 24]),
            ),
            y=alt.Y("Value:Q", title="Value"),
            tooltip=[alt.Tooltip("TimeLabel:N", title="Time(H:M)"), alt.Tooltip("Value:Q")],
        )
        .properties(height=320)
    )
        st.altair_chart(chart)

    # table_col, download_col = st.columns([1.15, 0.85])
    # with table_col:
    #     st.dataframe(table[["Time(H:M)", "Value"]])
    # with download_col:
    st.markdown("---")
    # st.subheader(f":link: {selected_station['station_name']} -SWMM設計雨型-{return_period}年")
    # st.write(f"測站：{selected_station['station_name']} ({selected_station_id})")
    # st.write(f"重現期距：{return_period} 年")
    # st.write(f"理論分布：{distribution}")
    st.download_button(
        label=f":star: {selected_station['station_name']} -SWMM設計雨型-{return_period}年",
        data=csv_text.encode("utf-8-sig"),
        file_name=f"design_rainfall_{selected_station_id}_{return_period}yr.csv",
        mime="text/csv"
    )
except ValueError as error:
    st.error(str(error))
