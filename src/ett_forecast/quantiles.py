def validated_quantile(quantile: float) -> float:
    if not 0 < quantile < 1:
        raise ValueError(f"分位点は 0 と 1 の間でなければならない: {quantile}")
    return quantile
