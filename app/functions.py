import pandas as pd
from fastapi import Depends, HTTPException
from database import get_db
import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session
from models import User, Place, PlaceSeen, Schedule, Route, ModelsGuide, Weather
from sqlalchemy import select, func, literal, and_, case
from datetime import timedelta, datetime, time
import openrouteservice
import networkx as nx
from itertools import combinations
import os
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# CAMBIO: factor común para evitar repetición
def load_dataframes(db: Session):
    users_df = pd.read_sql(select(User), db.bind)
    places_df = pd.read_sql(select(Place), db.bind)
    places_seen_df = pd.read_sql(select(PlaceSeen), db.bind)
    return users_df, places_df, places_seen_df,


def place_recommender(user_id: int, cluster: str, users: pd.DataFrame, places: pd.DataFrame, places_seen: pd.DataFrame):
    # 1. Filtrado colaborativo por cluster
    cluster_users = users[users['cluster'] == cluster]['user_id'].tolist()

    cluster_ratings = places_seen[places_seen['user_id'].isin(cluster_users)]
    cluster_avg_ratings = (
        cluster_ratings.groupby('place_id')['rating']
        .mean()
        .reset_index()
        .rename(columns={'rating': 'cluster_score'})
    )

    # 2. Recomendación por contenido
    places['combined'] = (
        places['type'].fillna('') + ' ' +
        places['attributes'].fillna('') + ' ' +
        places['environment'].fillna('')
    )

    # CAMBIO: solo generamos TF-IDF si hay vistos buenos
    vistos_usuario = places_seen[places_seen['user_id'] == user_id]
    vistos_buenos = vistos_usuario[vistos_usuario['rating'] >= 7.0]
    vistos_ids = vistos_usuario['place_id'].tolist()

    if vistos_buenos.empty:
        content_scores = pd.DataFrame(columns=['place_id', 'content_score'])
    else:
        tfidf = TfidfVectorizer(max_features=1000)  # CAMBIO: limitar features para eficiencia
        tfidf_matrix = tfidf.fit_transform(places['combined'])

        idx_vistos = places[places['place_id'].isin(vistos_buenos['place_id'])].index
        sim_total = cosine_similarity(tfidf_matrix, tfidf_matrix[idx_vistos]).mean(axis=1)

        content_scores = pd.DataFrame({
            'place_id': places['place_id'],
            'content_score': sim_total
        })

    # 3. Fusionar recomendaciones
    recomendados = places[['place_id', 'name', 'city_id', 'type', 'attributes', 'popularity']].copy()
    recomendados = recomendados.merge(cluster_avg_ratings, on='place_id', how='left')
    recomendados = recomendados.merge(content_scores, on='place_id', how='left')

    # CAMBIO: excluir lugares ya vistos
    recomendados = recomendados[~recomendados['place_id'].isin(vistos_ids)]

    cities_seen = places[places['place_id'].isin(vistos_ids)]['city_id'].unique()
    recomendados = recomendados[~recomendados['city_id'].isin(cities_seen)]

    recomendados['cluster_score'] = recomendados['cluster_score'].fillna(0)
    recomendados['content_score'] = recomendados['content_score'].fillna(0)

    recomendados['hybrid_score'] = 0.7 * recomendados['cluster_score'] + 0.3 * recomendados['content_score']

    recomendados = recomendados.sort_values(by='hybrid_score', ascending=False)

    return recomendados[['place_id', 'name', 'city_id', 'hybrid_score', 'type', 'attributes']]


def city_recommender(recomendaciones_df: pd.DataFrame, top_n: int = 5):
    ciudad_scores = (
        recomendaciones_df
        .groupby('city_id')
        .agg(
            total_score=('hybrid_score', 'sum'),
            lugar_count=('place_id', 'count')
        )
        .reset_index()
    )

    ciudad_scores['score_promedio'] = ciudad_scores['total_score'] / ciudad_scores['lugar_count']

    return ciudad_scores.sort_values(by='score_promedio', ascending=False).head(top_n)


def predict_place_attendance(
        place_id: int,
        weather_df: pd.DataFrame,
        features:list,
        db: Session = Depends(get_db)
    ):
    try:
        model_path = os.path.join(BASE_DIR, "models", "attendance", f"{place_id}_attendance_model.pkl")
        model = joblib.load(model_path)

        if 'place_id' not in weather_df.columns:
            weather_df.insert(0, 'place_id', place_id)
        else:
            weather_df['place_id'] = place_id  # overwrite if needed


        X_input = weather_df[features]
        weather_df['attendance'] = model.predict(X_input)
        weather_df['attendance'] = np.clip(weather_df['attendance'], 0, None).astype(int)

        predictions = []

        # COMPROBAR QUE PLACE ESTE ABIERTO
        for _, row in weather_df.iterrows():
            schedules = db.query(
                Schedule.status,
                Schedule.visit_duration
            ).filter(
                Schedule.place_id == place_id,
                Schedule.day_of_week == row['weekday'],
                func.str_to_date(func.concat(Schedule.start_date, literal(f"-{row['year']}")), '%d-%m-%Y') <= row['date'],
                func.str_to_date(func.concat(Schedule.end_date, literal(f"-{row['year']}")), '%d-%m-%Y') >= row['date'],
                Schedule.opening_time <= func.time(f"{row['hour']}:00:00"),
                Schedule.last_admission >= func.time(f"{row['hour']}:00:00")
            ).all()

            if schedules:
                schedule = schedules[0]

                if schedule.status:
                    row_dict = row.to_dict()
                    row_dict['duration'] = schedule.visit_duration
                    predictions.append(row_dict)

        # Final DataFrame with additional duration column
        predictions_df = pd.DataFrame(predictions, columns=[
            'place_id', 'hour', 'day_of_month', 'month', 'year',
            'weather_code', 'raining', 'attendance', 'duration'
        ])

        filtered_df = predictions_df[(predictions_df['hour'] >= 8) & (predictions_df['hour'] <= 23)]

        # Obtener por día la hora con menor asistencia dentro del rango especificado
        min_by_day = filtered_df.loc[
            filtered_df.groupby(['year', 'month', 'day_of_month'])['attendance'].idxmin()
        ].reset_index(drop=True)

        return min_by_day
    
    except Exception as e:
        print(e)
        return None


def predict_attendance_for_place(place, weather_df, db):
    features_str = (
        db.query(ModelsGuide.features)
        .filter(
            and_(
                ModelsGuide.place_id == place.place_id,
                ModelsGuide.model_type == 'attendance'
            )
        )
        .first()
    )
    features = features_str.features.split(',')

    min_by_day = predict_place_attendance(
        place_id=place.place_id,
        weather_df=weather_df,
        features=features,
        db=db
    )

    min_by_day['place_name'] = place.name
    min_by_day['latitude'] = place.latitude
    min_by_day['longitude'] = place.longitude
    min_by_day['avg_rating'] = round(float(place.avg_rating), 2)

    return min_by_day


def asignar_place_id_a_franjas(df):
    """
    Recibe un DataFrame con columnas al menos:
    ['place_id', 'year', 'month', 'day_of_month', 'hour', 'weather_code', 'raining',
     'attendance', 'duration', 'place_name', 'latitude', 'longitude', 'avg_rating']
     
    Devuelve un DataFrame con asignación única de place_id a franjas sin solapamientos,
    con solo las columnas mencionadas, ordenado por year, month, day_of_month, hour.
    """
    df = df.copy()
    df['franja'] = list(zip(df['year'], df['month'], df['day_of_month'], df['hour']))
    
    grupos = df.groupby('franja')
    franjas_conflictivas = [f for f, g in grupos if len(g) > 1]
    franjas_no_conflictivas = [f for f in df['franja'].unique() if f not in franjas_conflictivas]
    
    df_conflictivo = df[df['franja'].isin(franjas_conflictivas)]
    df_no_conflictivo = df[df['franja'].isin(franjas_no_conflictivas)]
    
    asignaciones = {}
    
    # Asignar place_id en franjas no conflictivas directamente
    for _, row in df_no_conflictivo.iterrows():
        place = row['place_id']
        franja = row['franja']
        if place not in asignaciones:
            asignaciones[place] = franja
    
    # Para place_id en franjas conflictivas, asignar sin solapar
    place_to_franjas = defaultdict(set)
    for _, row in df_conflictivo.iterrows():
        place_to_franjas[row['place_id']].add(row['franja'])
    
    franjas_ocupadas = set()
    for place, franjas in place_to_franjas.items():
        asignada = False
        for franja in franjas:
            if franja not in franjas_ocupadas:
                asignaciones[place] = franja
                franjas_ocupadas.add(franja)
                asignada = True
                break
        if not asignada:
            asignaciones[place] = None
    
    cols = ['place_id', 'hour', 'day_of_month', 'month', 'year', 'weather_code', 'raining',
            'attendance', 'duration', 'place_name', 'latitude', 'longitude', 'avg_rating']
    
    filas_seleccionadas = []
    
    for place, franja in asignaciones.items():
        if franja is not None:
            fila = df[(df['place_id'] == place) & (df['franja'] == franja)].iloc[0]
            filas_seleccionadas.append(fila[cols])
    
    df_resultado = pd.DataFrame(filas_seleccionadas).reset_index(drop=True)
    df_resultado_sorted = df_resultado.sort_values(['year', 'month', 'day_of_month', 'hour']).reset_index(drop=True)
    
    return df_resultado_sorted


def generate_visit_schedule(df):
    schedule = defaultdict(list)
    for _, row in df.iterrows():
        date_key = f"{row['year']}-{row['month']:02d}-{row['day_of_month']:02d}"
        schedule[date_key].append({
            "place_id": row["place_id"],
            "place_name": row['place_name'],
            "latitude": row["latitude"],
            "longitude": row["longitude"],
            "avg_rating": row["avg_rating"],
            "duration": row["duration"],
            "hour": row["hour"],
            "attendance": row["attendance"],
            "weather_code": row["weather_code"],
            "raining":row["raining"]
        })
    return schedule


def get_weather_dataframe(city_id, start_date, end_date, db):
    weather = (
        db.query(
            Weather.date,
            Weather.hour,
            Weather.year,
            Weather.month,
            Weather.day.label('day_of_month'),
            Weather.day_of_week.label("weekday"),
            Weather.weather_code,
            case((Weather.raining_probability > 0.7, 1), else_=0).label("raining"),
            case((Weather.day_of_week.in_([5, 6]), 1), else_=0).label("is_weekend")
        )
        .filter(
            and_(
                Weather.city_id == city_id,
                Weather.date >= start_date,
                Weather.date <= end_date
            )
        )
        .all()
    )
    weather_df = pd.DataFrame([w._asdict() for w in weather])
    if weather_df.empty:
        raise HTTPException(
            status_code=404,
            detail=f"No weather data for city_id {city_id} between {start_date} and {end_date}"
        )
    return weather_df


def store_and_get_routes(nodes: pd.DataFrame, db: Session = Depends(get_db), mode: str = 'foot-walking'):
    """
    Comprueba si existen rutas entre lugares en la BBDD. Si no, las pide a la API y las almacena.
    Devuelve todas las rutas (existentes + nuevas).

    :param nodes: DataFrame con columnas ['place_id', 'latitude', 'longitude']
    :param db: SQLAlchemy Session
    :param api_key: ORS API key
    :param mode: 'foot-walking' o 'driving-car'
    :return: lista de rutas con from, to, mode, duration_min, geometry
    """
    api_key = '5b3ce3597851110001cf6248d3ad8bc58b1345188c7763785f7cfded'

    client = openrouteservice.Client(key=api_key)
    routes_output = []

    for place1, place2 in combinations(nodes.itertuples(index=False), 2):

        if place1.place_id == place2.place_id:
            continue

        for a, b in [(place1, place2), (place2, place1)]:
            route_db = db.query(Route).filter(
                and_(
                    Route.from_place_id == a.place_id,
                    Route.to_place_id == b.place_id,
                    Route.mode == mode
                )
            ).one_or_none()

            if route_db:
                routes_output.append({
                    "from": route_db.from_place_id,
                    "to": route_db.to_place_id,
                    "mode": route_db.mode,
                    "duration_min": round(route_db.duration_min, 2),
                    "geometry": route_db.geometry
                })
                continue

            coords = [
                (a.longitude, a.latitude),
                (b.longitude, b.latitude)
            ]

            try:
                route = client.directions(coords, profile=mode, format='geojson')
                summary = route['features'][0]['properties']['summary']
                geometry = route['features'][0]['geometry']['coordinates']
                duration_min = summary['duration'] / 60  # minutos
                geometry_latlon = [[lat, lon] for lon, lat in geometry]

                new_route = Route(
                    from_place_id=a.place_id,
                    to_place_id=b.place_id,
                    mode=mode,
                    duration_min=duration_min,
                    geometry=geometry_latlon
                )

                db.add(new_route)
                db.commit()

                routes_output.append({
                    "from": a.place_id,
                    "to": b.place_id,
                    "mode": "walking" if mode == "foot-walking" else "driving",
                    "duration_min": round(duration_min, 2),
                    "geometry": geometry_latlon
                })

            except Exception as e:
                print(f"Error en ruta de {a.place_id} a {b.place_id}: {e}")
                db.rollback()
                break

    return routes_output


def get_ruta_optima_por_dia(daily_places: dict, routes_output: list):
    """
    :param daily_places: defaultdict con días como claves y lista de dicts con lugares (place_id, duration, hour, etc)
    :param routes_output: lista de dicts con from, to, duration_min, geometry
    :return: dict con estructura: {dia: {places: [...], geometry: [...]}}, sin solapamientos
    """
    resultados = {}

    # Lookup para duración de visita por place_id
    duration_lookup = {
        p["place_id"]: timedelta(hours=p["duration"].hour, minutes=p["duration"].minute).total_seconds() / 60
        for dia, places in daily_places.items() for p in places
    }

    # Lookup para rutas por (from, to)
    rutas_dict = {
        (r["from"], r["to"]): r for r in routes_output
    }

    for dia, places in daily_places.items():
        if len(places) < 2:
            continue

        G = nx.DiGraph()
        place_info = {p["place_id"]: p for p in places}

        # Aristas con peso = duración visita + tiempo trayecto
        for a in places:
            for b in places:
                if a["place_id"] == b["place_id"]:
                    continue
                key = (a["place_id"], b["place_id"])
                if key in rutas_dict:
                    peso = duration_lookup[a["place_id"]] + rutas_dict[key]["duration_min"]
                    G.add_edge(a["place_id"], b["place_id"], weight=peso)

        # Dijkstra desde el primer lugar del día
        origen = places[0]["place_id"]
        try:
            _, paths = nx.single_source_dijkstra(G, source=origen)
        except Exception as e:
            print(f"Error Dijkstra {dia}: {e}")
            continue

        # Filtrar caminos válidos (sin solapamientos horarios)
        camino_valido = None
        for path in sorted(paths.values(), key=lambda x: -len(x)):  # prioriza caminos largos
            es_valido = True
            current_time = datetime.combine(datetime.today(), time(hour=place_info[path[0]]["hour"]))
            for i in range(len(path) - 1):
                a, b = path[i], path[i+1]
                dur_visita = duration_lookup[a]
                ruta = rutas_dict.get((a, b))
                if not ruta:
                    es_valido = False
                    break
                dur_trayecto = ruta["duration_min"]
                current_time += timedelta(minutes=dur_visita + dur_trayecto)

                hora_b = place_info[b]["hour"]
                hora_b_dt = datetime.combine(datetime.today(), time(hour=hora_b))
                if current_time > hora_b_dt:
                    es_valido = False
                    break

            if es_valido:
                camino_valido = path
                break

        if not camino_valido:
            continue  # ningún camino válido

        # Construir lista ordenada de lugares
        places_ordenados = []
        geometria_total = []

        for i, pid in enumerate(camino_valido):
            place = place_info[pid]
            places_ordenados.append({
                "place_id": pid,
                "place_name": place['place_name'],
                "hour": place["hour"],
                "duration": str(place["duration"]),
                "latitude":place["latitude"],
                "longitude":place["longitude"],
                "attendance": place["attendance"],
                "avg_rating": place["avg_rating"],
                "weather_code":place["weather_code"],
                "raining":place["raining"]
            })

            if i < len(camino_valido) - 1:
                seg = (pid, camino_valido[i+1])
                if seg in rutas_dict:
                    geometria_total.extend(rutas_dict[seg]["geometry"])

        resultados[dia] = {
            "places": places_ordenados,
            "geometry": geometria_total
        }

    return resultados