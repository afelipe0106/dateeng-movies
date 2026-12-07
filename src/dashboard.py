import streamlit as st
import pandas as pd
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Movies Data Warehouse - Unizar", layout="wide")

DB_URL = "postgresql+psycopg://admin:adminpassword@localhost:5432/movies_warehouse"
engine = create_engine(DB_URL)

st.title("🎬 Data Warehouse de Películas (IMDb + MovieLens)")
st.markdown("Proyecto de **Ingeniería de Datos** — Máster en IA e Ingeniería Computacional (Universidad de Zaragoza)")

# --- KPIs Principales ---
with engine.connect() as conn:
    total_movies = conn.execute(text("SELECT COUNT(*) FROM dim_movie")).scalar()
    total_ml_votes = conn.execute(text("SELECT SUM(movielens_rating_count) FROM fact_movie_metrics")).scalar()
    avg_imdb = conn.execute(text("SELECT ROUND(AVG(imdb_rating), 2) FROM fact_movie_metrics")).scalar()
    avg_ml = conn.execute(text("SELECT ROUND(AVG(movielens_avg_rating), 2) FROM fact_movie_metrics")).scalar()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Películas Integradas", f"{total_movies:,}")
col2.metric("Valoraciones MovieLens", f"{total_ml_votes:,}")
col3.metric("Nota Media IMDb (0-10)", f"{avg_imdb}")
col4.metric("Nota Media MovieLens (0-5)", f"{avg_ml}")

st.divider()

# --- Filtros interactivos en barra lateral ---
st.sidebar.header("Filtros de Exploración")
with engine.connect() as conn:
    genres_list = pd.read_sql("SELECT DISTINCT genre_name FROM dim_genre WHERE genre_name NOT IN ('Unknown', 'Adult') ORDER BY genre_name", conn)["genre_name"].tolist()

selected_genres = st.sidebar.multiselect("Selecciona Géneros:", genres_list, default=["Action", "Comedy", "Drama", "Sci-Fi"])
year_range = st.sidebar.slider("Rango de Años de Estreno:", 1920, 2026, (1990, 2025))
min_votes = st.sidebar.number_input("Mínimo de votos en IMDb:", min_value=0, value=10000, step=5000)

if selected_genres:
    placeholders = ", ".join([f"'{g}'" for g in selected_genres])
    query_filtered = f"""
        SELECT 
            m.title AS "Título",
            g.genre_name AS "Género",
            m.release_year AS "Año",
            p.full_name AS "Figura Principal",
            f.imdb_rating AS "Nota IMDb",
            f.imdb_votes AS "Votos IMDb",
            f.movielens_avg_rating AS "Nota MovieLens",
            f.movielens_rating_count AS "Votos MovieLens"
        FROM fact_movie_metrics f
        JOIN dim_movie m ON f.movie_sk = m.movie_sk
        JOIN dim_genre g ON f.primary_genre_sk = g.genre_sk
        LEFT JOIN dim_person p ON f.lead_person_sk = p.person_sk
        WHERE g.genre_name IN ({placeholders})
          AND m.release_year BETWEEN {year_range[0]} AND {year_range[1]}
          AND f.imdb_votes >= {min_votes}
        ORDER BY f.imdb_rating DESC
        LIMIT 500;
    """
    df_filtered = pd.read_sql(text(query_filtered), engine)

    # --- Gráficos ---
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("📊 Nota Media IMDb por Género")
        genre_avg = df_filtered.groupby("Género")["Nota IMDb"].mean().round(2)
        st.bar_chart(genre_avg)

    with c2:
        st.subheader("📈 Películas Destacadas por Año")
        year_counts = df_filtered.groupby("Año")["Título"].count()
        st.line_chart(year_counts)

    # --- Tabla de Resultados ---
    st.subheader(f"🏆 Top Películas Filtradas (Mostrando {len(df_filtered)} resultados)")
    st.dataframe(df_filtered, use_container_width=True)

st.divider()
st.subheader("🔄 Salida Reverse ETL: Recomendaciones Operacionales")
try:
    df_rev = pd.read_sql("SELECT * FROM app_operational_recommendations LIMIT 20", engine)
    st.dataframe(df_rev, use_container_width=True)
except Exception:
    st.info("Ejecuta 'python src/reverse_etl.py' para poblar la tabla de recomendaciones operacionales.")
