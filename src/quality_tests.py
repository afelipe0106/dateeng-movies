import pandas as pd
from sqlalchemy import create_engine, text
import sys

DB_URL = "postgresql+psycopg://admin:adminpassword@localhost:5432/movies_warehouse"
engine = create_engine(DB_URL)

def run_quality_checks():
    print("=== INICIANDO AUDITORÍA AUTOMÁTICA DE CALIDAD DE DATOS (PARTE 3) ===\n")
    
    # Definimos las pruebas SQL (cada consulta devuelve el número de errores/anomalías detectadas)
    tests = [
        # 1. Pruebas de Volumen (comprobar que las tablas no están vacías)
        {
            "category": "Volumen",
            "name": "Tabla fact_movie_metrics contiene registros (> 0)",
            "query": "SELECT CASE WHEN COUNT(*) > 0 THEN 0 ELSE 1 END FROM fact_movie_metrics;"
        },
        {
            "category": "Volumen",
            "name": "Tabla dim_movie contiene registros (> 0)",
            "query": "SELECT CASE WHEN COUNT(*) > 0 THEN 0 ELSE 1 END FROM dim_movie;"
        },
        
        # 2. Pruebas de Integridad (unicidad y relaciones sin huérfanos)
        {
            "category": "Integridad",
            "name": "Unicidad de imdb_id en dim_movie (sin duplicados)",
            "query": "SELECT COUNT(*) - COUNT(DISTINCT imdb_id) FROM dim_movie;"
        },
        {
            "category": "Integridad",
            "name": "Sin registros huérfanos entre fact_movie_metrics y dim_movie",
            "query": """
                SELECT COUNT(*) FROM fact_movie_metrics f 
                LEFT JOIN dim_movie m ON f.movie_sk = m.movie_sk 
                WHERE m.movie_sk IS NULL;
            """
        },

        # 3. Pruebas de Dominio y Actualidad (rangos válidos y nulos)
        {
            "category": "Dominio",
            "name": "Notas de IMDb dentro del rango válido [0.0 - 10.0]",
            "query": "SELECT COUNT(*) FROM fact_movie_metrics WHERE imdb_rating < 0 OR imdb_rating > 10;"
        },
        {
            "category": "Dominio",
            "name": "Notas de MovieLens dentro del rango válido [0.0 - 5.0]",
            "query": "SELECT COUNT(*) FROM fact_movie_metrics WHERE movielens_avg_rating < 0 OR movielens_avg_rating > 5;"
        },
        {
            "category": "Dominio",
            "name": "Títulos de películas no nulos ni vacíos",
            "query": "SELECT COUNT(*) FROM dim_movie WHERE title IS NULL OR TRIM(title) = '';"
        },
        {
            "category": "Actualidad",
            "name": "Años de estreno coherentes (entre 1888 y 2026)",
            "query": "SELECT COUNT(*) FROM dim_movie WHERE release_year < 1888 OR release_year > 2026;"
        }
    ]

    all_passed = True
    results_summary = []

    with engine.connect() as conn:
        for t in tests:
            anomalies = conn.execute(text(t["query"])).scalar()
            status = "PASS ✅" if anomalies == 0 else f"FAIL ❌ ({anomalies} anomalías)"
            if anomalies > 0:
                all_passed = False
            
            results_summary.append({
                "Categoría": t["category"],
                "Prueba de Calidad": t["name"],
                "Anomalías": anomalies,
                "Estado": status
            })

    df_results = pd.DataFrame(results_summary)
    print(df_results.to_string(index=False))
    
    print("\n" + "="*65)
    if all_passed:
        print("RESULTADO GLOBAL: TODAS LAS PRUEBAS SUPERADAS CON ÉXITO.")
    else:
        print("RESULTADO GLOBAL: SE DETECTARON ANOMALÍAS (revisar tabla superior).")

if __name__ == "__main__":
    run_quality_checks()
