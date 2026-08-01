import pickle
import pandas as pd
import os

# Load model once
model_path = os.path.join(os.path.dirname(__file__), "demand_model.pkl")

with open(model_path, "rb") as f:
    model = pickle.load(f)


def predict_demand(blood_group, season):

    # Model trained blood groups
    allowed_groups = ['O+', 'O-', 'A+', 'A-', 'B+', 'B-']

    # If unseen group (like AB+, AB-)
    if blood_group not in allowed_groups:
        return 5   # default predicted units

    try:
        # Create dataframe (important for sklearn)
        input_df = pd.DataFrame([[blood_group, season]],
                                columns=["blood_group", "season"])

        prediction = model.predict(input_df)

        return int(prediction[0])

    except Exception as e:
        print("Prediction Error:", e)
        return 5
