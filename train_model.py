import pandas as pd
from sklearn.preprocessing import LabelEncoder
from sklearn.ensemble import RandomForestRegressor
import pickle

# Load dataset
data = pd.read_csv("dataset/blood_data.csv")

# Encode categorical columns
le_bg = LabelEncoder()
le_season = LabelEncoder()

data["blood_group"] = le_bg.fit_transform(data["blood_group"])
data["season"] = le_season.fit_transform(data["season"])

X = data[["blood_group", "season"]]
y = data["units"]

# Train model
model = RandomForestRegressor(n_estimators=100, random_state=42)
model.fit(X, y)

# Save model & encoders
with open("ml_model/demand_model.pkl", "wb") as f:
    pickle.dump((model, le_bg, le_season), f)

print("✅ Blood demand prediction model trained & saved!")
