#pip install openmeteo-requests
#pip install requests-cache retry-requests numpy pandas

import openmeteo_requests
from datetime import datetime, timedelta
import os
import requests_cache
import joblib
import pandas as pd
from pathlib import Path
from retry_requests import retry
from sqlalchemy import create_engine, text

def getMeteoData(city_name:str, city_lat:float, city_lon:float, start_date:str, end_date:str) -> pd.DataFrame:

    """
    
    start_date: yyyy-mm-dd
    end_date: yyyy-mm-dd
    
    """

    # Setup the Open-Meteo API client with cache and retry on error
    cache_session = requests_cache.CachedSession('.cache', expire_after = -1)
    retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
    openmeteo = openmeteo_requests.Client(session = retry_session)

    # Make sure all required weather variables are listed here
    # The order of variables in hourly or daily is important to assign them correctly below
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": city_lat,
        "longitude": city_lon,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": ["temperature_2m", "relative_humidity_2m", "apparent_temperature", "precipitation", "rain", "snowfall", "weather_code", "surface_pressure", "cloud_cover", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "wind_speed_10m", "wind_direction_10m"]
    }
    responses = openmeteo.weather_api(url, params=params)

    # Process first location. Add a for-loop for multiple locations or weather models
    response = responses[0]
    print(f"Name: {city_name}")
    print(f"Coordinates: {response.Latitude()}°N {response.Longitude()}°E")
    print(f"Elevation: {response.Elevation()} m asl")

    # Process hourly data. The order of variables needs to be the same as requested.
    hourly = response.Hourly()
    hourly_temperature_2m = hourly.Variables(0).ValuesAsNumpy()
    hourly_relative_humidity_2m = hourly.Variables(1).ValuesAsNumpy()
    hourly_apparent_temperature = hourly.Variables(2).ValuesAsNumpy()
    hourly_precipitation = hourly.Variables(3).ValuesAsNumpy()
    hourly_rain = hourly.Variables(4).ValuesAsNumpy()
    hourly_snowfall = hourly.Variables(5).ValuesAsNumpy()
    hourly_weather_code = hourly.Variables(6).ValuesAsNumpy()
    hourly_surface_pressure = hourly.Variables(7).ValuesAsNumpy()
    hourly_cloud_cover = hourly.Variables(8).ValuesAsNumpy()
    hourly_cloud_cover_low = hourly.Variables(9).ValuesAsNumpy()
    hourly_cloud_cover_mid = hourly.Variables(10).ValuesAsNumpy()
    hourly_cloud_cover_high = hourly.Variables(11).ValuesAsNumpy()
    hourly_wind_speed_10m = hourly.Variables(12).ValuesAsNumpy()
    hourly_wind_direction_10m = hourly.Variables(13).ValuesAsNumpy()

    hourly_data = {"date": pd.date_range(
        start = pd.to_datetime(hourly.Time(), unit = "s", utc = True),
        end = pd.to_datetime(hourly.TimeEnd(), unit = "s", utc = True),
        freq = pd.Timedelta(seconds = hourly.Interval()),
        inclusive = "left"
    )}

    hourly_data["temperature_2m"] = hourly_temperature_2m
    hourly_data["relative_humidity_2m"] = hourly_relative_humidity_2m
    hourly_data["apparent_temperature"] = hourly_apparent_temperature
    hourly_data["precipitation"] = hourly_precipitation
    hourly_data["rain"] = hourly_rain
    hourly_data["snowfall"] = hourly_snowfall
    hourly_data["weather_code"] = hourly_weather_code
    hourly_data["surface_pressure"] = hourly_surface_pressure
    hourly_data["cloud_cover"] = hourly_cloud_cover
    hourly_data["cloud_cover_low"] = hourly_cloud_cover_low
    hourly_data["cloud_cover_mid"] = hourly_cloud_cover_mid
    hourly_data["cloud_cover_high"] = hourly_cloud_cover_high
    hourly_data["wind_speed_10m"] = hourly_wind_speed_10m
    hourly_data["wind_direction_10m"] = hourly_wind_direction_10m

    hourly_dataframe = pd.DataFrame(data = hourly_data)

    return hourly_dataframe


def clean_data(open_meteo_df:pd.DataFrame, city_id:int) -> pd.DataFrame:
    open_meteo_df.columns = [col.split(' ')[0] for col in open_meteo_df.columns]

    open_meteo_df = open_meteo_df.dropna()

    open_meteo_df['date'] = pd.to_datetime(open_meteo_df['date'])

    open_meteo_df['raining'] = (open_meteo_df['precipitation'] > 0).astype(int)
    open_meteo_df['weather_code'] = open_meteo_df['weather_code'].astype(int)

    open_meteo_df.insert(1,'year',open_meteo_df['date'].dt.year)
    open_meteo_df.insert(2,'month',open_meteo_df['date'].dt.month)
    open_meteo_df.insert(3,'day',open_meteo_df['date'].dt.day)
    open_meteo_df.insert(4,'hour',open_meteo_df['date'].dt.hour)
    open_meteo_df.insert(5,'day_of_week',open_meteo_df['date'].dt.day_of_week)
    open_meteo_df['date'] = open_meteo_df['date'].dt.date

    open_meteo_df.insert(6,'city_id',city_id)

    # Fill missing values
    open_meteo_df = open_meteo_df.ffill()

    # open_meteo_df.dropna(subset=features + ['weather_code', 'raining'], inplace=True)
    # open_meteo_df[features] = scaler.transform(open_meteo_df[features])
    # open_meteo_df['weather_code_encoded'] = encoder.transform(open_meteo_df['weather_code'])

    return open_meteo_df


if __name__ == "__main__":

    SEQ_LEN = 168

    user = 'root'
    password = '2TheProBro3'
    host = 'localhost'
    database =  'main'

    engine = create_engine(f"mysql+mysqlconnector://{user}:{password}@{host}/{database}")

    with engine.begin() as conn:
        cities_df = pd.read_sql_query("SELECT DISTINCT city_id, name, latitude, longitude FROM cities",con=conn)
        cities = {
            row['city_id']:{
                "city_name":row['name'],
                "city_lat":row['latitude'],
                "city_lon":row['longitude']
            } 
            for _,row in cities_df.iterrows()}

        # Start date fa una setmana
        start_date_df = pd.read_sql_query("SELECT date FROM weather WHERE raining_probability IS NOT NULL", con=conn)
        start_date = pd.to_datetime(start_date_df['date'][0]).strftime("%Y-%m-%d")
        
        # End date ahir
        end_date = (datetime.today() - timedelta(days=2)).strftime("%Y-%m-%d")

        input(f"start_date: {start_date}\nend_date: {end_date}")

        features_df = pd.read_sql_query("SELECT city_id, features FROM models_guide WHERE model_type = 'weather'", conn)
        models_features = {row['city_id']:row['features'] for _,row in features_df.iterrows()}


    for city_id, values in cities.items():
        try:
            city_name = values['city_name']
            city_name_clean = values['city_name'].lower().strip().replace(" ","")
            city_lat = values['city_lat']
            city_lon = values['city_lon']

            print(f"\nAjustando modelo para: {city_name}")
            
            features_str = models_features.get(city_id)

            if not features_str:
                print(f"Sin features para {city_name}")
                continue

            features = [f.strip() for f in features_str.split(',')]

            # === Obtener datos de la API ===
            print(f"Obteniendo datos meteorologicos para {city_name}")
            hourly_df = getMeteoData(city_name_clean, city_lat, city_lon, start_date, end_date)
            if hourly_df is None or hourly_df.empty:
                print(f"No hay datos para {city_name}")
                continue

            # === Limpiar y transformar ===
            print(f"Limpiando datos para {city_name}")
            cleaned_hourly_df = clean_data(hourly_df, city_id)

            print(f"Eliminando registros antiguos desde {start_date} para {city_name}")

            with engine.begin() as conn:
                conn.execute(
                    text("""
                        DELETE FROM weather 
                        WHERE city_id = :city_id
                        AND date >= :start_date
                    """),
                    {
                        "city_id": city_id,
                        "start_date": start_date
                    }
                )

            print(f"Insertando nuevos datos para {city_name}")
            if not cleaned_hourly_df.empty:
                cleaned_hourly_df.to_sql("weather", engine, if_exists="append", index=False)
            else:
                print(f"Advertencia: cleaned_hourly_df vacío para {city_name}")
        
        except Exception as e:
            print(e)
            break
