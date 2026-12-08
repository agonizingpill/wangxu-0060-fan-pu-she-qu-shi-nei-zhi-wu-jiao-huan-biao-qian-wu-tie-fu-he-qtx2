"""Use regularized QDA for broad greenhouse growth form comparisons."""
from collections import Counter
from hashlib import sha256
import json

from sklearn.discriminant_analysis import QuadraticDiscriminantAnalysis
from sklearn.preprocessing import StandardScaler

from core.errors import DomainError
from domain.shape_readings import vector


def explain(reading,samples):
    classes=[x["growth_form"] for x in samples]
    support=Counter(classes)
    if set(support)!={"fern","succulent","trailing"} or min(support.values())<8:
        raise DomainError(409,"Every growth form needs at least eight measured references")
    matrix=[vector(row) for row in samples]
    scale = StandardScaler().fit(matrix)
    model=QuadraticDiscriminantAnalysis(reg_param=.2)
    model.fit(scale.transform(matrix),classes)
    values=model.predict_proba(scale.transform([vector(reading)]))[0]
    pairs=[{"form":kind,"probability":round(float(value),6)} for kind,value in zip(model.classes_.tolist(),values,strict=True)]
    return sorted(pairs,key=lambda row:(-row["probability"],row["form"])), sha256(
        json.dumps(samples,sort_keys=True).encode()
    ).hexdigest()
