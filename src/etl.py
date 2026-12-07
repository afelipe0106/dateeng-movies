import os
import zipfile
import requests
import pandas as pd
from sqlalchemy import create_engine, text
import time

# 1. Configuración de conexión a PostgreSQL (usando psycopg3)
DB_URL = "postgresql+psycopg://admin:adminpassword@localhost:5432/movies_warehouse"
engine = create_engine(DB_URL)
DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)

def download_datasets():
    print("--- 1. Descargando datasets reales (MovieLens + IMDb) ---")
    
    # Fuente 1: MovieLens 25M (URL directa al archivo ZIP)
    ml_url = "https://files.grouplens.org/datasets/movielens/ml-25m.zip"
    ml_zip_path = os.path.join(DATA_DIR, "ml-25m.zip")
    
    if not os.path.exists(os.path.join(DATA_DIR, "ml-25m")):
        print("Descargando MovieLens 25M (250 MB, puede tardar 1-2 minutos)...")
        r = requests.get(ml_url, stream=True)
        r.raise_for_status()
        with open(ml_zip_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024*1024):
                f.write(chunk)
        print("Descomprimiendo MovieLens...")
        with zipfile.ZipFile(ml_zip_path, 'r') as zip_ref:
            zip_ref.extractall(DATA_DIR)
    else:
        print("MovieLens ya descargado.")

    # Fuente 2: IMDb Datasets oficiales (URLs exactas completas)
        # Fuente 2: IMDb Datasets oficiales
        base_imdb = "https://datasets." + "imdbws." + "com/"
    imdb_filenames = [
        "title.basics.tsv.gz",
        "title.ratings.tsv.gz",
        "title.principals.tsv.gz",
        "name.basics.tsv.gz"
    ]
    imdb_files = {name: base_imdb + name for name in imdb_filenames}


    for filename, url in imdb_files.items():
        filepath = os.path.join(DATA_DIR, filename)
        if not os.path.exists(filepath):
            print(f"Descargando {filename} de IMDb...")
            r = requests.get(url, stream=True)
            r.raise_for_status()
            with open(filepath, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024*1024):
                    f.write(chunk)
        else:
            print(f"{filename} ya descargado.")

def run_etl():
    start_time = time.time()
    download_datasets()
    
    print("\n--- 2. Extrayendo y Transformando MovieLens ---")
    ml_dir = os.path.join(DATA_DIR, "ml-25m")
    links = pd.read_csv(os.path.join(ml_dir, "links.csv"), dtype={"imdbId": str})
    links["imdb_id"] = "tt" + links["imdbId"].str.zfill(7)
    
    print("Agregando 25 millones de valoraciones de MovieLens...")
    ratings_ml = pd.read_csv(os.path.join(ml_dir, "ratings.csv"), usecols=["movieId", "rating"])
    ml_stats = ratings_ml.groupby("movieId").agg(
        movielens_avg_rating=("rating", "mean"),
        movielens_rating_count=("rating", "count")
    ).reset_index()
    ml_stats["movielens_avg_rating"] = ml_stats["movielens_avg_rating"].round(2)
    
    ml_merged = pd.merge(links[["movieId", "imdb_id"]], ml_stats, on="movieId", how="inner")
    valid_imdb_ids = set(ml_merged["imdb_id"])
    print(f"Películas cruzadas disponibles en MovieLens: {len(valid_imdb_ids)}")

    print("\n--- 3. Extrayendo y Transformando IMDb ---")
    basics_chunks = []
    for chunk in pd.read_csv(os.path.join(DATA_DIR, "title.basics.tsv.gz"), sep="\t", na_values="\\N", chunksize=200000, low_memory=False):
        filtered = chunk[(chunk["tconst"].isin(valid_imdb_ids)) & (chunk["titleType"] == "movie")]
        basics_chunks.append(filtered[["tconst", "primaryTitle", "startYear", "runtimeMinutes", "genres"]])
    imdb_basics = pd.concat(basics_chunks, ignore_index=True)
    
    imdb_basics["startYear"] = pd.to_numeric(imdb_basics["startYear"], errors="coerce")
    imdb_basics["runtimeMinutes"] = pd.to_numeric(imdb_basics["runtimeMinutes"], errors="coerce")
    imdb_basics["primary_genre"] = imdb_basics["genres"].fillna("Unknown").apply(lambda x: x.split(",")[0])
    
    imdb_ratings = pd.read_csv(os.path.join(DATA_DIR, "title.ratings.tsv.gz"), sep="\t", na_values="\\N")
    imdb_ratings = imdb_ratings[imdb_ratings["tconst"].isin(set(imdb_basics["tconst"]))]

    print("Procesando reparto principal de IMDb...")
    principals_chunks = []
    target_tconsts = set(imdb_basics["tconst"])
    for chunk in pd.read_csv(os.path.join(DATA_DIR, "title.principals.tsv.gz"), sep="\t", na_values="\\N", chunksize=500000):
        filtered = chunk[(chunk["tconst"].isin(target_tconsts)) & (chunk["ordering"] == 1)]
        principals_chunks.append(filtered[["tconst", "nconst"]])
    imdb_principals = pd.concat(principals_chunks, ignore_index=True).drop_duplicates(subset=["tconst"])

    target_nconsts = set(imdb_principals["nconst"])
    names_chunks = []
    for chunk in pd.read_csv(os.path.join(DATA_DIR, "name.basics.tsv.gz"), sep="\t", na_values="\\N", chunksize=500000):
        filtered = chunk[chunk["nconst"].isin(target_nconsts)]
        names_chunks.append(filtered[["nconst", "primaryName", "birthYear", "primaryProfession"]])
    imdb_names = pd.concat(names_chunks, ignore_index=True).drop_duplicates(subset=["nconst"])
    imdb_names["birthYear"] = pd.to_numeric(imdb_names["birthYear"], errors="coerce")
    imdb_names["primaryProfession"] = imdb_names["primaryProfession"].fillna("Unknown").apply(lambda x: x.split(",")[0])

    print("\n--- 4. Cargando Dimensiones y Hechos en PostgreSQL ---")
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE fact_movie_metrics, dim_movie, dim_genre, dim_person RESTART IDENTITY CASCADE;"))

    # A) Cargar dim_genre
    genres_df = pd.DataFrame({"genre_name": imdb_basics["primary_genre"].unique()})
    genres_df.to_sql("dim_genre", engine, if_exists="append", index=False)
    dim_genre_db = pd.read_sql("SELECT genre_sk, genre_name FROM dim_genre", engine)

    # B) Cargar dim_person
    persons_df = imdb_names.rename(columns={
        "nconst": "imdb_person_id",
        "primaryName": "full_name",
        "birthYear": "birth_year",
        "primaryProfession": "primary_profession"
    })
    persons_df.to_sql("dim_person", engine, if_exists="append", index=False)
    dim_person_db = pd.read_sql("SELECT person_sk, imdb_person_id FROM dim_person", engine)

    # C) Cargar dim_movie
    movies_df = pd.merge(
        imdb_basics[["tconst", "primaryTitle", "startYear", "runtimeMinutes"]],
        ml_merged[["imdb_id", "movieId"]],
        left_on="tconst", right_on="imdb_id", how="inner"
    ).rename(columns={
        "movieId": "movielens_id",
        "primaryTitle": "title",
        "startYear": "release_year",
        "runtimeMinutes": "runtime_minutes"
    })[["imdb_id", "movielens_id", "title", "release_year", "runtime_minutes"]]
    
    movies_df.to_sql("dim_movie", engine, if_exists="append", index=False)
    dim_movie_db = pd.read_sql("SELECT movie_sk, imdb_id FROM dim_movie", engine)

    # D) Construir y cargar fact_movie_metrics
    fact_df = imdb_basics[["tconst", "primary_genre"]].merge(
        dim_movie_db, left_on="tconst", right_on="imdb_id", how="inner"
    ).merge(
        dim_genre_db, left_on="primary_genre", right_on="genre_name", how="left"
    ).merge(
        imdb_principals, on="tconst", how="left"
    ).merge(
        dim_person_db, left_on="nconst", right_on="imdb_person_id", how="left"
    ).merge(
        imdb_ratings, on="tconst", how="left"
    ).merge(
        ml_merged[["imdb_id", "movielens_avg_rating", "movielens_rating_count"]], on="imdb_id", how="inner"
    )

    final_fact = fact_df[[
        "movie_sk", "genre_sk", "person_sk",
        "averageRating", "numVotes",
        "movielens_avg_rating", "movielens_rating_count"
    ]].rename(columns={
        "genre_sk": "primary_genre_sk",
        "person_sk": "lead_person_sk",
        "averageRating": "imdb_rating",
        "numVotes": "imdb_votes"
    })

    final_fact.to_sql("fact_movie_metrics", engine, if_exists="append", index=False)
    
    elapsed = round(time.time() - start_time, 2)
    print(f"\n¡ETL COMPLETADO EN {elapsed} SEGUNDOS!")
    print(f"Total películas cargadas en el Data Warehouse: {len(final_fact)}")

if __name__ == "__main__":
    run_etl()
