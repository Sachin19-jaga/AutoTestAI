
import numpy as np

from app.agents.anomaly import IsolationForest


rng = np.random.default_rng(0)

# Generate normal data
normal = rng.normal(0, 1, (200, 4))

# Generate unusual data
outliers = rng.normal(8, 1, (5, 4))

# Train the model
model = IsolationForest(contamination=0.05).fit(normal)

# Check predictions
outlier_count = int(
    (model.predict(outliers) == -1).sum()
)

normal_count = int(
    (model.predict(normal) == -1).sum()
)

print("Outliers flagged:", outlier_count, "of 5")
print("Normal points flagged:", normal_count, "of 200")

if outlier_count == 5 and 5 <= normal_count <= 15:
    print("SANITY CHECK PASSED")
else:
    print("SANITY CHECK NEEDS REVIEW")
