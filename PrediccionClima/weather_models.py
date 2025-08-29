from pathlib import Path
import pandas as pd
import numpy as np
import joblib
import os
import mysql.connector
from sklearn.preprocessing import MinMaxScaler, LabelEncoder
from tensorflow.keras.utils import to_categorical
from tensorflow.keras.models import Model
from tensorflow.keras.layers import Input, LSTM, Dense, Concatenate, Bidirectional, Dropout, BatchNormalization
from tensorflow.keras.callbacks import EarlyStopping
from sklearn.model_selection import train_test_split
from sklearn.utils import class_weight

def create_sequences(data, targets, seq_length):
    X, y_feat, y_weather, y_rain = [], [], [], []
    for i in range(len(data) - seq_length - 1):
        X.append(data[i:i+seq_length])
        y_feat.append(targets[i+seq_length, :len(features)])
        y_weather.append(targets[i+seq_length, len(features):-1])
        y_rain.append(targets[i+seq_length, -1])
    return np.array(X), np.array(y_feat), np.array(y_weather), np.array(y_rain)

def insert_data(conn, city_id:int, path:str, features:str, weather_code_accuracy:float, raining_accuracy=float, place_id=None, attendance_accuracy=None):
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            INSERT INTO models_guide (
                model_type,
                city_id,
                place_id,
                path,
                features,
                weather_code_accuracy,
                raining_accuracy,
                attendance_accuracy)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        (
            "weather",
            city_id,
            place_id,
            path,
            features,
            weather_code_accuracy,
            raining_accuracy,
            attendance_accuracy,
        ))

        print(f'Insertado metricas modelo weather {city_id}\n')
        return True
    except Exception as e:
        print(e)
        return False



# ========== CONFIGURAR RUTAS ==========
base_path = Path(r"C:/Users/joant/Desktop/ProjecteFinal/PrediccionClima")

# Subrutas relativas a base_path
data_path = base_path / "data"
models_path = base_path / "Models"
log_path = base_path / "models_log.txt"

models_path.mkdir(parents=True, exist_ok=True)
data_path.mkdir(parents=True, exist_ok=True)
log_path.parent.mkdir(parents=True, exist_ok=True)


# ========== PROCESAR ARCHIVOS CSV ==========
files = list(data_path.glob('*.csv'))

for file in files:
    if 'barcelona' not in file.name:
        continue

    city = file.name.split('_')[1].split('.')[0]
    city_model_path = models_path / city
    city_model_path.mkdir(parents=True, exist_ok=True)

    with log_path.open('a', encoding='utf-8') as f:
        f.write("==== Entrenamiento del modelo ====\n")
        f.write(f"Ciudad: {city}\n")

    df = pd.read_csv(file.resolve())

    correlation_matrix = df.corr(numeric_only=True)

    corr_weather_code = correlation_matrix['weather_code'].drop(['weather_code','raining']).sort_values(key=abs, ascending=False)
    corr_raining = correlation_matrix['raining'].drop('raining').sort_values(key=abs, ascending=False)


  # ========== PREPARAR LOS DATOS ==========
    features = corr_weather_code.abs().sort_values(ascending=False).iloc[0:5].index.tolist()
    target_cols = ['weather_code', 'raining']

    with log_path.open('a', encoding='utf-8') as f:
        f.write(f"Weather Code features: {features}\n")

    # Normalización
    scaler = MinMaxScaler()
    df[features] = scaler.fit_transform(df[features])
    joblib.dump(scaler, city_model_path / "scaler_weather_features.pkl")

    # Codificación
    le = LabelEncoder()
    df['weather_code_encoded'] = le.fit_transform(df['weather_code'])
    target_weather_onehot = to_categorical(df['weather_code_encoded'])
    joblib.dump(le, city_model_path / "label_encoder_weather_code.pkl")

    # Concatenamos todo en una gran matriz de salida
    raining = df['raining'].values.reshape(-1, 1)
    y_combined = np.hstack([df[features].values, target_weather_onehot, raining])


    # ========== CREAR SECUENCIAS ==========
    SEQ_LEN = 168
    df_train = df[df['year'] < 2024]
    df_test = df[df['year'] == 2024]

    data = df_train[features].values
    targets = y_combined[df_train.index]

    X_train, y_feat_train, y_weather_train, y_rain_train = create_sequences(data, targets, SEQ_LEN)


    # ========== MUESTREO DE CLASES ==========
    y_rain_train_labels = y_rain_train.flatten().astype(int)
    class_weights = class_weight.compute_class_weight(
        class_weight='balanced',
        classes=np.unique(y_rain_train_labels),
        y=y_rain_train_labels
    )
    rain_class_weights = {i: w for i, w in enumerate(class_weights)}
    sample_weights_rain = np.array([rain_class_weights[int(label)] for label in y_rain_train_labels])

    with log_path.open('a', encoding='utf-8') as f:
        f.write(f"Pesos Raining {np.unique(sample_weights_rain).tolist()}\n")

    X_tr, X_val, y_feat_tr, y_feat_val, y_weather_tr, y_weather_val, y_rain_tr, y_rain_val, sw_rain_tr, _ = train_test_split(
        X_train,
        y_feat_train,
        y_weather_train,
        y_rain_train,
        sample_weights_rain,
        test_size=0.1,
        random_state=42
    )


    # ========== DEFINIR MODELO ==========
    num_features = len(features)
    num_weather_classes = target_weather_onehot.shape[1]

    inputs = Input(shape=(SEQ_LEN, num_features))
    x = Bidirectional(LSTM(64, return_sequences=False, dropout=0.2))(inputs)
    x = BatchNormalization()(x)
    x = Dense(64, activation='relu')(x)
    x = Dropout(0.3)(x)
    x = Dense(32, activation='relu')(x)

    feat_out = Dense(num_features, name='features')(x)
    weather_out = Dense(num_weather_classes, activation='softmax', name='weather_code')(x)
    concat = Concatenate()([x, weather_out])
    raining_out = Dense(1, activation='sigmoid', name='raining')(concat)

    model = Model(inputs=inputs, outputs=[feat_out, weather_out, raining_out])
    model.compile(
        optimizer='adam',
        loss={
            'features': 'mean_squared_error',
            'weather_code': 'categorical_crossentropy',
            'raining': 'binary_crossentropy'
        },
        metrics={
            'features': ['mean_absolute_error'],
            'weather_code': ['accuracy'],
            'raining': ['accuracy']
        }
    )

    early_stopping = EarlyStopping(
        monitor='val_loss',
        patience=5,
        restore_best_weights=True
    )

    # ========== ENTRENAR MODELO ==========
    history = model.fit(
        X_tr,
        [y_feat_tr, y_weather_tr, y_rain_tr],
        validation_data=(X_val, [y_feat_val, y_weather_val, y_rain_val]),
        epochs=20,
        batch_size=64,
        callbacks=[early_stopping],
        sample_weight=[
            np.ones(X_tr.shape[0]),
            np.ones(X_tr.shape[0]),
            sw_rain_tr
        ],
        verbose=1
    )

    path = city_model_path / f"{city}_weather_forecasting.h5"
    model.save(path)

    conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="2TheProBro3"
    )

    conn.database = "main"

    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT name,city_id FROM cities")
    results = cursor.fetchall()

    cursor.close()

    cities = {result[0].lower().replace(" ",''):result[1] for result in results}

    best_epoch = np.argmin(history.history['val_loss'])
    raining_accuracy = history.history['val_raining_accuracy'][best_epoch]
    weather_code_accuracy = history.history['val_weather_code_accuracy'][best_epoch]


    if (insert_data(
        conn = conn,
        city_id = cities[city],
        path=path,
        features  = ','.join(features),
        raining_accuracy = raining_accuracy,
        weather_code_accuracy = weather_code_accuracy
    )):
        conn.commit()
