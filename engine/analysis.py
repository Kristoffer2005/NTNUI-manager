
def comparison(season):
    from .trials import trial_results_by_category
    class_results = [trial_results_by_category(race, season['runners']) for race in season['races']]
    rows = []
    for runner in season['runners']:
        values = [100*row['seconds']/groups[runner['category']][0]['seconds'] for groups in class_results for row in groups.get(runner['category'],[]) if row['id'] == runner['id']]
        if values:
            mean = sum(values)/len(values)
            rows.append({'name': runner['name'], 'category': runner['category'], 'starts': len(values), 'index': round(mean, 2), 'variation': round((sum((v-mean)**2 for v in values)/len(values))**.5, 2)})
    return sorted(rows, key=lambda row: row['index'])


def trial_placements(season):
    """Class placements and arithmetic mean over races the runner started."""
    from .trials import trial_results_by_category

    placements = {}
    for index, race in enumerate(season['races'], 1):
        for results in trial_results_by_category(race, season['runners']).values():
            for row in results:
                placements.setdefault(row['id'], {})[f'race_{index}'] = row['rank']

    rows = []
    for runner in season['runners']:
        ranks = placements.get(runner['id'])
        if ranks:
            rows.append({
                'id': runner['id'],
                'name': runner['name'],
                'category': runner['category'],
                **ranks,
                'average': sum(ranks.values()) / len(ranks),
            })
    return rows


def time_text(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f'{minutes}:{seconds:02}'
