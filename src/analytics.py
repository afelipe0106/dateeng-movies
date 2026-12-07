import time
import pandas as pd
from sqlalchemy import create_engine, text

DB_URL = "postgresql+psycopg://admin:adminpassword@localhost:5432/movies_warehouse"
engine = create_engine(DB_URL)

def run_analytics():
    print("=== EJECUTANDO CONSULTAS ANALÍTICAS AVANZADAS (PARTE 4) ===\n")

    queries = {
        "Q1_Top_Actores_Directores_CTE_Window": """
            WITH person_stats AS (
                SELECT 
                    p.full_name,
                    p.primary_profession,
                    COUNT(f.fact_id) AS total_movies,
                    ROUND(AVG(f.imdb_rating), 2) AS avg_imdb_rating,
                    SUM(f.imdb_votes) AS total_votes
                FROM fact_movie_metrics f
                JOIN dim_person p ON f.lead_person_sk = p.person_sk
                WHERE f.imdb_votes >= 10000
                GROUP BY p.full_name, p.primary_profession
                HAVING COUNT(f.fact_id) >= 5
            )
            SELECT 
                RANK() OVER (ORDER BY avg_imdb_rating DESC) AS ranking,
                full_name,
                primary_profession,
                total_movies,
                avg_imdb_rating,
                total_votes
            FROM person_stats
            ORDER BY ranking
            LIMIT 10;
        """,

        "Q2_Peliculas_Mas_Votadas_Por_Genero_DENSE_RANK": """
            WITH ranked_movies AS (
                SELECT 
                    g.genre_name,
                    m.title,
                    m.release_year,
                    f.imdb_rating,
                    f.imdb_votes,
                    DENSE_RANK() OVER (PARTITION BY g.genre_name ORDER BY f.imdb_votes DESC) AS rank_in_genre
                FROM fact_movie_metrics f
                JOIN dim_movie m ON f.movie_sk = m.movie_sk
                JOIN dim_genre g ON f.primary_genre_sk = g.genre_sk
                WHERE f.imdb_votes IS NOT NULL AND g.genre_name != 'Unknown'
            )
            SELECT genre_name, rank_in_genre, title, release_year, imdb_rating, imdb_votes
            FROM ranked_movies
            WHERE rank_in_genre <= 2
            ORDER BY genre_name, rank_in_genre
            LIMIT 14;
        """,

        "Q3_Evolucion_Decadas_LAG": """
            WITH decade_metrics AS (
                SELECT 
                    (m.release_year / 10) * 10 AS decade,
                    COUNT(*) AS movies_count,
                    ROUND(AVG(f.imdb_rating), 2) AS avg_imdb,
                    ROUND(AVG(f.movielens_avg_rating) * 2, 2) AS avg_movielens_scaled_10
                FROM fact_movie_metrics f
                JOIN dim_movie m ON f.movie_sk = m.movie_sk
                WHERE m.release_year >= 1950 AND m.release_year <= 2020
                GROUP BY (m.release_year / 10) * 10
            )
            SELECT 
                decade,
                movies_count,
                avg_imdb,
                LAG(avg_imdb) OVER (ORDER BY decade) AS prev_decade_imdb,
                ROUND(avg_imdb - LAG(avg_imdb) OVER (ORDER BY decade), 2) AS diff_vs_prev_decade,
                avg_movielens_scaled_10
            FROM decade_metrics
            ORDER BY decade;
        """,

        "Q4_Analisis_OLAP_ROLLUP_Genero_Decada": """
            SELECT 
                COALESCE(g.genre_name, 'TOTAL GENERAL') AS genre,
                COALESCE(CAST((m.release_year / 10) * 10 AS VARCHAR), 'Subtotal Género') AS decade,
                COUNT(*) AS total_movies,
                ROUND(AVG(f.imdb_rating), 2) AS avg_imdb_rating,
                SUM(f.movielens_rating_count) AS total_ml_ratings
            FROM fact_movie_metrics f
            JOIN dim_movie m ON f.movie_sk = m.movie_sk
            JOIN dim_genre g ON f.primary_genre_sk = g.genre_sk
            WHERE g.genre_name IN ('Action', 'Comedy', 'Drama') 
              AND m.release_year BETWEEN 1990 AND 2019
            GROUP BY ROLLUP (g.genre_name, (m.release_year / 10) * 10)
            ORDER BY g.genre_name NULLS LAST, decade NULLS LAST;
        """,

        "Q5_Mayor_Discrepancia_IMDb_vs_MovieLens": """
            SELECT 
                m.title,
                m.release_year,
                f.imdb_rating,
                ROUND(f.movielens_avg_rating * 2, 2) AS movielens_on_10,
                ROUND(ABS(f.imdb_rating - (f.movielens_avg_rating * 2)), 2) AS rating_gap,
                f.imdb_votes,
                f.movielens_rating_count
            FROM fact_movie_metrics f
            JOIN dim_movie m ON f.movie_sk = m.movie_sk
            WHERE f.imdb_votes >= 20000 AND f.movielens_rating_count >= 1000
            ORDER BY rating_gap DESC
            LIMIT 10;
        """
    }

    benchmarks = []

    with engine.connect() as conn:
        for q_name, sql in queries.items():
            print(f"--- Ejecutando {q_name} ---")
            t0 = time.perf_counter()
            df = pd.read_sql(text(sql), conn)
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
            
            print(df.to_string(index=False))
            print(f"Tiempo de ejecución: {elapsed_ms} ms\n")
            
            benchmarks.append({
                "Consulta": q_name,
                "Filas Devueltas": len(df),
                "Tiempo (ms)": elapsed_ms
            })

    print("=== TABLA RESUMEN DE RENDIMIENTO (BENCHMARK PARA INFORME) ===")
    print(pd.DataFrame(benchmarks).to_string(index=False))

if __name__ == "__main__":
    run_analytics()
