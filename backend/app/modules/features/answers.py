from app.answers import Answer


class FeatureUse(Answer):
    id: str
    label: str
    unit: str
    enabled: bool
    monthly_limit: int | None
    used: int


class FeatureRuleOut(Answer):
    id: str
    label: str
    unit: str
    enabled: bool
    monthly_limit: int | None
    plans: list[str] | None


class FeatureTotals(FeatureRuleOut):
    used: int
    people: int
