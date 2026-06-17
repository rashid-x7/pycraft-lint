def process(data=[], config={}):  # Triggers MUT001 (mutable defaults)
    # Triggers CPX001 (high complexity via chained boolean ops)
    if data and config and len(data) > 0 and len(config) > 0 and True:
        # Triggers CMP001 (3-level nested comprehension)
        return [[[c for c in row] for row in grid] for grid in data]
    return None