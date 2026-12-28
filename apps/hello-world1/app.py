# --- diagnostics bootstrap: install crash/exception logging before app code ---
import os as _diag_os
import sys as _diag_sys

_diag_dir = _diag_os.path.dirname(_diag_os.path.abspath(__file__))
if _diag_dir not in _diag_sys.path:
    _diag_sys.path.insert(0, _diag_dir)
import app_diagnostics  # noqa: E402

app_diagnostics.install_diagnostics()
# --- end diagnostics bootstrap ---

import streamlit as st
import pandas as pd

from databricks.connect import DatabricksSession

st.set_page_config(layout="wide")

TABLE = "samples.nyctaxi.trips"


@st.cache_resource
def get_spark():
    return DatabricksSession.builder.serverless(True).getOrCreate()


@st.cache_data(ttl=600)
def load_analytics():
    spark = get_spark()
    kpis = spark.sql(f"""
        SELECT COUNT(*) AS total_trips,
               ROUND(AVG(fare_amount), 2) AS avg_fare,
               ROUND(AVG(trip_distance), 2) AS avg_distance,
               ROUND(AVG(fare_amount / NULLIF(trip_distance, 0)), 2) AS avg_fare_per_mile
        FROM {TABLE}
        WHERE tpep_pickup_datetime >= (SELECT date_sub(MAX(tpep_pickup_datetime), 365) FROM {TABLE})
    """).toPandas()
    monthly = spark.sql(f"""
        SELECT date_trunc('month', tpep_pickup_datetime) AS month,
               COUNT(*) AS trips,
               ROUND(AVG(fare_amount), 2) AS avg_fare
        FROM {TABLE}
        WHERE tpep_pickup_datetime >= (SELECT date_sub(MAX(tpep_pickup_datetime), 365) FROM {TABLE})
        GROUP BY 1
        ORDER BY 1
    """).toPandas()
    top_zips = spark.sql(f"""
        SELECT CAST(pickup_zip AS STRING) AS pickup_zip,
               COUNT(*) AS trips,
               ROUND(AVG(fare_amount), 2) AS avg_fare
        FROM {TABLE}
        WHERE tpep_pickup_datetime >= (SELECT date_sub(MAX(tpep_pickup_datetime), 90) FROM {TABLE})
          AND pickup_zip IS NOT NULL
        GROUP BY pickup_zip
        ORDER BY trips DESC
        LIMIT 10
    """).toPandas()
    distance_fare = spark.sql(f"""
        SELECT trip_distance, fare_amount
        FROM {TABLE}
        WHERE tpep_pickup_datetime >= (SELECT date_sub(MAX(tpep_pickup_datetime), 30) FROM {TABLE})
          AND trip_distance BETWEEN 0 AND 30
          AND fare_amount BETWEEN 0 AND 200
        LIMIT 5000
    """).toPandas()
    return kpis, monthly, top_zips, distance_fare


st.header("NYC Taxi Analytics — samples.nyctaxi.trips")

kpis, monthly, top_zips, distance_fare = load_analytics()

k = kpis.iloc[0]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total trips (last 12 mo)", f"{int(k.total_trips):,}")
c2.metric("Avg fare ($)", f"{k.avg_fare:.2f}")
c3.metric("Avg distance (mi)", f"{k.avg_distance:.2f}")
c4.metric("Avg fare per mile ($)", f"{k.avg_fare_per_mile:.2f}")

st.subheader("Trips and avg fare by month")
monthly["month"] = pd.to_datetime(monthly["month"])
st.bar_chart(monthly.set_index("month")[["trips", "avg_fare"]], height=400)

left, right = st.columns(2)
with left:
    st.subheader("Top 10 pickup ZIP codes (last 90 days)")
    st.bar_chart(top_zips.set_index("pickup_zip")[["trips"]], height=350,
                 x_label="Pickup ZIP", y_label="Trips")
with right:
    st.subheader("Fare vs. trip distance (sample, last 30 days)")
    st.scatter_chart(distance_fare, x="trip_distance", y="fare_amount", height=350,
                     x_label="Trip distance (mi)", y_label="Fare ($)")
