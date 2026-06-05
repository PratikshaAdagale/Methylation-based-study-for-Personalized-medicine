import os
import sys
import pandas as pd
import numpy as np
from pymongo import MongoClient

mongodb+srv://PratikshaAdagale:Pratu%233754@cluster0.lcdmdqw.mongodb.net/healthcare_dashboard?retryWrites=true&w=majority&appName=Cluster0

COLUMN_NAMES = [
    "age", "sex", "cp", "trestbps", "chol", "fbs",
    "restecg", "thalach", "exang", "oldpeak", "slope", "ca", "thal", "target"
]

DATA_DIR = os.path.join(os.path.dirname(__file__), 'data')


def get_db():
    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
    client.admin.command('ping')
    return client['healthcare_dashboard']


def load_heart_file(path, source):
    try:
        # Try comma first
        df = pd.read_csv(path, header=None, names=COLUMN_NAMES, na_values=['?'], sep=',')
        
        # If only 1 column parsed, try whitespace
        if df.shape[1] == 1:
            df = pd.read_csv(path, header=None, names=COLUMN_NAMES, na_values=['?'], sep=r'\s+')
        
        # If still only 1 record or suspicious, try whitespace anyway
        if len(df) < 10:
            df2 = pd.read_csv(path, header=None, names=COLUMN_NAMES, na_values=['?'], sep=r'\s+')
            if len(df2) > len(df):
                df = df2

        df = df.apply(pd.to_numeric, errors='coerce')
        df.dropna(inplace=True)
        df['target'] = df['target'].apply(lambda x: 1 if x > 0 else 0)
        df['source'] = source
        print(f"  {source}: {len(df)} records loaded")
        return df
    except Exception as e:
        print(f"  ERROR loading {source}: {e}")
        return pd.DataFrame()


def load_heart_data(db):
    print("\n[1/2] Loading Heart Disease data (Cleveland + Virginia)...")
    db.heart_disease.drop()

    cleveland_path = os.path.join(DATA_DIR, 'processed.cleveland.data')
    va_path = os.path.join(DATA_DIR, 'processed.va.data')

    cleveland = load_heart_file(cleveland_path, 'Cleveland')
    va = load_heart_file(va_path, 'Virginia')

    combined = pd.concat([cleveland, va], ignore_index=True)

    if combined.empty:
        print("  No heart disease data to load!")
        return 0

    records = combined.to_dict('records')
    for r in records:
        for k, v in r.items():
            if isinstance(v, (np.integer,)):
                r[k] = int(v)
            elif isinstance(v, (np.floating,)):
                r[k] = float(v)

    db.heart_disease.insert_many(records)
    db.heart_disease.create_index('source')
    db.heart_disease.create_index('target')
    db.heart_disease.create_index('age')
    print(f"  Total heart disease records: {len(records)}")
    return len(records)


def load_stroke_data(db):
    print("\n[2/2] Loading Stroke dataset...")
    db.stroke_data.drop()

    stroke_path = os.path.join(DATA_DIR, 'healthcare-dataset-stroke-data.csv')
    try:
        df = pd.read_csv(stroke_path)
        df['bmi'] = pd.to_numeric(df['bmi'], errors='coerce')
        df['age'] = pd.to_numeric(df['age'], errors='coerce')
        df['stroke'] = pd.to_numeric(df['stroke'], errors='coerce').fillna(0).astype(int)
        df['hypertension'] = pd.to_numeric(df['hypertension'], errors='coerce').fillna(0).astype(int)
        df['heart_disease'] = pd.to_numeric(df['heart_disease'], errors='coerce').fillna(0).astype(int)

        records = []
        for _, row in df.iterrows():
            rec = row.to_dict()
            for k, v in rec.items():
                if isinstance(v, (np.integer,)):
                    rec[k] = int(v)
                elif isinstance(v, (np.floating,)):
                    rec[k] = None if np.isnan(v) else float(v)
                elif isinstance(v, float) and np.isnan(v):
                    rec[k] = None
            records.append(rec)

        db.stroke_data.insert_many(records)
        db.stroke_data.create_index('stroke')
        db.stroke_data.create_index('gender')
        db.stroke_data.create_index('age')
        print(f"  Total stroke records: {len(records)}")
        return len(records)
    except Exception as e:
        print(f"  ERROR loading stroke data: {e}")
        return 0


def main():
    print("=" * 50)
    print(" Healthcare Data Loader")
    print("=" * 50)
    print(f"MongoDB URI: {MONGODB_URI[:20]}...")

    try:
        db = get_db()
        print("MongoDB connection: OK")
    except Exception as e:
        print(f"MongoDB connection FAILED: {e}")
        sys.exit(1)

    heart_count = load_heart_data(db)
    stroke_count = load_stroke_data(db)

    print("\n" + "=" * 50)
    print(f" Done!")
    print(f"  Heart Disease records: {heart_count}")
    print(f"  Stroke records:        {stroke_count}")
    print("=" * 50)


if __name__ == '__main__':
    main()
