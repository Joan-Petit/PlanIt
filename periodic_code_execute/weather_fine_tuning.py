from openmeteo_API import getMeteoData, clean_data
import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
from datetime import datetime, timedelta
import os, joblib
from tensorflow.keras.models import load_model
from keras.optimizers import Adam
from sklearn.model_selection import train_test_split
import logging
from logging.handlers import RotatingFileHandler

def create_sequences(df, feature_cols, weather_col, rain_col, seq_length):
    X, y_feat, y_weather, y_rain = [], [], [], []
    data = df[feature_cols].to_numpy()
    targets = df[feature_cols + [weather_col, rain_col]].to_numpy()
    
    for i in range(len(df) - seq_length - 1):
        X.append(data[i:i+seq_length])
        y_feat.append(targets[i+seq_length, :len(feature_cols)])
        y_weather.append(targets[i+seq_length, len(feature_cols)])
        y_rain.append(targets[i+seq_length, len(feature_cols)+1])
    
    return np.array(X), np.array(y_feat), np.array(y_weather), np.array(y_rain)


# === Constantes ===
SEQ_LEN = 168
EPOCHS = 3
BATCH_SIZE = 64
LEARNING_RATE = 1e-4

user = 'root'
password = '2TheProBro3'
host = 'localhost'
database =  'main'

engine = create_engine(f"mysql+mysqlconnector://{user}:{password}@{host}/{database}")

with engine.begin() as conn:
    cities_df = pd.read_sql_query("SELECT DISTINCT city_id, name, latitude, longitude FROM cities",con=conn)
    cities = {
        row['city_id']:row['name']
        for _,row in cities_df.iterrows()}

    max_weather_date_df = pd.read_sql_query("SELECT MAX(date) AS 'date' FROM weather", conn)
    max_weather_date = max_weather_date_df['date'].max()

    # start date hace un mes
    start_date = (max_weather_date - timedelta(weeks=4)).strftime("%Y-%m-%d")

    # end date la ultima fecha de la tabla weather
    end_date = (max_weather_date).strftime("%Y-%m-%d")

    weather_df = pd.read_sql_query(
        ("SELECT * FROM weather WHERE date >= :start_date AND date <= :end_date"),
        conn,
        params={
            "start_date":start_date,
            "end_date":end_date
        })

    features_df = pd.read_sql_query("SELECT city_id, features FROM models_guide WHERE model_type = 'weather'", conn)
    models_features = {row['city_id']:row['features'] for _,row in features_df.iterrows()}



for city_id, city_name in cities.items():
    try:
        model_path = f"/models/{city_name_cleaned}/{city_name_cleaned}_weather_forecasting.h5"

        city_name_cleaned = city_name.lower().replace(" ","")

        model = load_model(model_path)

        city_weather_df = weather_df[weather_df['city_id'] == city_id]
        features = features_df[features_df['city_id'] == city_id].tolist()
        
        # === Crear secuencias ===
        X_recent, y_feat_recent, y_weather_recent, y_rain_recent = create_sequences(
            city_weather_df, features, 'weather_code_encoded', 'raining', SEQ_LEN
        )

        if len(X_recent) < 10:
            print(f"Pocas secuencias válidas para {city_name}")
            continue

        # === Congelar capas excepto salidas ===
        for layer in model.layers:
            if not any(output_name in layer.name for output_name in ['features', 'weather_code', 'raining']):
                layer.trainable = False

        # === Compilar modelo ===
        model.compile(
            optimizer=Adam(learning_rate=LEARNING_RATE),
            loss={
                'features': 'mean_squared_error',
                'weather_code': 'sparse_categorical_crossentropy',
                'raining': 'binary_crossentropy'
            },
            metrics={
                'features': ['mean_absolute_error'],
                'weather_code': ['accuracy'],
                'raining': ['accuracy']
            }
        )

        # === Entrenamiento ===
        X_train, X_val, y_feat_train, y_feat_val, y_weather_train, y_weather_val, y_rain_train, y_rain_val = train_test_split(
            X_recent, y_feat_recent, y_weather_recent, y_rain_recent, test_size=0.2, random_state=42
        )

        history = model.fit(
            X_train,
            [y_feat_train, y_weather_train, y_rain_train],
            validation_data=(X_val, [y_feat_val, y_weather_val, y_rain_val]),
            epochs=EPOCHS,
            batch_size=BATCH_SIZE,
            verbose=1
        )

        print(f"Modelo reentrenado: {city_name}")
        print("Evaluando nuevas métricas...")

        # === Evaluación y actualización de métricas ===
        best_epoch = np.argmin(history.history['val_loss'])
        new_rain_acc = history.history['val_raining_accuracy'][best_epoch]
        new_weather_acc = history.history['val_weather_code_accuracy'][best_epoch]

        with engine.begin() as conn:
            existing_metrics = conn.execute(
                text("""
                    SELECT raining_accuracy, weather_code_accuracy 
                    FROM models_guide 
                    WHERE city_id = :city_id AND model_type = 'weather'
                    """),
                {"city_id": city_id}
            ).fetchone()

            update_required = False
            if existing_metrics:
                old_rain_acc, old_weather_acc = existing_metrics
                update_required = (
                    (old_rain_acc is None or new_rain_acc > old_rain_acc) or
                    (old_weather_acc is None or new_weather_acc > old_weather_acc)
                )

            if update_required:
                conn.execute(
                    text("""
                        UPDATE models_guide 
                        SET raining_accuracy = :rain_acc, 
                            weather_code_accuracy = :weather_acc 
                        WHERE city_id = :city_id 
                        AND model_type = 'weather'
                        """),
                    {
                        "rain_acc": new_rain_acc,
                        "weather_acc": new_weather_acc,
                        "city_id": city_id
                    }
                    
                )

                model.save(model_path)
                print(f"Modelo guardado y métricas actualizadas para {city_name}")
            else:
                print(f"No se actualizan métricas: no mejoran para {city_name}")


    except Exception as e:
        print(f"General Error ({city_name}): {e}")
        break
