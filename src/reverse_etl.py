import pandas as pd
from sqlalchemy import create_engine, text
import os

DB_URL = "postgresql+psycopg://admin:adminpassword@localhost:5432/movies_warehouse"
engine = create_engine(DB_URL)

def run_reverse_etl():
    print("=== EJECUTANDO PIPELINE DE REVERSE ETL (PARTE 5) ===")
    
    # 1. Extraer conocimiento analítico del Data Warehouse (Top películas recomendadas por género)
    query = """
        WITH ranked AS (
            SELECT 
                g.genre_name AS genre,
                m.imdb_id,
                m.title,
                m.release_year,
                f.imdb_rating,
                f.movielens_avg_rating,
                ROUND((f.imdb_rating + (f.movielens_avg_rating * 2)) / 2, 2) AS consensus_score,
                ROW_NUMBER() OVER (
                    PARTITION BY g.genre_name 
                    ORDER BY (f.imdb_rating + (f.movielens_avg_rating * 2)) DESC
                ) AS rank_pos
            FROM fact_movie_metrics f
            JOIN dim_movie m ON f.movie_sk = m.movie_sk
            JOIN dim_genre g ON f.primary_genre_sk = g.genre_sk
            WHERE f.imdb_votes >= 25000 
              AND f.movielens_rating_count >= 1000
              AND g.genre_name NOT IN ('Unknown', 'Adult')
        )
        SELECT genre, rank_pos, imdb_id, title, release_year, consensus_score
        FROM ranked
        WHERE rank_pos <= 5
        ORDER BY genre, rank_pos;
    """
    
    df_recommendations = pd.read_sql(text(query), engine)
    
    # 2. Escribir de vuelta en una tabla operacional de destino (Operational App Table)
    df_recommendations.to_sql(
        "app_operational_recommendations", 
        engine, 
        if_exists="replace", 
        index=False
    )
    
    # 3. Exportar también como payload JSON para consumo de API externa
    os.makedirs("output", exist_ok=True)
    output_path = "output/api_recommendations_feed.json"
    df_recommendations.to_json(output_path, orient="records", indent=2)
    
    print(f"Reverse ETL completado: {len(df_recommendations)} recomendaciones escritas en la tabla operacional 'app_operational_recommendations' y exportadas a '{output_path}'.")

if __name__ == "__main__":
    run_reverse_etl()
